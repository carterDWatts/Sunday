import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from datetime import date
from grocery import Store, Invalid
from endurance import plus, reconcile
from endurance_plans import foundation, prescription

class EnduranceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'health.sqlite');self.today='2026-11-02'
        self.clock=patch.object(Store,'current_day',lambda *args:self.today);self.clock.start()
    def tearDown(self):self.clock.stop();self.tmp.cleanup()
    def call(self,action,**args):return self.s.dispatch(action,{'request_id':str(uuid4()),**args})
    def view(self):return self.s.dispatch('endurance')
    def active(self):return self.view()['active']
    def start(self,**args):
        p=self.call('endurance_plan_save',expected_revision=0,**args)
        self.call('endurance_activate',expected_revision=self.view()['state']['revision'],plan_id=p['id'],plan_revision=p['revision'],start_date=self.today)
        return p
    def record(self,**args):
        return self.call('endurance_run_save',date=self.today,distance_m=2500,moving_seconds=1800,**args)
    def review(self,**args):
        r=self.active()['attempts'][-1]
        return self.call('endurance_feedback',id=r['id'],expected_revision=r['revision'],**args)
    def adjust(self,mode,**args):
        e=self.active();return self.call('endurance_adjust',mode=mode,enrollment_id=e['id'],expected_revision=e['revision'],**args)
    def test_foundation_has_27_sessions_and_time_not_distance_goal(self):
        p=self.start();a=self.active()
        self.assertEqual(len(p['workouts']),27)
        self.assertEqual(prescription(p['workouts'][-1])['continuous_seconds'],1800)
        self.assertIsNone(prescription(p['workouts'][-1])['distance_m'])
        self.assertTrue(all((date.fromisoformat(b['date'])-date.fromisoformat(a['date'])).days>=2 for a,b in zip(a['schedule'],a['schedule'][1:])))
    def test_calendar_does_not_advance_ability_or_change_original(self):
        self.start();before=self.active()['original_schedule'];self.today=plus(self.today,20);after=self.active()
        self.assertEqual(after['cursor'],0);self.assertEqual(before,after['original_schedule'])
        self.assertGreater(after['schedule'][-1]['date'],before[-1]['date'])
        self.assertEqual(after['adjustments'][-1]['reason'],'Missed session')
    def test_full_plan_flow_reaches_milestones(self):
        self.start()
        for i in range(27):
            self.today=self.active()['schedule'][0]['date'];self.record();self.review(completion='completed',difficulty=3)
            self.assertEqual(self.active()['cursor'],i+1)
        a=self.active();self.assertTrue(a['complete']);self.assertEqual(a['schedule'],[])
        self.assertTrue(all(m['achieved_date'] for m in a['milestones']))
        self.assertEqual(self.view()['analytics']['total_runs'],27)
    def test_optional_rating_is_not_required(self):
        self.start();self.record();self.review(completion='completed');self.assertEqual(self.active()['cursor'],1)
    def test_import_does_not_fabricate_interval_completion(self):
        self.start();self.record();self.assertEqual(self.active()['cursor'],0)
        self.assertIsNone(self.active()['attempts'][0]['completion'])
    def test_shortened_and_difficult_runs_repeat(self):
        for rating in (None,1,2):
            with self.subTest(rating=rating):
                self.start();self.record();self.review(completion='shortened',difficulty=rating)
                self.assertEqual(self.active()['cursor'],0);self.today=plus(self.today,7)
    def test_two_very_hard_runs_step_back_one_session(self):
        self.start();self.record();self.review(completion='completed');self.assertEqual(self.active()['cursor'],1)
        for _ in range(2):
            self.today=self.active()['schedule'][0]['date'];self.record();self.review(completion='completed',difficulty=1)
        self.assertEqual(self.active()['cursor'],0)
        self.assertIn('Step back',[r['reason'] for r in self.active()['adjustments']][-1])
    def test_hard_workout_can_be_kinda_hard(self):
        self.start(kind='custom',workouts=[{'name':'Intervals','intensity':'hard','steps':[{'kind':'run','seconds':60}]}],goals=[{'title':'One minute','metric':'continuous_seconds','target':60}])
        self.record();self.review(completion='completed',difficulty=2);self.assertTrue(self.active()['complete'])
    def test_pain_pauses_and_resume_is_explicit(self):
        self.start();self.record();self.review(completion='completed',pain=True)
        self.assertTrue(self.active()['paused']);self.assertEqual(self.active()['schedule'],[])
        self.adjust('resume');self.assertEqual(self.active()['cursor'],0)
    def test_reschedule_cascades_without_changing_baseline(self):
        self.start();original=copy.deepcopy(self.active()['original_schedule'])
        self.adjust('move',workout_index=0,date='2026-11-03')
        self.assertEqual(self.active()['schedule'][0]['date'],'2026-11-03')
        self.assertEqual(self.active()['schedule'][1]['date'],'2026-11-06')
        self.assertEqual(self.active()['original_schedule'],original)
        with self.assertRaises(Invalid):self.adjust('move',workout_index=1,date='2026-11-04')
    def test_skip_moves_dates_not_ability(self):
        self.start();self.adjust('skip');self.assertEqual(self.active()['cursor'],0)
        self.assertEqual(self.active()['schedule'][0]['date'],'2026-11-04')
    def test_retries_and_stale_saves(self):
        args={'request_id':'repeat','expected_revision':0,'name':'Foundation'}
        a=self.s.dispatch('endurance_plan_save',args);b=self.s.dispatch('endurance_plan_save',args)
        self.assertEqual(a,b);self.assertEqual(len(self.view()['plans']),1)
        with self.assertRaises(Invalid):self.call('endurance_plan_save',id=a['id'],expected_revision=0,name='No')
        self.start();old=self.active();self.start()
        with self.assertRaises(Invalid):self.call('endurance_adjust',enrollment_id=old['id'],expected_revision=old['revision'],mode='pause')
    def test_unlink_then_link_again_handles_empty_history(self):
        self.start();run=self.record();attempt=self.active()['attempts'][0]
        self.adjust('unlink',attempt_id=attempt['id']);self.adjust('match',activity_id=run['id'])
        self.assertEqual(len(self.active()['attempts']),1)
    def test_review_backlog_matches_one_at_a_time(self):
        self.start();self.record();self.today='2026-11-04';self.record()
        self.assertEqual(len(self.active()['attempts']),1)
        self.review(completion='completed');self.assertEqual(len(self.active()['attempts']),2)
        self.assertEqual(self.active()['attempts'][1]['workout_index'],1)
    def test_same_day_ambiguous_import_requires_selection(self):
        self.start()
        with self.s.connection() as db:
            for i in range(2):
                row={'id':f'manual:{i}','date':self.today,'source':'manual','distance_m':2000,'moving_seconds':1200}
                self.s.put(db,'endurance_activity',row['id'],row)
            reconcile(self.s,db);db.commit()
        self.assertEqual(self.active()['attempts'],[])
        self.adjust('match',activity_id='manual:1');self.assertEqual(len(self.active()['attempts']),1)
    def test_delete_keeps_runs_and_enrollment_history(self):
        p=self.start();self.record();self.review(completion='completed');eid=self.active()['id']
        self.call('endurance_plan_delete',id=p['id'],expected_revision=p['revision'],expected_state_revision=self.view()['state']['revision'])
        self.assertIsNone(self.active());self.assertEqual(len(self.view()['activities']),1)
        with self.s.connection() as db:self.assertIsNotNone(self.s.get(db,'endurance_enrollment',eid))
    def test_active_plan_edit_keeps_original_schedule(self):
        p=self.start();before=self.active()['original_schedule']
        self.call('endurance_plan_save',id=p['id'],expected_revision=p['revision'],name='Changed',weekdays=[1,3,5])
        self.assertEqual(before,self.active()['original_schedule']);self.assertEqual(self.active()['plan']['name'],'Changed')
    def test_invalid_inputs_are_rejected_atomically(self):
        for args in ({'weekdays':[0,1,4]},{'weekdays':[0]},{'kind':'custom'},{'kind':'5k','baseline_m':0},{'goals':[None]},{'weekdays':[0,2,True]}):
            with self.subTest(args=args),self.assertRaises(Invalid):self.start(**args)
        self.assertEqual(self.view()['plans'],[])
    def test_distance_plans_require_baseline_and_keep_goal_units(self):
        for kind in ('5k','10k'):
            p=self.start(kind=kind,baseline_m=3000);self.assertEqual(p['workouts'][0]['steps'][1]['distance_m'],1950)
            self.assertEqual(prescription(p['workouts'][-1])['continuous_distance_m'],5000 if kind=='5k' else 10000)
    def test_short_activity_cannot_confirm_a_distance_goal(self):
        self.start(kind='5k',baseline_m=5000);self.record()
        with self.assertRaises(Invalid):self.review(completion='completed')
        self.assertEqual(self.active()['cursor'],0)
    def test_account_isolation(self):
        p=self.start();other=Store(Path(self.tmp.name)/'other.sqlite')
        self.assertEqual(other.dispatch('endurance')['plans'],[])
        with self.assertRaises(Invalid):other.dispatch('endurance_activate',{'request_id':'x','plan_id':p['id'],'plan_revision':1,'expected_revision':0})
    def test_future_actuals_and_nonfinite_values_rejected(self):
        for args in ({'date':plus(self.today,1),'distance_m':2000,'moving_seconds':1200},{'distance_m':float('nan'),'moving_seconds':1200}):
            with self.assertRaises((Invalid,ValueError)):self.call('endurance_run_save',**args)
    def test_lifting_does_not_change_running_schedule(self):
        self.call('workout_save',session_id='legs',expected_revision=0,date=self.today,activity='Legs',sets=[{'exercise':'Squat (Barbell)','weight':100,'weight_unit':'lb','reps':8}])
        self.start()
        self.assertEqual(self.active()['schedule'][0]['date'],self.today)
        with patch.object(self.s,'do_training',side_effect=AssertionError('No lifting dependency')),patch.object(self.s,'do_workouts',side_effect=AssertionError('No lifting dependency')):
            self.assertEqual(self.active()['schedule'][0]['date'],self.today)
    def test_no_nutrition_or_dxa_side_effects(self):
        self.call('health_log',date=self.today,weight_lb=150)
        before=self.s.dispatch('daily');settings=self.s.dispatch('status')['settings']
        self.start();self.record();self.review(completion='completed',difficulty=4)
        self.assertEqual(self.s.dispatch('daily'),before);self.assertEqual(self.s.dispatch('status')['settings'],settings)

if __name__=='__main__':unittest.main()
