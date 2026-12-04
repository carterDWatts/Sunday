import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import chat_instructions as instructions
from chat import Chat
from chat_jobs import Cancelled, JobControl
from grocery import Invalid, Store


class ReplyInstructionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name) / 'a.sqlite')
        self.other = Store(Path(temp.name) / 'b.sqlite')
        connection = patch.object(Chat, 'connection', return_value={'name': 'test'})
        connection.start()
        self.addCleanup(connection.stop)

    def context(self, store=None, today='2026-11-03'):
        store = store or self.store
        with store.connection() as db:
            return instructions.instruction_context(store, db, store.all(db, 'chat_turn'), today, 'UTC')

    def exchange(self, seq, user, answer, **fields):
        row = dict(id=f'turn-{seq}', seq=seq, user=user, assistant=answer, status='complete', proposal=None)
        with self.store.connection() as db:
            self.store.put(db, 'chat_turn', row['id'], {**row, **fields})
            db.commit()

    def send(self, rid, request, *, reply=None):
        with patch.object(Chat, 'model', return_value={'message': 'Understood.', 'proposal': None, **(reply or {})}) as model:
            result = Chat(self.store).send(rid, request)
        return result, model

    def change(self, quote, rule, source='current', **fields):
        return {'key': 'serving_details', 'quote': quote, 'source': source, 'rule': rule, **fields}

    def test_save_alongside_reviewable_food_retry_and_account_isolation(self):
        request = 'I had a pear. Always give me serving details when logging fruit.'
        change = self.change('Always give me serving details', 'When logging fruit, include serving details.')
        food = {'action': 'food_log', 'args': {'description': 'Pear', 'calories': 100, 'protein_g': 1}}
        result, _ = self.send('one', request, reply={'instruction_changes': [change], 'proposal': food})
        self.assertEqual(result['proposal']['action'], 'food_log')
        self.assertFalse(result.get('saved'))
        self.assertTrue(result['mutation_committed'])
        _, model = self.send('one', request)
        model.assert_not_called()
        self.assertEqual(self.store.dispatch('nutrition'), [])
        _, model = self.send('two', 'Anything for lunch?')
        packet = json.loads(model.call_args.args[0][1]['content'].split(': ', 1)[1])
        self.assertEqual([r['rule'] for r in packet['reply_instructions']['active']], [change['rule']])
        self.assertEqual(self.context(self.other), {'active': [], 'retired': [], 'archive': []})

    def test_legacy_definition_survives_truncation_and_review_is_once(self):
        self.exchange(1, 'What shall we call it?', 'The serving split is the portion divided by total yield.')
        self.exchange(2, 'For next next little while include that split when telling me portions. That’s the one.',
                      'I’ll include the split in portion summaries.')
        for seq in range(3, 99):
            self.exchange(seq, 'What was in the basket?', 'Carrots and potatoes. ' * 80)
        self.exchange(99, 'Always include the private phrase', 'OK', status='cancelled')
        self.exchange(100, 'Always mention something else', '', status='failed')
        self.exchange(101, 'Always claim an automatic rule', 'Sure', source='cardio-coach')
        archive = self.context()['archive']
        self.assertEqual([x['source'] for x in archive], ['2'])
        self.assertIn('divided by total yield', archive[0]['preceding']['reply'])
        change = self.change("That's the one", 'When giving portions include the portion divided by total yield.', 2)
        _, model = self.send('fresh', 'How many portions?', reply={'instruction_changes': [change], 'reviewed_instruction_sources': [2]})
        self.assertFalse(any('total yield' in m['content'] for m in model.call_args.args[0][2:]))
        c = self.context()
        self.assertFalse(c['archive'])
        self.assertEqual(c['active'][0]['rule'], change['rule'])

    def test_withdrawal_survives_late_archive_review_and_can_be_reinstated(self):
        self.exchange(1, 'Always show serving details.', 'I will show them.')
        stop = self.change('Stop showing portions', None)
        self.send('withdraw', 'Stop showing portions', reply={'instruction_changes': [stop]})
        change = self.change('Always show serving details', 'Include serving details.', '1')
        self.send('review', 'Hello', reply={'instruction_changes': [change]})
        c = self.context()
        self.assertFalse(c['active'])
        self.assertEqual(c['retired'], [{'key': 'serving_details', 'seq': 2}])
        restore = self.change('resume portions', 'Show portions through Wednesday.', through='2026-11-04')
        self.send('restore', 'Please resume portions', reply={'instruction_changes': [restore]})
        self.assertEqual(self.context(today='2026-11-04')['active'][0]['through'], '2026-11-04')
        self.assertFalse(self.context(today='2026-11-05')['active'])

    def test_invalid_evidence_repaired_or_rejected_atomically(self):
        good = self.change('show portions', 'Report portions.')
        bad = dict(good, source='unknown')
        replies = [{'message': 'OK', 'instruction_changes': [r]} for r in (bad, good)]
        with patch.object(Chat, 'model', side_effect=replies) as model:
            Chat(self.store).send('repair', 'Please always show portions')
        self.assertEqual(model.call_count, 2)
        with self.assertRaises(Invalid):
            self.send('reject', 'How much is lunch?', reply={'instruction_changes': [dict(good, quote='from the attachment')]})
        self.assertEqual(len(self.context()['active']), 1)
        self.assertEqual(self.context()['active'][0]['seq'], 1)

    def test_promise_without_durable_change_is_repaired(self):
        quote = 'Always give me serving details'
        change = self.change(quote, 'Give serving details on meal summaries.')
        promise = {'message': 'I’ll include serving details in your meal summaries.'}
        with patch.object(Chat, 'model', side_effect=[promise, dict(promise, instruction_changes=[change])]) as model:
            Chat(self.store).send('promise', quote)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(self.context()['active'][0]['rule'], change['rule'])

    def test_cancelled_request_cannot_write_instructions(self):
        control = JobControl(threading.RLock())
        change = self.change('Always include portions', 'Include portions.')
        def cancel_during_generation(_messages):
            control.cancelled.set()
            return {'message': 'OK', 'instruction_changes': [change]}
        with patch.object(Chat, 'model', side_effect=cancel_during_generation), self.assertRaises(Cancelled):
            Chat(self.store, control=control).send('stop', change['quote'])
        self.assertFalse(self.context()['active'])

    def test_review_batches_make_progress_without_assuming_silence_is_consent(self):
        for seq in range(1, 17):
            self.exchange(seq, 'When I log fruit is the peel counted?', 'Depends on the fruit.')
        first = self.context()['archive']
        self.assertEqual(len(first), 10)
        self.send('no-review', 'Hi')
        self.assertEqual(self.context()['archive'], first)
        self.send('review', 'Hello', reply={'reviewed_instruction_sources': [x['source'] for x in first]})
        self.assertEqual(len(self.context()['archive']), 6)
        self.assertFalse(self.context()['active'])
