import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import bunny_read
from grocery import Store, Invalid
from web import make_server


class BunnyReadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name) / 'health.sqlite')
        self.reader = Store(self.store.path, read_only=True)
        self.day = '2026-11-02'
        clock = patch.object(Store, 'current_day', lambda *_: self.day)
        clock.start()
        self.addCleanup(clock.stop)

    def save(self, action, **args):
        return self.store.dispatch(action, {'request_id': str(uuid4()), **args})

    def ask(self, sql):
        return bunny_read.read(self.reader, {'action': 'query', 'sql': sql})['data']

    def test_today_matches_sunday_and_refreshes_after_a_normal_save(self):
        self.save('settings', calorie_goal=2000, protein_goal_g=145, unit_system='metric')
        self.save('nutrition_target_plan', days=[{'date': self.day, 'calorie_goal': 1850}])
        self.save('food_log', event_id=str(uuid4()), description='Toast', calories=190, protein_g=6, notes='private')
        with self.store.connection() as db:
            self.store.put(db, 'recipe', 'r', {'name': 'Soup', 'calories': 225, 'protein': 12})
            self.store.put(db, 'plan', self.store.week(self.day), {'meals': [
                {'date': self.day, 'recipe_id': 'r', 'slot': 'supper', 'status': 'planned', 'servings': 2},
                {'date': self.day, 'recipe_id': 'r', 'slot': 'lunch', 'status': 'eaten', 'servings': 1}]})
            db.commit()
        result = bunny_read.read(self.reader, {'action': 'today'})
        self.assertEqual(result['units'], 'metric')
        food = result['data']['nutrition']
        self.assertEqual((food['calorie_goal'], food['protein_minimum_g']), (1850, 145))
        self.assertEqual([m['name'] for m in food['remaining_planned_meals']], ['Soup'])
        self.assertEqual(food['projected_calories'], 640)
        self.assertNotIn('private', str(result))
        self.save('food_log', event_id=str(uuid4()), description='Apple', calories=90, protein_g=0)
        self.assertEqual(bunny_read.read(self.reader, {'action': 'today'})['data']['nutrition']['logged_calories'], 280)
        self.assertEqual(self.ask('SELECT status FROM nutrition_reconciliation')['rows'], [('matched',)])

    def test_lifting_and_cardio_have_separate_plans_and_completions(self):
        routine = self.save('routine_save', name='Push', sets=[{'exercise': 'Bench', 'weight': 90, 'reps': 8}])
        program = self.save('program_save', name='Week', mode='cycle',
                            steps=[{'routine_id': routine['id']}, {'routine_id': None}])
        self.save('program_activate', program_id=program['id'], program_revision=program['revision'], expected_revision=0)
        self.save('endurance_start', expected_state_revision=0, plan={
            'kind': 'foundation', 'name': 'Run', 'weekdays': [0, 2, 4], 'expected_revision': 0})
        def today():
            return bunny_read.read(self.reader, {'action': 'today'})['data']
        initial = today()
        self.assertEqual(initial['lifting']['scheduled']['name'], 'Push')
        self.assertEqual(initial['cardio']['scheduled'][0]['date'], self.day)
        live = self.save('training_session', mode='start', routine_id=routine['id'])
        self.assertEqual(today()['lifting']['in_progress']['routine_id'], routine['id'])
        live['sets'][0]['completed'] = True
        self.save('training_session', mode='finish', id=live['id'], expected_revision=live['revision'], sets=live['sets'])
        self.save('endurance_run_save', distance_m=1609, moving_seconds=600)
        self.assertEqual(today()['lifting']['scheduled']['status'], 'completed')
        self.assertEqual(today()['cardio']['completed'][0]['distance_m'], 1609)
        self.assertEqual(self.ask('SELECT s.exercise, s.reps FROM training_sets s JOIN workout_sessions w '
                                  'ON w.id=s.session_id')['rows'], [('Bench', 8)])
        self.assertEqual(self.ask("SELECT body->>'distance_m' FROM records WHERE kind='run'")['rows'], [(1609,)])
        self.day = '2026-11-03'
        self.assertEqual(today()['lifting']['scheduled']['status'], 'rest')

    def test_projection_filters_nested_data_raw_files_and_expired_runs(self):
        with self.store.connection() as db:
            for kind in ('chat_turn', 'chat_attachment', 'bodyspec_scan_source', 'personal_record', 'new_kind'):
                self.store.put(db, kind, 'test', {'text': 'SECRET'})
            self.store.put(db, 'recipe', 'r', {'name': 'Soup', 'photo': 'SECRET',
                           'ingredients': [{'name': 'Water', 'notes': 'SECRET'}], 'instructions': {'nested': 'SECRET'}})
            self.store.put(db, 'endurance_activity', 'old', {'id': 'old', 'date': self.day, 'source': 'strava',
                            'distance_m': 2000, 'fetched_at': 0})
            db.execute("INSERT INTO body_scans(id,day,lean_mass_lb,report_reference) VALUES ('scan',?,95,'SECRET')", (self.day,))
            db.execute("INSERT INTO daily_metrics(day,weight_lb,notes) VALUES (?,143,'SECRET')", (self.day,))
            db.commit()
        self.assertEqual(self.ask('SELECT weight_lb FROM daily_metrics')['rows'], [(143,)])
        self.assertEqual(self.ask('SELECT lean_mass_lb FROM body_scans')['rows'], [(95,)])
        self.assertNotIn('SECRET', str(self.ask('SELECT * FROM records')))
        self.assertEqual(self.ask('SELECT distinct kind FROM records')['rows'], [('recipe',)])
        self.assertEqual(self.ask("SELECT i.value->>'name' FROM records, json_each(body, '$.ingredients') i")['rows'], [('Water',)])
        schema = bunny_read.read(self.reader, {'action': 'schema'})['data']
        self.assertNotIn('notes', str(schema))
        self.assertNotIn('documents', schema['tables'])

    def test_query_limits_and_no_writes_even_to_disposable_copy(self):
        for sql in ['DELETE FROM daily_metrics', 'PRAGMA database_list', 'SELECT * FROM documents',
                    'SELECT * FROM web_bunny_keys', 'SELECT notes FROM daily_metrics', 'SELECT * FROM source_tabs',
                    'SELECT * FROM sqlite_schema', 'SELECT * FROM conversation', 'SELECT 1; SELECT 2',
                    'ATTACH DATABASE ":memory:" AS other', 'SELECT randomblob(12)', 'SELECT load_extension("x")']:
            with self.subTest(sql=sql), self.assertRaises(Invalid):
                self.ask(sql)
        many = self.ask('WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n WHERE x<200) SELECT x FROM n')
        self.assertTrue(many['truncated'])
        self.assertEqual(len(many['rows']), 100)
        with self.reader.connection() as db, self.assertRaises(sqlite3.OperationalError):
            db.execute('DELETE FROM daily_metrics')
        with self.assertRaises(Invalid):
            bunny_read.read(self.store, {'action': 'today'})

    def test_http_authorization_is_account_bound_revocable_and_separate(self):
        server = make_server(self.store, '127.0.0.1', 0, 'https://sunday.test', 'x'*40, dev=True)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        auth = server.auth
        owner = auth.login({'token': auth.issue(), 'username': 'one', 'password': 'test owner password'}, 'setup')
        guest = auth.login({'username': 'two', 'password': 'test guest password'}, 'signup')
        guest_id = auth.account(guest)['id']
        self.save('food_log', event_id=str(uuid4()), description='Private food', calories=400, protein_g=40)
        def post(path, body, key=None, session=None, origin=None, expected=200):
            headers = {'Content-Type': 'application/json'}
            if origin:
                headers['Origin'] = origin
            if key:
                headers['Authorization'] = 'Bearer ' + key
            if session:
                headers['Cookie'] = 'sunday-dev=' + session
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port)
            conn.request('POST', path, json.dumps(body), headers)
            res = conn.getresponse()
            data = json.loads(res.read())
            conn.close()
            self.assertEqual(res.status, expected, data.get('error'))
            self.assertEqual(res.getheader('Cache-Control'), 'no-store')
            return data
        manage = '/api/account/bunny'
        read = '/api/bunny/v1/read'
        today = {'action': 'today'}
        def access(mode, account=guest_id, session=guest, **kw):
            return post(manage, {'mode': mode, 'account_id': account}, session=session, origin='https://sunday.test', **kw)
        self.assertFalse(access('status')['enabled'])
        access('issue', 'owner', expected=400)
        post(manage, {'mode': 'issue', 'account_id': guest_id}, session=guest, origin='https://evil.test', expected=403)
        post(read, today, session=owner, expected=401)
        post(read, today, auth.issue_agent_key(owner), expected=401)
        post(read, today, 'x'*40, expected=401)
        key = access('issue')['key']
        self.assertEqual(access('status'), {'enabled': True})
        self.assertNotIn('Private food', str(post(read, today, key)))
        self.assertEqual(post(read, {'action': 'query', 'sql': 'SELECT count(*) FROM daily_metrics'}, key)['data']['rows'], [[0]])
        post(read, {**today, 'account_id': 'owner'}, key, expected=400)
        post(read, {'action': 'food_log'}, key, expected=400)
        post('/action', {'action': 'daily'}, key, expected=401)
        post(manage, {'mode': 'issue', 'account_id': guest_id}, key, origin='https://sunday.test', expected=401)
        fresh = access('issue')['key']
        post(read, today, key, expected=401)
        self.assertTrue(post(read, today, fresh))
        access('revoke')
        post(read, today, fresh, expected=401)
        self.assertTrue(auth.valid(guest))
        self.assertTrue(auth.valid(owner))
