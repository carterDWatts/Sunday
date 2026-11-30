import copy
import unittest
from grocery import Invalid
from endurance import plus
from endurance_goals import MILE, build_goal
from endurance_plans import prescription
from tests import test_endurance_goals as fixtures


class PracticeTests(unittest.TestCase):
    setUp=fixtures.EnduranceGoalTests.setUp
    tearDown=fixtures.EnduranceGoalTests.tearDown
    call=fixtures.EnduranceGoalTests.call
    view=fixtures.EnduranceGoalTests.view
    active=fixtures.EnduranceGoalTests.active
    review=fixtures.EnduranceGoalTests.review
    adjust=fixtures.EnduranceGoalTests.adjust
    start=fixtures.EnduranceGoalTests.start
    finish=fixtures.EnduranceGoalTests.finish

    def practice(self, **args):
        return self.start({'mode':'practice','distance_m':MILE},**args)

    def test_repeats_start_before_small_steps_in_both_units(self):
        for units in ('imperial','metric'):
            p=build_goal({'starting_point':{'mode':'practice','distance_m':MILE},'distance_units':units})
            distances=[prescription(w)['continuous_distance_m'] for w in p['workouts']]
            self.assertEqual(distances[:3],[MILE]*3)
            self.assertAlmostEqual(distances[3],MILE+(MILE*.1 if units=='imperial' else 100))
            self.assertEqual(distances[3:6],[distances[3]]*3)
            self.assertTrue(all(w['intensity']=='easy' for w in p['workouts']))
            self.assertEqual(distances[-1],5000)
        with self.assertRaises(Invalid):build_goal({'goal_type':'marathon','starting_point':{'mode':'practice','distance_m':MILE}})
        for invalid in (0,-1,6000):
            with self.assertRaises(Invalid):build_goal({'starting_point':{'mode':'practice','distance_m':invalid}})

    def test_three_comfortable_runs_unlock_small_increase(self):
        self.practice();original=copy.deepcopy(self.active()['original_schedule'])
        for count in range(1,4):
            self.finish(distance=MILE,continuous=True,difficulty=3)
            a=self.active()
            self.assertEqual(a['cursor'],count)
            self.assertAlmostEqual(a['schedule'][0]['prescription']['distance_m'],MILE if count<3 else MILE*1.1)
        self.assertEqual(a['original_schedule'],original)
        self.assertEqual(a['progression']['comfortable_runs'],0)
        self.assertTrue(all(r['prescription']['distance_m']==MILE for r in a['attempts']))

    def test_missing_feedback_never_unlocks_distance(self):
        for continuous,difficulty in ((False,3),(True,None),(False,None)):
            self.practice()
            for _ in range(5):self.finish(distance=MILE,continuous=continuous,difficulty=difficulty)
            a=self.active();self.assertEqual(a['cursor'],2)
            self.assertEqual(a['progression']['comfortable_runs'],0)
            self.assertAlmostEqual(a['schedule'][0]['prescription']['distance_m'],MILE)

    def test_difficult_run_resets_streak_and_pain_keeps_pause(self):
        self.practice()
        self.finish(distance=MILE,continuous=True,difficulty=3)
        self.finish(distance=MILE,continuous=True,difficulty=2)
        self.assertEqual(self.active()['progression']['comfortable_runs'],0)
        for i in range(2):self.finish(distance=MILE,continuous=True,difficulty=3)
        self.assertEqual(self.active()['cursor'],2)
        self.finish(distance=MILE,continuous=True,difficulty=3)
        self.assertEqual(self.active()['cursor'],3)
        self.finish(distance=MILE*1.1,continuous=True,difficulty=3,pain=True)
        self.assertTrue(self.active()['paused']);self.assertEqual(self.active()['schedule'],[])

    def test_correction_relocks_phase_and_time_does_not_progress(self):
        self.practice()
        for _ in range(3):self.finish(distance=MILE,continuous=True,difficulty=3)
        a=self.active();first=a['attempts'][0]
        self.call('endurance_feedback',id=first['id'],expected_revision=first['revision'],continuous=False)
        self.assertEqual(self.active()['cursor'],2)
        self.today=plus(self.today,30)
        self.assertEqual(self.active()['cursor'],2)
        self.assertEqual(self.active()['original_schedule'],a['original_schedule'])

    def test_selection_can_be_paused_without_scheduling_or_import_matching(self):
        self.call('endurance_beginner');old=self.active()
        self.call('endurance_start',expected_state_revision=self.view()['state']['revision'],paused=True,
                  plan={'expected_revision':0,'kind':'goal','starting_point':{'mode':'practice','distance_m':MILE}})
        a=self.active();self.assertNotEqual(a['id'],old['id']);self.assertTrue(a['paused'])
        self.assertEqual(a['schedule'],[]);self.assertTrue(a['original_schedule'])
        self.call('endurance_run_save',date=self.today,distance_m=MILE,moving_seconds=800)
        self.assertEqual(self.active()['attempts'],[])
        self.practice();self.assertTrue(self.active()['paused'],'Changing plan preserves a pause unless explicitly resumed')
        self.adjust('resume');self.assertFalse(self.active()['paused'])

    def test_day_changes_preserve_practice_policy_and_original(self):
        p=self.practice();old=self.active()
        self.call('endurance_plan_save',id=p['id'],expected_revision=p['revision'],weekdays=[1,3,5])
        self.assertEqual(self.active()['plan']['progression_policy'],p['progression_policy'])
        self.assertEqual(self.active()['original_schedule'],old['original_schedule'])

    def test_short_recording_cannot_count_as_full_practice_run(self):
        self.practice();self.today=self.active()['schedule'][0]['date']
        self.call('endurance_run_save',date=self.today,distance_m=MILE*.92,moving_seconds=800)
        with self.assertRaises(Invalid):self.review(completion='completed',continuous=True,difficulty=3)
        self.review(completion='shortened',continuous=True,difficulty=3)
        self.assertEqual(self.active()['progression']['comfortable_runs'],0)
        self.assertEqual(self.active()['cursor'],0)
