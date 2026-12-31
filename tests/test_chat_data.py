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

    def test_preview_reuses_only_exact_frozen_recipes_without_changing_the_save_context(self):
        recipe = {'recipe_id': '2', 'name': 'Soup', 'calories': 200, 'protein': 8,
                  'ingredients': [{'name': 'Beans', 'quantity': 1}], 'instructions': 'Cook. ' * 120}
        variation = {**recipe, 'name': 'Thick soup', 'ingredients': [{'name': 'Beans', 'quantity': 2}]}
        old = {**recipe, 'ingredients': [{'name': 'Peas', 'quantity': 1}]}
        context = {'recipes': [recipe], 'meal_variations': [{'id': 'variation:a', 'recipe': variation}],
                   'inventory': [{'recipe_snapshot': recipe}, {'recipe_snapshot': old}],
                   'prepared_food': [{'recipe_snapshot': recipe, 'quantity': 0.5}],
                   'weekly_plans': [{'meals': [{'recipe_override': variation}]}], 'recent_workouts': []}
        before = json.dumps(context)
        preview = chat_data.model_preview(context)
        self.assertEqual(json.dumps(context), before)
        self.assertLess(len(json.dumps(preview)), len(before))
        self.assertEqual(preview['inventory'][0]['recipe_snapshot']['same_as_recipe_id'], '2')
        self.assertEqual(preview['inventory'][1]['recipe_snapshot'], old)
        self.assertEqual(preview['prepared_food'][0]['quantity'], 0.5)
        override = preview['weekly_plans'][0]['meals'][0]['recipe_override']
        self.assertEqual(override['same_as_variation_id'], 'variation:a')
        self.assertEqual(override['protein'], 8)
        self.assertEqual(preview['meal_variations'][0]['recipe'], variation)

    def test_preview_keeps_performance_and_full_records_remain_on_cards_and_in_queries(self):
        self.store.dispatch('workout_save', {
            'request_id': 's', 'session_id': 's', 'date': self.today.isoformat(),
            'activity': 'Bodyweight', 'expected_revision': 0,
            'sets': [{'exercise': 'Push Up', 'weight': 0, 'weight_unit': 'lb', 'reps': 10,
                      'rpe': 8, 'notes': 'Pause', 'movement_id': 'pushup', 'set_number': 1}]})
        answer = {'message': 'Here it is.', 'workout_cards': ['s'], 'proposal': None}
        with patch.object(self.chat, 'model', return_value=answer) as model:
            turn = self.chat.send('review', 'Show my last workout.')
        preview = json.loads(model.call_args.args[0][1]['content'].split(': ', 1)[1])
        workout, = preview['recent_workouts']
        row, = workout['sets']
        self.assertEqual(workout['id'], 's')
        self.assertFalse({'day', 'session_id', 'provenance'} & row.keys())
        self.assertEqual([row[k] for k in ('weight', 'reps', 'rpe', 'notes', 'movement_id')],
                         [0, 10, 8, 'Pause', 'pushup'])
        saved, = turn['workout_cards'][0]['sets']
        self.assertEqual(saved['id'], row['id'])
        self.assertEqual(saved['session_id'], 's')
        self.assertIn('provenance', saved)
        result, = self.query("SELECT provenance FROM training_sets WHERE session_id='s'")
        self.assertIn(saved['provenance'], str(result['rows']))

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

    @staticmethod
    def transformation(sql,count):
        return {'message':'Update these rows.', 'proposal':{'action':'account_update','args':{'sql':sql,'count':count}}}

    def seed_food(self):
        for i in range(2):
            self.store.dispatch('food_log',{'request_id':f'fixture{i}','date':'2020-08-01','event_id':f'food{i}',
                                            'description':'Tofu','calories':100+i*20,'protein_g':10})

    adjust = """SELECT 'nutrition_edit' AS action, json_object('id',id,'calories',calories*1.5) AS args
                FROM nutrition_entries WHERE day='2020-08-01' ORDER BY id"""

    def test_computed_edits_are_atomic_frozen_and_idempotent(self):
        self.seed_food()
        with patch.object(self.chat,'model',return_value=self.transformation(self.adjust,2)):
            reply = self.chat.send('batch','Increase both entries by 50 percent.')
        self.assertEqual(reply['proposal']['action'],'batch_update')
        self.assertNotIn('SELECT',str(reply))
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],220)
        self.store.dispatch('food_log',{'request_id':'new','date':'2020-08-01','event_id':'other',
                                        'description':'Unrelated','calories':10,'protein_g':1})
        for _ in range(2):
            self.chat.accept('batch')
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],340)
        self.assertEqual([r['calories'] for r in self.store.dispatch('nutrition',{})],[150,180,10])

    def test_second_row_stale_rolls_back_first(self):
        self.seed_food()
        with patch.object(self.chat,'model',return_value=self.transformation(self.adjust,2)):
            self.chat.send('batch','Increase both.')
        entry = self.store.dispatch('nutrition',{})[1]
        self.store.dispatch('nutrition_edit',{'id':entry['id'],'expected_entry':entry,'request_id':'new','calories':250})
        with self.assertRaises(Invalid):
            self.chat.accept('batch')
        self.assertEqual([r['calories'] for r in self.store.dispatch('nutrition',{})],[100,250])
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],350)

    def test_reject_partial_writes_count_mismatch_private_targets_and_sql_mutation(self):
        self.seed_food()
        for i,(sql,count) in enumerate([
            (self.adjust,1),(self.adjust,3),("UPDATE daily_metrics SET calories=0",1),
            ("SELECT 'settings' action, '{}' args",1),("SELECT 'account_update' action,'{}' args",1),
            ("SELECT 'profile_update' action, json_object('chat_auto_save',1) args",1),
            (self.adjust.replace("calories*1.5","CASE WHEN id='food0' THEN 150 ELSE -5 END"),2)]):
            with self.subTest(sql=sql), patch.object(self.chat,'model',return_value=self.transformation(sql,count)):
                with self.assertRaises(Invalid):
                    self.chat.send('reject'+str(i),'Update')
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],220)
        self.assertFalse(self.store.dispatch('status',{})['settings'].get('chat_auto_save'))

    def test_set_patches_merge_and_preserve_neighboring_exercises(self):
        self.store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
        self.store.dispatch('workout_save',{'request_id':'w','date':'2021-08-01','session_id':'early',
            'expected_revision':0,'activity':'Pull','notes':'Keep this',
            'sets':[{'exercise':name,'set_number':i+1,'weight':weight,'weight_unit':'lb','reps':8}
                    for i,(name,weight) in enumerate([('Curl',0),('Curl',10),('Row',40)])]})
        sql = """SELECT 'training_sets' AS action,json_object('id',id,'weight',weight+2.5) AS args
                 FROM training_sets WHERE exercise='Curl'"""
        with patch.object(self.chat,'model',return_value=self.transformation(sql,2)):
            reply = self.chat.send('sets','Both curl weights should be 2.5 lb higher.')
        self.assertTrue(reply['saved'])
        updated = self.store.dispatch('workouts',{'session_id':'early'})
        self.assertEqual(updated['notes'],'Keep this')
        self.assertEqual([r['weight'] for r in updated['sets']],[2.5,12.5,40])
        self.assertEqual(updated['revision'],2)

    def test_unmodeled_user_data_round_trip_never_writes_system_namespaces(self):
        self.store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
        def submit(key, **payload):
            proposal = {'action':'personal_record','args':payload}
            with patch.object(self.chat,'model',return_value={'message':'Done.','proposal':proposal}):
                return self.chat.send(key,'Track this custom measurement.')['result']
        first = submit('custom',collection='account_users',data={'measurement':[45,12],'units':'seconds'})
        submit('change',id=first['id'],data={'measurement':[45,15],'units':'seconds'})
        sql = """SELECT json_extract(body,'$.data.measurement[1]') FROM records WHERE kind='personal_record'"""
        self.assertEqual(self.query(sql)[0]['rows'],[(15,)])
        with self.store.connection() as db:
            self.assertEqual(self.store.all(db,'account_users'),[])
        submit('remove',id=first['id'],remove=True)
        self.assertFalse(self.query(sql)[0]['rows'])
