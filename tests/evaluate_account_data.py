"""Opt-in agent check using only temporary synthetic records and the configured model transport."""
import argparse
from datetime import date, timedelta
from pathlib import Path
import tempfile
from unittest.mock import patch

from evaluate_cardio_agent import remote_model
from chat import Chat
from grocery import Store


def run(args):
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder)/'synthetic.sqlite')
        chat = Chat(store, 'synthetic')
        with store.connection() as db:
            today = date.fromisoformat(store.current_day(db))
            first = today - timedelta(days=39)
            end = first + timedelta(days=29)
            for offset in range(40):
                day = first + timedelta(days=offset)
                calories = 1420 if offset < 5 else 2000 if offset < 29 else 2700
                db.execute('INSERT INTO daily_metrics(day,calories) VALUES(?,?)', (day.isoformat(), calories))
            for key, day in [('first', first), ('last', end)]:
                db.execute('INSERT INTO body_scans(id,day,total_mass_lb) VALUES(?,?,150)', (key, day.isoformat()))
            store.put(db, 'chat_turn', 'prior', {
                'id':'prior', 'seq':1, 'status':'complete', 'user':'What was my intake between my two scans?',
                'assistant':'I only see the last 24 days of that interval. Can you send screenshots of the other five?'})
            db.commit()
        queries = []
        def model(messages):
            reply = remote_model(args, messages)
            if 'account_query' in reply:
                queries.append(reply['account_query'])
            return reply
        with patch.object(chat, 'connection', return_value={'provider':'codex'}), patch.object(chat,'model',model):
            result = chat.send('check', 'I logged every day between those two scans. Check the real data. How many days and how many total calories?')
        print('Read rounds:', len(queries), 'Answer:', result['assistant'], flush=True)
        assert queries and '55100' in result['assistant'].replace(',','') and '29' in result['assistant']
        assert not result.get('proposal') and not result.get('saved')
        store.dispatch('settings',{'request_id':'setup','chat_auto_save':True})
        for i in range(4):
            store.dispatch('food_log',{'request_id':str(i),'event_id':str(i),
                'date':(first-timedelta(days=i+1)).isoformat(),'description':'Test oats' if i<3 else 'Other',
                'calories':200+10*i,'protein_g':10+i})
        queries.clear()
        with patch.object(chat, 'connection', return_value={'provider':'codex'}), patch.object(chat,'model',model):
            saved = chat.send('correct', 'Correct all my old Test oats entries. Each was actually half of what I logged. Halve calories and protein for each one. Leave everything else alone.')
        print('Correction read rounds:',len(queries),'Saved:',bool(saved.get('saved')),flush=True)
        assert queries and saved.get('saved')
        assert sorted((r['calories'],r['protein_g']) for r in store.dispatch('nutrition',{})) == [
            (100,5),(105,5.5),(110,6),(230,13)]


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ssh-host', required=True)
    parser.add_argument('--connection-account', required=True)
    parser.add_argument('--container', default='grocery-service')
    run(parser.parse_args())
