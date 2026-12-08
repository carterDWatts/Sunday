"""Replay prepared-food requests with the configured model in disposable stores."""
import argparse
from datetime import date, timedelta
from functools import partial
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from evaluate_cardio_agent import remote_model
from chat import Chat
from grocery import ROOT, Store


def seed(store):
    catalogue = json.loads((ROOT/'tests/fixtures/catalogue.json').read_text())
    catalogue['recipes'][1][1] = 'Bean stew'
    store.dispatch('catalogue_import', {'request_id': 'setup', 'catalogue': catalogue})
    store.dispatch('settings', {'request_id': 'auto', 'chat_auto_save': True})


def cook(store, key, days_ago):
    day = date.fromisoformat(store.dispatch('status')['today']) - timedelta(days=days_ago)
    store.dispatch('meal', {'request_id': key, 'event_id': key, 'date': day.isoformat(),
                            'recipe_id': '1', 'prepared': 6, 'eaten': 2})


def balances(store):
    return {i['item_id']: i['quantity'] for i in store.dispatch('inventory', {'prepared_only': True})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('ssh-host', 'container', 'connection-account'):
        parser.add_argument('--' + option, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        store = Store(Path(directory)/'synthetic.sqlite')
        seed(store)
        chat = Chat(store, 'synthetic')
        with patch.object(chat, 'connection', return_value={'provider': 'codex'}), patch.object(chat, 'model', side_effect=partial(remote_model, args)):
            cook(store, 'first', 3)
            cook(store, 'second', 1)
            logs = store.dispatch('nutrition')
            result = chat.send('which', 'Remove the stew from existing made foods.')
            assert not result.get('proposal') and '?' in result['assistant'], result['assistant']
            assert balances(store) == {'batch:first': 4, 'batch:second': 4}
            print('PASS asked which batch', flush=True)
            chat.send('older', 'The older batch.')
            assert balances(store) == {'batch:second': 4}
            print('PASS removed the specified batch', flush=True)
            chat.send('partial', 'I threw out one serving of the remaining stew.')
            assert balances(store) == {'batch:second': 3}
            chat.send('last', 'Remove the stew from my made foods.')
            assert balances(store) == {} and store.dispatch('nutrition') == logs
            with store.connection() as db:
                assert [r[0] for r in db.execute("SELECT reason FROM changes WHERE event_id LIKE 'chat:%' ORDER BY rowid")] == ['remove', 'waste', 'remove']
            print('PASS partial waste, neutral removal and preserved intake', flush=True)


if __name__ == '__main__':
    main()
