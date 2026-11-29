import copy
import unittest
from datetime import date
from grocery import Invalid, Store
from endurance import plus
from endurance_goals import DISTANCES, MILE, build_goal, starting_suggestion
from endurance_plans import prescription
from tests import test_endurance as fixtures
from pathlib import Path


class EnduranceGoalTests(unittest.TestCase):
    setUp=fixtures.EnduranceTests.setUp
    tearDown=fixtures.EnduranceTests.tearDown
    call=fixtures.EnduranceTests.call
    view=fixtures.EnduranceTests.view
    active=fixtures.EnduranceTests.active
    review=fixtures.EnduranceTests.review
    adjust=fixtures.EnduranceTests.adjust

    def start(self, point=None, goal='5k', **args):
        return self.call('endurance_start', expected_state_revision=self.view()['state']['revision'],
                         plan={'expected_revision':0,'kind':'goal','goal_type':goal,
                               'starting_point':point or {'mode':'new'}, **args})

    def finish(self, distance=2500, continuous=False, **review):
        self.today=self.active()['schedule'][0]['date']
        self.call('endurance_run_save', date=self.today, distance_m=distance, moving_seconds=1800)
        return self.review(completion='completed',continuous=continuous,**review)

    def test_named_and_custom_goals_have_exact_endpoints_in_both_units(self):
        for units in ('imperial','metric'):
            for key,(_,target) in DISTANCES.items():
                with self.subTest(goal=key,units=units):
                    p=build_goal({'goal_type':key,'distance_units':units,'starting_point':{'mode':'distance','distance_m':MILE}})
                    self.assertEqual(p['target_distance_m'],target)
                    self.assertAlmostEqual(prescription(p['workouts'][-1])['continuous_distance_m'],target)
                    self.assertLessEqual(len(p['workouts']),420)
                    self.assertTrue(all(prescription(w)['continuous_distance_m']<=target for w in p['workouts']))
        p=self.start({'mode':'distance','distance_m':MILE},'distance',target_distance_m=3*MILE)
        self.assertEqual(p['name'],'3 mi')
        self.assertEqual(p['goals'][-1]['target'],3*MILE)

    def test_rounding_thresholds_terminate_with_practical_targets(self):
        for baseline in (.1,.2,.3,2.39,2.4,2.49,2.5,2.51,2.6,4.999):
            p=build_goal({'goal_type':'half','starting_point':{'mode':'distance','distance_m':baseline*MILE}})
            distances=[prescription(w)['continuous_distance_m'] for w in p['workouts']]
            self.assertLessEqual(distances[0],baseline*MILE+.001)
            self.assertTrue(all(d>0 for d in distances))
            self.assertLess(len(distances),360)

    def test_new_runner_starts_with_short_intervals_and_rest_days(self):
        self.start();a=self.active();first=a['schedule'][0]['prescription']
        self.assertEqual([s['seconds'] for s in first['steps'] if s['kind']=='run'],[60]*8)
        self.assertEqual(len(a['schedule']),27)
        self.assertTrue(all((date.fromisoformat(b['date'])-date.fromisoformat(a['date'])).days>=2 for a,b in zip(a['schedule'],a['schedule'][1:])))
        self.assertEqual(a['plan']['goals'][-1]['title'],'5K')

    def test_current_ability_selects_a_relevant_start(self):
        for mode,seconds,first in [('run_walk',120,90),('time',600,180),('time',1800,1800)]:
            p=self.start({'mode':mode,'seconds':seconds})
            self.assertEqual(p['workouts'][0]['steps'][1]['seconds'],first)
        p=self.start({'mode':'distance','distance_m':3*MILE},'10k')
        self.assertEqual(p['training_stage'],'distance')
        self.assertAlmostEqual(p['workouts'][0]['steps'][1]['distance_m'],1.9*MILE)

    def test_recent_run_suggestion_requires_confirmation_and_recent_evidence(self):
        self.call('endurance_run_save',date=self.today,distance_m=2*MILE,moving_seconds=1200)
        v=self.view();self.assertFalse(v['starting_suggestion']['confirmed_run_only']);self.assertIsNone(v['active'])
        run=v['activities'][0]
        self.call('endurance_run_review',id=run['id'],expected_revision=0,continuous=True,intensity='easy')
        self.assertTrue(self.view()['starting_suggestion']['confirmed_run_only'])
        self.today=plus(self.today,29);self.assertIsNone(self.view()['starting_suggestion'])

    def test_recent_run_filter_honors_corrections_and_never_bypasses_pending_reviews(self):
        runs={'one':{'id':'one','date':self.today,'distance_m':2000,'moving_seconds':1000}}
        linked={'activity_id':'one','completion':'completed','continuous':True,'updated_at':1}
        for correction in ({'continuous':False},{'continuous':True,'pain':True},{'continuous':True,'difficulty':1}):
            result=starting_suggestion(runs,{'one':dict(correction,updated_at=2)},[linked],self.today)
            self.assertFalse(result and result['confirmed_run_only'])
        self.assertIsNone(starting_suggestion(runs,{'one':{'continuous':True}},[dict(linked,completion=None)],self.today))
        self.assertIsNone(starting_suggestion(runs,{},[],plus(self.today,-1)))
        other=Store(Path(self.s.path).parent/'another.sqlite')
        self.assertIsNone(other.dispatch('endurance')['starting_suggestion'])

    def test_preview_is_read_only_and_uses_same_first_run_as_start(self):
        args={'kind':'goal','goal_type':'mile','starting_point':{'mode':'new'}}
        before=self.view()
        preview=self.s.dispatch('endurance_preview',{'plan':args,'start_date':self.today})
        self.assertEqual(self.view(),before)
        self.start(goal='mile')
        self.assertEqual(preview['first_run']['prescription'],self.active()['schedule'][0]['prescription'])
        for invalid in ({},{'plan':None},{'plan':args,'start_date':plus(self.today,-1)}):
            with self.assertRaises(Invalid):self.s.dispatch('endurance_preview',invalid)

    def test_foundation_extends_using_actual_distance_and_preserves_history(self):
        self.start({'mode':'time','seconds':1800})
        original=copy.deepcopy(self.active()['original_schedule'])
        for _ in range(3):self.finish(distance=3500,continuous=True)
        a=self.active()
        self.assertEqual(a['plan']['training_stage'],'distance');self.assertFalse(a['complete'])
        self.assertEqual(a['plan']['distance_stage_baseline_m'],3500)
        self.assertEqual(a['original_schedule'],original)
        self.assertEqual(a['cursor'],3)
        self.assertTrue(all(r['prescription']['continuous_seconds']==1800 for r in a['attempts']))
        self.assertFalse(a['goal_reached'])
        self.assertTrue(a['milestones'][0]['achieved_date'])
        p=a['plan'];self.call('endurance_plan_save',id=p['id'],expected_revision=p['revision'],weekdays=[1,3,5])
        self.assertEqual(self.active()['plan']['distance_stage_baseline_m'],3500)

    def test_mixed_recording_does_not_turn_thirty_minutes_into_five_k(self):
        self.start({'mode':'time','seconds':1800})
        for _ in range(3):self.finish(distance=6000)
        a=self.active();self.assertTrue(a['needs_distance']);self.assertFalse(a['goal_reached'])
        self.assertTrue(all(not m['achieved_date'] for m in a['milestones']))
        self.adjust('baseline',distance_m=3500)
        self.assertFalse(self.active()['needs_distance']);self.assertTrue(self.active()['schedule'])

    def test_earlier_or_inactive_reviews_cannot_choose_a_new_distance_baseline(self):
        self.start({'mode':'time','seconds':1800})
        for _ in range(3):self.finish(distance=3500)
        first=self.active()['attempts'][0]
        self.call('endurance_feedback',id=first['id'],expected_revision=first['revision'],continuous=True)
        self.assertTrue(self.active()['needs_distance'])
        last=self.active()['attempts'][-1];old=self.active()
        self.start({'mode':'new'},'10k');current=self.active()
        self.call('endurance_feedback',id=last['id'],expected_revision=last['revision'],continuous=True)
        self.assertEqual(self.active()['id'],current['id'])
        self.assertEqual(self.active()['plan'],current['plan'])
        self.assertEqual(self.active()['cursor'],current['cursor'])
        with self.s.connection() as db:
            self.assertEqual(self.s.get(db,'endurance_enrollment',old['id'])['plan']['training_stage'],'run_walk')

    def test_early_confirmed_goal_stops_future_training_without_erasing_records(self):
        self.start(goal='mile');self.finish(distance=2*MILE,continuous=True)
        a=self.active();self.assertTrue(a['goal_reached']);self.assertEqual(a['schedule'],[])
        self.assertEqual(len(a['attempts']),1);self.assertEqual(len(a['original_schedule']),27)

    def test_unconfirmed_final_distance_repeats_instead_of_claiming_goal(self):
        self.start({'mode':'distance','distance_m':MILE},'mile')
        for _ in range(3):self.finish(distance=MILE,continuous=False)
        a=self.active();self.assertFalse(a['complete']);self.assertIsNone(a['goal_reached']);self.assertEqual(a['cursor'],2)
        self.finish(distance=MILE,continuous=True)
        self.assertTrue(self.active()['goal_reached'])

    def test_difficulty_missed_runs_and_pain_keep_goal_progress_adaptive(self):
        self.start({'mode':'distance','distance_m':MILE})
        before=self.active()['schedule'][0]['prescription']
        self.finish(difficulty=2);self.assertEqual(self.active()['cursor'],0)
        self.today=plus(self.today,30);self.assertEqual(self.active()['schedule'][0]['prescription'],before)
        self.finish(pain=True);self.assertTrue(self.active()['paused']);self.assertEqual(self.active()['schedule'],[])

    def test_changing_goal_preserves_past_attempts(self):
        self.start();self.finish();old=self.active()
        self.start({'mode':'distance','distance_m':2*MILE},'10k')
        self.assertNotEqual(old['id'],self.active()['id'])
        with self.s.connection() as db:
            self.assertEqual(self.s.get(db,'endurance_enrollment',old['id'])['original_schedule'],old['original_schedule'])
            self.assertTrue(self.s.get(db,'endurance_attempt',old['attempts'][0]['id']))
        p=self.active()['plan']
        with self.assertRaises(Invalid):self.call('endurance_plan_save',id=p['id'],expected_revision=p['revision'],goal_type='half')

    def test_invalid_start_cannot_replace_existing_active_goal(self):
        self.start();before=self.active()
        for point in ({'mode':'distance','distance_m':0},{'mode':'time','seconds':0},{'mode':'distance','distance_m':float('nan')},{'mode':'whatever'}):
            with self.assertRaises((Invalid,ValueError)):self.start(point)
        self.assertEqual(self.active()['id'],before['id']);self.assertEqual(len(self.view()['plans']),1)


if __name__=='__main__':unittest.main()
