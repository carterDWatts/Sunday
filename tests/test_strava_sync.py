import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from grocery import Store, Invalid
from strava_sync import StravaSync, StravaError, normalize, save_private


def activity(oid=123, **changes):
    return {'id': oid, 'athlete': {'id': 42}, 'name': 'Morning run', 'sport_type': 'Run',
            'start_date': datetime.now(timezone.utc).isoformat(),
            'start_date_local': '2026-11-29T08:00:00Z',
            'distance': 5102.25, 'moving_time': 1800, 'elapsed_time': 1912,
            'total_elevation_gain': 31.25, **changes}


class StravaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root/'health.sqlite')
        self.path = self.root/'strava.local.json'
        self.config = {'account_id': 'owner', 'athlete_id': 42, 'client_id': 'sample-client',
                       'client_secret': 'sample-secret', 'access_token': 'sample-access',
                       'refresh_token': 'sample-refresh', 'expires_at': time.time()+3600,
                       'webhook_key': 'w'*40, 'verify_token': 'v'*40, 'subscription_id': 99}
        save_private(self.path, self.config)
        self.sync = StravaSync(self.store, self.path)

    def tearDown(self):
        self.sync.close()
        self.temp.cleanup()

    def event(self, oid=123, **changes):
        return {'subscription_id':99, 'owner_id':42, 'object_type':'activity',
                'aspect_type':'create', 'object_id':oid, **changes}

    def records(self):
        with self.store.connection() as db: return self.store.all(db, 'endurance_activity')

    def test_import_matches_an_active_plan_without_open_app(self):
        from datetime import date
        today=date.today().isoformat();day=date.fromisoformat(today).weekday()
        plan=self.store.dispatch('endurance_start',{'request_id':'start','expected_state_revision':0,'start_date':today,
            'plan':{'expected_revision':0,'weekdays':sorted([day,(day+2)%7,(day+4)%7])}})
        self.sync.webhook(self.event())
        with patch('strava_sync.request_json',return_value=activity(start_date_local=today+'T08:00:00Z')):
            self.sync.drain_one()
        active=self.store.dispatch('endurance')['active']
        self.assertEqual(active['plan_id'],plan['id']);self.assertEqual(len(active['attempts']),1)
        with self.store.connection() as db:
            job=self.store.get(db,'endurance_coach_state','current')
        self.assertEqual(job['status'],'queued','Import queues coaching without an open app')
        self.assertEqual(active['attempts'][0]['activity_id'],'strava:123')
        self.assertIsNone(active['attempts'][0]['completion'])

    def test_precision_dates_and_missing_heart_rate(self):
        row = normalize(activity(), 42)
        self.assertEqual(row['distance_m'], 5102.25)
        self.assertEqual(row['elevation_m'], 31.25)
        self.assertEqual(row['date'], '2026-11-29')
        self.assertIsNone(row['average_heartrate'])
        self.assertNotIn('map', row)
        self.assertNotIn('start_latlng', row)
        self.assertIsNone(normalize(activity(sport_type='Ride'), 42))
        for sport in ['Run', 'TrailRun', 'VirtualRun']:
            self.assertIsNotNone(normalize(activity(sport_type=sport), 42))
        for invalid in [-1, float('nan'), float('inf'), True, '5000']:
            with self.assertRaises(Invalid): normalize(activity(distance=invalid), 42)
        with self.assertRaises(Invalid): normalize(activity(athlete={'id':43}), 42)

    def test_account_isolation_and_no_credentials_in_view(self):
        self.assertEqual(self.sync.view('other'), {'available':False})
        with self.assertRaises(Invalid): self.sync.schedule('other')
        public = json.dumps(self.sync.view('owner'))
        self.assertNotIn('sample-', public)
        self.assertNotIn('athlete_id', public)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_duplicate_and_reordered_webhooks_fetch_current_record(self):
        for kind in ['create','update','delete','create']:
            self.sync.webhook(self.event(aspect_type=kind))
        with patch('strava_sync.request_json', return_value=activity(name='Latest name')) as fetch:
            self.assertTrue(self.sync.drain_one())
            self.assertFalse(self.sync.drain_one())
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.records()[0]['name'], 'Latest name')

    def test_webhook_arriving_during_fetch_is_not_lost(self):
        self.sync.webhook(self.event())
        def fetch(*args, **kwargs):
            self.sync.webhook(self.event(aspect_type='update'))
            return activity()
        with patch('strava_sync.request_json', side_effect=fetch): self.sync.drain_one()
        with patch('strava_sync.request_json', return_value=activity(name='Newer')):
            self.assertTrue(self.sync.drain_one())
        self.assertEqual(self.records()[0]['name'], 'Newer')

    def test_delete_verifies_404_and_preserves_manual_records(self):
        self.sync.save_activity(self.config, activity())
        with self.store.connection() as db:
            self.store.put(db,'endurance_activity','manual:1',{'id':'manual:1','source':'manual'})
            self.store.put(db,'workout_session','lift',{'id':'lift'})
            db.commit()
        self.sync.webhook(self.event(aspect_type='delete'))
        with patch('strava_sync.request_json', side_effect=StravaError(404)): self.sync.drain_one()
        self.assertEqual([r['id'] for r in self.records()], ['manual:1'])
        with self.store.connection() as db: self.assertIsNotNone(self.store.get(db,'workout_session','lift'))

    def test_changed_sport_removes_import(self):
        self.sync.save_activity(self.config, activity())
        self.sync.webhook(self.event(aspect_type='update'))
        with patch('strava_sync.request_json', return_value=activity(sport_type='Ride')): self.sync.drain_one()
        self.assertEqual(self.records(), [])

    def test_refresh_rotates_and_persists_tokens(self):
        self.config['expires_at'] = 0
        save_private(self.path, self.config)
        fresh = {'access_token':'rotated-access','refresh_token':'rotated-refresh','expires_at':time.time()+3600}
        self.sync.webhook(self.event())
        with patch('strava_sync.request_json', side_effect=[fresh,activity()]) as fetch: self.sync.drain_one()
        self.assertEqual(json.loads(self.path.read_text())['refresh_token'],'rotated-refresh')
        self.assertEqual(fetch.call_args.kwargs['token'],'rotated-access')
        self.assertEqual(len(self.records()),1)

    def test_401_refreshes_once_then_retries(self):
        fresh = {'access_token':'rotated','refresh_token':'refresh2','expires_at':time.time()+3600}
        self.sync.webhook(self.event())
        with patch('strava_sync.request_json', side_effect=[StravaError(401),fresh,activity()]) as fetch: self.sync.drain_one()
        self.assertEqual(fetch.call_count,3)
        self.assertEqual(len(self.records()),1)

    def test_revocation_purges_only_strava_and_clears_tokens(self):
        self.sync.save_activity(self.config,activity())
        with self.store.connection() as db:
            self.store.put(db,'endurance_activity','manual:1',{'id':'manual:1','source':'manual'});db.commit()
        self.sync.webhook(self.event(oid=42,object_type='athlete',updates={'authorized':'false'}))
        with patch('strava_sync.request_json', side_effect=[StravaError(401),StravaError(400)]): self.sync.drain_one()
        self.assertFalse(self.sync.view('owner')['connected'])
        self.assertEqual(self.sync.view('owner')['error'],'Reconnect Strava')
        self.assertEqual([r['id'] for r in self.records()],['manual:1'])
        self.assertNotIn('access_token',json.loads(self.path.read_text()))

    def test_unverified_revocation_event_does_not_delete(self):
        self.sync.save_activity(self.config,activity())
        self.sync.webhook(self.event(oid=42,object_type='athlete',updates={'authorized':'false'}))
        with patch('strava_sync.request_json',return_value={'id':42}): self.sync.drain_one()
        self.assertEqual(len(self.records()),1)
        self.assertTrue(self.sync.view('owner')['connected'])

    def test_rate_limit_pauses_all_jobs_and_survives_restart(self):
        self.sync.webhook(self.event())
        self.sync.webhook(self.event(oid=124))
        with patch('strava_sync.request_json',side_effect=StravaError(429,7200)) as fetch:
            self.sync.drain_one()
            self.assertFalse(self.sync.drain_one())
            self.sync.enqueue('refresh')
            restarted = StravaSync(self.store,self.path)
            self.assertFalse(restarted.drain_one())
        self.assertEqual(fetch.call_count,1)
        self.assertGreater(self.sync.metadata()['retry_at'],time.time()+7100)

    def test_network_failure_is_durable_and_recovers(self):
        self.sync.webhook(self.event())
        with patch('strava_sync.request_json',side_effect=StravaError(502)): self.sync.drain_one()
        restarted = StravaSync(self.store,self.path)
        with restarted.queue() as db: db.execute('UPDATE jobs SET available=0');db.commit()
        with patch('strava_sync.request_json',return_value=activity()): restarted.drain_one()
        self.assertEqual(len(self.records()),1)
        self.assertIsNone(restarted.view('owner')['error'])

    def test_reconciliation_removes_deleted_runs_after_success(self):
        self.sync.save_activity(self.config,activity(999))
        self.sync.schedule('owner')
        with patch('strava_sync.request_json',return_value=[activity(),activity(124,sport_type='Ride')]): self.sync.drain_one()
        self.assertEqual([r['source_id'] for r in self.records()],['123'])

    def test_partial_pagination_never_prunes_existing_records(self):
        self.sync.save_activity(self.config,activity(999))
        self.sync.schedule('owner')
        with patch('strava_sync.request_json',side_effect=[[activity(i+1) for i in range(100)],StravaError(502)]): self.sync.drain_one()
        self.assertIn('999',[r['source_id'] for r in self.records()])
        with self.sync.queue() as db: db.execute('UPDATE jobs SET available=0');db.commit()
        with patch('strava_sync.request_json',side_effect=[[activity(i+1) for i in range(100)],[activity(101)]]): self.sync.drain_one()
        self.assertEqual(len(self.records()),101)
        self.assertNotIn('999',[r['source_id'] for r in self.records()])

    def test_webhook_validation_and_account_binding(self):
        with self.assertRaises(Invalid): self.sync.webhook(self.event(subscription_id=98))
        self.sync.webhook(self.event(owner_id=43))
        self.assertFalse(self.sync.drain_one())
        with self.assertRaises(Invalid): self.sync.webhook(self.event(object_id='../123'))
        self.assertEqual(self.sync.challenge({'hub.mode':['subscribe'],'hub.verify_token':['v'*40],'hub.challenge':['test']}),{'hub.challenge':'test'})
        for query in [{},{'hub.mode':['subscribe'],'hub.verify_token':['wrong'],'hub.challenge':['test']}]:
            with self.assertRaises(Invalid): self.sync.challenge(query)

    def test_background_worker_imports_without_any_app_request(self):
        with patch('strava_sync.request_json',return_value=[activity()]):
            self.sync.start()
            deadline = time.monotonic()+3
            while not self.records() and time.monotonic()<deadline: self.sync.stop.wait(.02)
        self.assertEqual(len(self.records()),1)

    def test_expired_cached_records_not_shown(self):
        self.sync.save_activity(self.config,activity())
        with self.store.connection() as db:
            row=self.store.get(db,'endurance_activity','strava:123');row['fetched_at']=0
            self.store.put(db,'endurance_activity',row['id'],row);db.commit()
        self.assertEqual(self.sync.view('owner')['count'],0)

    def test_subscription_reuses_same_callback_and_rejects_another(self):
        existing={'id':99,'callback_url':'https://sunday.test'+self.sync.webhook_path()}
        with patch('strava_sync.request_json',return_value=[existing]) as fetch:
            self.assertEqual(self.sync.subscribe('https://sunday.test'),{'subscribed':True})
            self.assertEqual(fetch.call_count,1)
        with patch('strava_sync.request_json',return_value=[{**existing,'callback_url':'https://elsewhere.test'}]):
            with self.assertRaises(Invalid): self.sync.subscribe('https://sunday.test')


if __name__ == '__main__': unittest.main()
