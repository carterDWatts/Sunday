import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chat import Chat
from grocery import Invalid, ROOT, Store


def proposal(action, **args):
    return {'message': 'Updated.', 'proposal': {'action': action, 'args': args}}


class PreparedFoodChatTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name)/'test.sqlite')
        self.store.dispatch('catalogue_import', {'request_id': 'setup', 'catalogue': json.loads((ROOT/'tests/fixtures/catalogue.json').read_text())})
        self.store.dispatch('settings', {'request_id': 'auto', 'chat_auto_save': True})
        for key in ('pot', 'other'):
            self.store.dispatch('meal', {'request_id': key, 'event_id': key, 'recipe_id': '1', 'prepared': 6, 'eaten': 2})
        self.chat = Chat(self.store, 'synthetic')
        connection = patch.object(self.chat, 'connection', return_value={'name': 'fixture'})
        connection.start()
        self.addCleanup(connection.stop)

    def balances(self):
        return {i['item_id']: i['quantity'] for i in self.store.dispatch('inventory', {'prepared_only': True})}

    def test_remove_remaining_only_once_preserves_intake_recipe_and_other_batch(self):
        records = {action: self.store.dispatch(action) for action in ('nutrition', 'daily', 'recipes')}
        reply = proposal('stock_change', item_id='batch:pot', kind='remove', quantity='remaining')
        with patch.object(self.chat, 'model', return_value=reply) as model:
            for _ in range(2):
                self.assertTrue(self.chat.send('clear', 'Remove the stew from my made foods.')['saved'])
            model.assert_called_once()
        self.assertEqual(self.balances(), {'batch:other': 4})
        self.assertEqual(records, {action: self.store.dispatch(action) for action in records})
        with self.store.connection() as db:
            ledger = db.execute("SELECT reason,before,after FROM changes WHERE event_id='chat:clear:0'").fetchall()
            self.assertEqual([tuple(r) for r in ledger], [('remove', 4, 0)])

    def test_partial_discard_and_a_corrected_total_in_one_transaction(self):
        changes = [proposal('stock_change', item_id='batch:pot', kind='waste', quantity=0.5)['proposal'],
                   proposal('count', item_id='batch:other', quantity=2)['proposal']]
        with patch.object(self.chat, 'model', return_value=proposal('batch_update', changes=changes)):
            self.assertTrue(self.chat.send('adjust', 'Discard half a serving and correct the other batch to two.')['saved'])
        self.assertEqual(self.balances(), {'batch:pot': 3.5, 'batch:other': 2})
        with self.store.connection() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT event_id FROM changes WHERE event_id LIKE 'chat:%' ORDER BY rowid")],
                             ['chat:adjust:0', 'chat:adjust:1'])

    def test_failed_group_identifies_operation_and_rolls_back(self):
        changes = [proposal('stock_change', item_id='batch:pot', kind='remove', quantity=1)['proposal'],
                   proposal('stock_change', item_id='batch:other', kind='remove', quantity=99)['proposal']]
        with patch.object(self.chat, 'model', return_value=proposal('batch_update', changes=changes)):
            with self.assertRaisesRegex(Invalid, 'Insufficient stock') as failed:
                self.chat.send('overdraw', 'Remove one and ninety-nine servings.')
        self.assertEqual((failed.exception.grouped_action, failed.exception.grouped_position), ('stock_change', 2))
        self.assertEqual(self.balances(), {'batch:pot': 4, 'batch:other': 4})
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM changes WHERE event_id LIKE 'chat:%'").fetchone()[0], 0)

    def test_stale_review_does_not_remove_new_balance(self):
        self.store.dispatch('settings', {'request_id': 'review', 'chat_auto_save': False})
        with patch.object(self.chat, 'model', return_value=proposal('stock_change', item_id='batch:pot', kind='remove', quantity='remaining')):
            self.assertFalse(self.chat.send('clear', 'Clear this batch.').get('saved'))
        self.store.dispatch('count', {'request_id': 'correct', 'item_id': 'batch:pot', 'quantity': 2})
        with self.assertRaisesRegex(Invalid, 'Pantry changed'):
            self.chat.accept('clear')
        self.assertEqual(self.balances()['batch:pot'], 2)
