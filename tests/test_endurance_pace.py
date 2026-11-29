import copy
import math
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from endurance_pace import learn_paces
from grocery import Store, Invalid

MILE = 1609.344
TODAY = '2026-11-29'


class PaceLearningTests(unittest.TestCase):
    def sample(self, ident='one', pace=600, day=TODAY, intensity='easy', **review):
        return ({'id': ident, 'date': day, 'distance_m': MILE * 2, 'moving_seconds': pace * 2},
                {'id': ident, 'continuous': True, 'intensity': intensity, **review})

    def learn(self, samples, attempts=()):
        return learn_paces({r['id']: r for r, _ in samples}, {r['id']: v for r, v in samples}, attempts, TODAY)

    def test_requires_run_only_and_known_effort(self):
        for fields in ({'continuous': False}, {'intensity': None}, {'pain': True}):
            self.assertEqual(self.learn([self.sample(**fields)]), {})
        self.assertAlmostEqual(self.learn([self.sample()])['easy']['seconds_per_m'] * MILE, 600)

    def test_recent_median_adapts_without_chasing_one_fast_outlier(self):
        samples = [self.sample(str(i), pace=p, day=f'2026-11-{20+i:02}')
                   for i, p in enumerate([660, 650, 640, 630, 620])]
        self.assertAlmostEqual(self.learn(samples)['easy']['seconds_per_m'] * MILE, 640)
        samples.append(self.sample('fast', pace=200))
        profile = self.learn(samples)['easy']
        self.assertEqual(profile['samples'], 5)
        self.assertNotIn('0', profile['activity_ids'])
        self.assertAlmostEqual(profile['seconds_per_m'] * MILE, 630)

    def test_effort_groups_remain_separate_and_hard_easy_runs_ease_target(self):
        for rating, expected in [(1, 660), (2, 630), (3, 600), (4, 600), (None, 600)]:
            profiles = self.learn([self.sample(difficulty=rating), self.sample('race', 400, intensity='hard')])
            self.assertAlmostEqual(profiles['easy']['seconds_per_m'] * MILE, expected)
            self.assertAlmostEqual(profiles['hard']['seconds_per_m'] * MILE, 400)
            self.assertNotIn('steady', profiles)

    def test_expired_future_and_invalid_measurements_do_not_teach(self):
        for day in ['2026-09-01', '2026-11-30']:
            self.assertEqual(self.learn([self.sample(day=day)]), {})
        for key, value in [('moving_seconds', 0), ('moving_seconds', math.nan), ('distance_m', math.inf), ('distance_m', 0), ('moving_seconds', 60), ('distance_m', 100), ('moving_seconds', True)]:
            r, v = self.sample();r[key] = value
            self.assertEqual(self.learn([(r, v)]), {})

    def test_pending_shortened_and_walking_attempts_cannot_learn_from_totals(self):
        sample = self.sample(updated_at=1)
        row = {'activity_id': 'one', 'prescription': {'intensity': 'easy'}, 'updated_at': 2}
        for fields in [{'completion': None}, {'completion': 'shortened'}, {'completion': 'completed', 'continuous': False}, {'completion': 'completed', 'continuous': True, 'pain': True}]:
            self.assertEqual(self.learn([sample], [{**row, **fields}]), {})
        row.update(completion='completed', continuous=True)
        self.assertIn('easy', self.learn([sample], [row]))
        # A later explicit correction also takes effect for historical plan runs.
        corrected = self.sample(continuous=False, updated_at=3)
        self.assertEqual(self.learn([corrected], [row]), {})


class PaceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.store = Store(Path(self.tmp.name)/'data.sqlite')
        self.today = '2026-11-02'
        self.clock = patch.object(Store, 'current_day', lambda *args: self.today);self.clock.start()

    def tearDown(self):
        self.clock.stop();self.tmp.cleanup()

    def call(self, action, **args):
        return self.store.dispatch(action, {'request_id': str(uuid4()), **args})

    def view(self):
        return self.store.dispatch('endurance')

    def test_standalone_log_plan_learning_snapshots_and_units(self):
        self.call('endurance_run_save', date='2026-11-01', distance_m=MILE*2, moving_seconds=1200, continuous=True, intensity='easy')
        self.call('endurance_start', expected_state_revision=0, plan={'expected_revision': 0})
        before = self.view()['active']['original_schedule']
        self.assertAlmostEqual(before[0]['prescription']['pace_target']['seconds_per_m']*MILE, 600)
        self.call('endurance_run_save', distance_m=MILE*2, moving_seconds=1320)
        attempt = self.view()['active']['attempts'][0]
        frozen = copy.deepcopy(attempt['prescription'])
        self.assertEqual(frozen['pace_target']['samples'], 1, 'A run cannot teach its own prior target')
        self.call('endurance_feedback', id=attempt['id'], expected_revision=attempt['revision'], completion='completed', continuous=True, difficulty=3)
        after = self.view();pace = after['active']['schedule'][0]['prescription']['pace_target']
        self.assertAlmostEqual(pace['seconds_per_m']*MILE, 630)
        self.assertEqual(after['active']['original_schedule'], before)
        self.assertEqual(after['active']['attempts'][0]['prescription'], frozen)
        for units in ('metric', 'imperial'):
            self.call('settings', unit_system=units)
            self.assertEqual(self.view()['pace_profiles'], after['pace_profiles'])

    def test_import_feedback_survives_refresh_but_not_source_expiration(self):
        with self.store.connection() as db:
            row = {'id': 'strava:7', 'source': 'strava', 'date': self.today, 'distance_m': MILE*2,
                   'moving_seconds': 1200, 'fetched_at': time.time()}
            self.store.put(db, 'endurance_activity', row['id'], row);db.commit()
        self.assertEqual(self.view()['pace_profiles'], {})
        self.call('endurance_run_review', id=row['id'], expected_revision=0, continuous=True, intensity='easy')
        with self.store.connection() as db:
            row['moving_seconds'] = 1260
            self.store.put(db, 'endurance_activity', row['id'], row);db.commit()
        self.assertAlmostEqual(self.view()['pace_profiles']['easy']['seconds_per_m']*MILE, 630)
        with self.store.connection() as db:
            row['fetched_at'] = 0;self.store.put(db, 'endurance_activity', row['id'], row);db.commit()
        self.assertEqual(self.view()['pace_profiles'], {})

    def test_review_revision_account_isolation_and_retry(self):
        run = self.call('endurance_run_save', distance_m=MILE, moving_seconds=600)
        args = {'request_id': 'stable', 'id': run['id'], 'expected_revision': 0, 'continuous': True, 'intensity': 'easy'}
        self.store.dispatch('endurance_run_review', args)
        self.store.dispatch('endurance_run_review', args)
        self.assertEqual(self.view()['pace_profiles']['easy']['samples'], 1)
        with self.assertRaises(Invalid):
            self.call('endurance_run_review', id=run['id'], expected_revision=0, continuous=False)
        other = Store(Path(self.tmp.name)/'other.sqlite')
        self.assertEqual(other.dispatch('endurance')['pace_profiles'], {})
        with self.assertRaises(Invalid):other.dispatch('endurance_run_review', args)
        self.call('endurance_run_review', id=run['id'], expected_revision=1, continuous=False)
        self.assertEqual(self.view()['pace_profiles'], {})


if __name__ == '__main__':unittest.main()
