import json
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import chat_data
from chat import Chat
from chat_trace import ModelFailure
from grocery import Store, Invalid


class AccountDataTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root / 'account.sqlite')
        self.chat = Chat(self.store, 'synthetic')
        self.enterContext(patch.object(self.chat, 'connection', return_value={'provider':'test'}))
        self.today = date.fromisoformat(self.store.dispatch('status', {})['today'])

    def query(self, *sql):
        return chat_data.lookup(self.store, list(sql))

    def test_followup_between_scans_uses_entire_range_not_preview_or_item_sum(self):
        first = self.today-timedelta(days=39)
        end = first+timedelta(days=29)
        with self.store.connection() as db:
            for i in range(40):
                db.execute('INSERT INTO daily_metrics(day,calories) VALUES(?,?)',
                           ((first+timedelta(days=i)).isoformat(), 1000 if i < 5 else 2000 if i < 29 else None))
            for sid, day in [('first',first), ('last',end)]:
                db.execute('INSERT INTO body_scans(id,day,total_mass_lb) VALUES(?,?,156)', (sid,day.isoformat()))
            db.execute("INSERT INTO nutrition_entries(id,day,description,calories,origin) VALUES('n',?,'Snack',5,'import')",
                       (first.isoformat(),))
            self.store.put(db,'chat_turn','old',{'seq':1,'id':'old','status':'complete','user':'How much between scans?',
                                                 'assistant':'I can only see 24 days.'})
            db.commit()
        sql = ("SELECT count(calories), sum(calories), avg(calories) FROM daily_metrics "
               f"WHERE day >= '{first}' AND day < '{end}'")
        with patch.object(self.chat,'model',side_effect=[
            {'message':'','account_query':[sql]}, {'message':'All 29 days, 53,000 calories.'}
        ]) as model:
            answer = self.chat.send('ask','I logged every day. Use my real data.')
        before, after = [c.args[0] for c in model.call_args_list]
        context = json.loads(before[1]['content'].split(': ',1)[1])
        self.assertIn('account_query', before[0]['content'])
        self.assertEqual(context['health_history_coverage']['all_time_by_field']['calories']['count'],29)
        self.assertEqual(sum(r['calories'] is not None for r in context['recent_daily']),24)
        self.assertIn('[29,53000.0,',after[-1]['content'])
        self.assertIn('29 days',answer['assistant'])
        self.assertNotIn('account_query',json.dumps(self.chat.history()))
        self.assertEqual(len(self.store.dispatch('scans',{})),2)

    def test_isolation_missing_vs_zero_private_documents_and_completed_history(self):
        other = Store(self.root/'other.sqlite')
        other.dispatch('daily_update',{'request_id':'other','date':'2020-01-01','calories':500})
        with self.store.connection() as db:
            db.executescript("""CREATE TABLE web_sessions(secret TEXT);
                INSERT INTO web_sessions VALUES('private');
                INSERT INTO daily_metrics(day,calories) VALUES('2020-01-01',0),('2020-01-02',NULL);""")
            for kind in ['bodyspec_private','push_device','chat_attachment','future_config','chat_job']:
                self.store.put(db,kind,'private',{'secret':'private'})
            for seq, status in enumerate(['cancelled','pending','failed','complete']):
                self.store.put(db,'chat_turn',seq,{'seq':seq,'user':status,'status':status,'assistant':'ok',
                                                   'proposal':{'secret':'private'}})
            db.commit()
        result = self.query('SELECT COUNT(*),COUNT(calories),SUM(calories) FROM daily_metrics',
                            'SELECT user FROM conversation', 'SELECT * FROM records',
                            'SELECT * FROM web_sessions','SELECT * FROM documents','SELECT * FROM requests')
        self.assertEqual(result[0]['rows'],[(2,1,0.0)])
        self.assertEqual(result[1]['rows'],[('complete',)])
        self.assertNotIn('private',str(result))
        self.assertTrue(all('error' in r for r in result[3:]))

    def test_sql_is_read_only_and_cannot_access_files_or_extensions(self):
        file = self.root/'unwanted.sqlite'
        for sql in ['UPDATE daily_metrics SET calories=0','DELETE FROM records','PRAGMA database_list',
                    'SELECT * FROM sqlite_master','SELECT 1; SELECT 2',f"ATTACH '{file}' AS other",
                    f"VACUUM INTO '{file}'", "SELECT load_extension('no')", "SELECT randomblob(99999999)",
                    'CREATE TEMP TABLE x(v)', 'SELECT 1e500']:
            with self.subTest(sql=sql):
                self.assertIn('error',self.query(sql)[0])
        self.assertFalse(file.exists())

    def test_cross_domain_json_aggregation_and_explicit_paging(self):
        with self.store.connection() as db:
            self.store.put(db,'training_run','some',{'date':'2022-06-15','sets':[{'reps':5},{'reps':8}]})
            for i in range(180):
                db.execute('INSERT INTO daily_metrics(day,protein_g) VALUES(?,?)',
                           ((date(2022,6,15)+timedelta(days=i)).isoformat(), 120))
            db.commit()
        grouped, page, last = self.query(
            """SELECT d.day,protein_g,sum(json_extract(j.value,'$.reps')) FROM records r,
               json_each(r.body,'$.sets') j JOIN daily_metrics d ON d.day=json_extract(r.body,'$.date')
               WHERE r.kind='training_run' GROUP BY d.day""",
            'SELECT day FROM daily_metrics ORDER BY day',
            'SELECT day FROM daily_metrics ORDER BY day LIMIT 150 OFFSET 150')
        self.assertEqual(grouped['rows'],[('2022-06-15',120,13)])
        self.assertTrue(page['truncated'])
        self.assertFalse(last['truncated'])
        self.assertEqual(len(page['rows'])+len(last['rows']),180)

    def test_query_error_can_be_repaired_and_intermediate_proposals_never_commit(self):
        self.store.dispatch('settings',{'request_id':'a','chat_auto_save':True})
        with patch.object(self.chat,'model',side_effect=[
            {'message':'','account_query':['SELECT missing FROM records'],
             'proposal':{'action':'health_log','args':{'weight_lb':300}}},
            {'message':'','account_query':['SELECT COUNT(*) FROM daily_metrics']},
            {'message':'No entries.'}
        ]) as model:
            result = self.chat.send('repair','Do I have any entries?')
        self.assertIn('no such column',model.call_args_list[1].args[0][-1]['content'])
        self.assertIn('[[0]]',model.call_args.args[0][-1]['content'])
        self.assertEqual(result['assistant'],'No entries.')
        self.assertFalse(result.get('saved'))
        self.assertFalse(self.store.dispatch('daily',{}))

    def test_exhaustion_never_publishes_a_blank_answer(self):
        with patch.object(self.chat,'model',return_value={'message':'','account_query':['select 1']}) as model:
            with self.assertRaises(ModelFailure):
                self.chat.send('loop','How much?')
        self.assertEqual(model.call_count,chat_data.MAX_ROUNDS+1)
        self.assertEqual(self.chat.history()['turns'][-1]['status'],'failed')

    def test_old_entry_correction_is_reviewed_then_saved_once_with_correct_totals(self):
        self.store.dispatch('food_log',{'request_id':'initial','date':'2020-02-01','event_id':'early',
                                        'description':'Soup','calories':200,'protein_g':10})
        with patch.object(self.chat,'model',side_effect=[
            {'message':'','account_query':["SELECT id FROM nutrition_entries WHERE description='Soup'"]},
            {'message':'Change to 300?','proposal':{'action':'nutrition_edit','args':{'id':'early','calories':300}}}
        ]) as model:
            self.chat.send('correct','The soup was 300.')
        self.assertIn('early',model.call_args.args[0][-1]['content'])
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],200)
        self.chat.accept('correct')
        self.chat.accept('correct')
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],300)
        self.assertEqual(len(self.store.dispatch('nutrition',{})),1)
