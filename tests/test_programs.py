import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from grocery import Store, Invalid


class ProgramTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite')
  self.day='2026-11-18'
  self.clock=patch.object(self.s,'current_day',side_effect=lambda db:self.day);self.clock.start()
  self.routines=[self.call('routine_save',name=name,sets=[{'exercise':'Bench','weight':100,'weight_unit':'lb','reps':8}]) for name in ['Push','Pull','Legs']]
 def tearDown(self):self.clock.stop();self.tmp.cleanup()
 def call(self,action,**args):return self.s.dispatch(action,{'request_id':str(uuid4()),**args})
 def overview(self):return self.s.dispatch('training')
 def save(self,mode='cycle',steps=None,**args):
  return self.call('program_save',name='PPL',mode=mode,steps=steps if steps is not None else [{'routine_id':r['id']} for r in self.routines]+([{'routine_id':None}] if mode=='cycle' else []),**args)
 def activate(self,p,**args):return self.call('program_activate',program_id=p['id'],program_revision=p['revision'],expected_revision=self.overview()['program_state']['revision'],**args)
 def today(self):return self.overview()['scheduled_workout']
 def finish(self,rid,**args):
  w=self.call('training_session',mode='start',routine_id=rid)
  w['sets'][0]['completed']=True
  return self.call('training_session',mode='finish',id=w['id'],expected_revision=w['revision'],sets=w['sets'],**args)
 def test_swapped_workout_completes_original_slot_and_expires(self):
  planned,alternative=(self.routines[i]['id'] for i in (0,2))
  for mode in ('cycle','flexible'):
   with self.subTest(mode=mode):
    self.day='2026-11-18'
    program=self.save(mode);self.activate(program)
    live=self.call('training_session',mode='start',routine_id=alternative,scheduled_routine_id=planned)
    self.assertEqual(live['program_context']['scheduled_routine_id'],planned)
    self.call('training_session',mode='discard',id=live['id'],expected_revision=1)
    self.assertEqual(self.today()['routine_id'],planned)
    self.finish_swap(alternative,planned)
    self.assertEqual((self.today()['status'],self.today()['name']),('completed','Legs'))
    self.day='2026-11-19'
    self.assertEqual(self.today()['name'],'Pull')
    with self.s.connection() as db:
     self.assertEqual(self.s.get(db,'training_program',program['id']),program)
     for routine in self.routines:self.assertEqual(self.s.get(db,'routine',routine['id']),routine)
 def finish_swap(self,alternative,planned):
  w=self.call('training_session',mode='start',routine_id=alternative,scheduled_routine_id=planned)
  w['sets'][0]['completed']=True
  self.call('training_session',mode='finish',id=w['id'],expected_revision=1,sets=w['sets'])

 def test_cycle_offset_rest_wrap_and_missed_days(self):
  p=self.save();self.activate(p,start_index=1)
  for day,name,status in [('2026-11-18','Pull','workout'),('2026-11-19','Legs','workout'),('2026-11-20','Rest day','rest'),('2026-11-21','Push','workout'),('2026-12-01','Legs','workout')]:
   self.day=day;self.assertEqual((self.today()['name'],self.today()['status']),(name,status))
 def test_future_start_is_not_due(self):
  p=self.save();self.activate(p,start_date='2026-12-01',start_index=2)
  self.assertEqual(self.today()['status'],'upcoming');self.day='2026-12-01';self.assertEqual(self.today()['name'],'Legs')
 def test_weekdays_are_calendar_days(self):
  p=self.save('weekly',[{'routine_id':self.routines[0]['id']}, {'routine_id':None}, {'routine_id':self.routines[1]['id']}, {'routine_id':None}, {'routine_id':self.routines[2]['id']}, {'routine_id':None}, {'routine_id':None}]);self.activate(p)
  self.assertEqual(self.today()['name'],'Pull');self.day='2026-11-19';self.assertEqual(self.today()['status'],'rest')
  self.day='2026-11-23';self.assertEqual(self.today()['name'],'Push')
 def test_flexible_ignores_missed_days_and_rest_does_not_advance(self):
  p=self.save('flexible',weekly_target=4);self.activate(p,start_index=1)
  self.day='2026-11-23';self.assertEqual(self.today()['name'],'Pull')
  self.call('program_rest',rest=True,expected_revision=self.overview()['program_state']['revision'])
  self.assertEqual(self.today()['status'],'rest');self.assertEqual(self.today()['next_name'],'Pull')
  self.call('program_rest',rest=False,expected_revision=self.overview()['program_state']['revision']);self.assertEqual(self.today()['name'],'Pull')
  self.call('program_rest',rest=True,expected_revision=self.overview()['program_state']['revision']);self.day='2026-11-24';self.assertEqual(self.today()['name'],'Pull')
 def test_flexible_finish_advances_once_and_repeats(self):
  p=self.save('flexible',weekly_target=4);self.activate(p,start_index=2)
  w=self.call('training_session',mode='start',routine_id=self.routines[2]['id']);w['sets'][0]['completed']=True
  args={'request_id':'finish-once','mode':'finish','id':w['id'],'expected_revision':w['revision'],'sets':w['sets']}
  self.s.dispatch('training_session',args);self.s.dispatch('training_session',args)
  self.assertEqual(self.today()['status'],'completed');self.assertEqual(self.today()['name'],'Legs');self.assertEqual(self.today()['next_name'],'Push');self.assertEqual(self.today()['weekly_completed'],1)
  self.day='2026-11-19';self.assertEqual(self.today()['name'],'Push')
 def test_discard_and_other_workouts_do_not_advance(self):
  p=self.save('flexible');self.activate(p)
  w=self.call('training_session',mode='start',routine_id=self.routines[0]['id']);self.call('training_session',mode='discard',id=w['id'],expected_revision=w['revision'])
  self.finish(self.routines[1]['id']);self.assertEqual(self.today()['name'],'Push');self.assertEqual(self.today()['status'],'workout')
 def test_switching_active_program_during_workout_does_not_advance_new_program(self):
  p=self.save('flexible');self.activate(p);w=self.call('training_session',mode='start',routine_id=self.routines[0]['id'])
  other=self.save('flexible');self.activate(other);w['sets'][0]['completed']=True
  self.call('training_session',mode='finish',id=w['id'],expected_revision=w['revision'],sets=w['sets'])
  self.assertEqual(self.today()['status'],'workout');self.assertEqual(self.today()['name'],'Push')
 def test_cycle_completion_does_not_move_calendar(self):
  p=self.save();self.activate(p);self.finish(self.routines[0]['id']);self.assertEqual(self.today()['status'],'completed')
  self.day='2026-11-19';self.assertEqual(self.today()['name'],'Pull')
 def test_edit_resizes_without_out_of_bounds_and_stale_save_fails(self):
  p=self.save('flexible');self.activate(p,start_index=2)
  args={**p,'expected_revision':p['revision'],'steps':[p['steps'][0]]}
  self.call('program_save',**args);self.assertEqual(self.today()['name'],'Push')
  with self.assertRaises(Invalid):self.call('program_save',**args)
 def test_account_isolation_invalid_references_and_stale_activation(self):
  p=self.save();self.activate(p)
  other=Store(Path(self.tmp.name)/'other.sqlite');self.assertEqual(other.dispatch('training')['programs'],[])
  with self.assertRaises(Invalid):other.dispatch('program_activate',{'request_id':'x','program_id':p['id'],'program_revision':1,'expected_revision':0})
  with self.assertRaises(Invalid):self.call('program_activate',program_id=p['id'],program_revision=1,expected_revision=0)
 def test_validation(self):
  for mode,steps in [('weekly',[{'routine_id':self.routines[0]['id']}]),('flexible',[{'routine_id':None}]),('cycle',[{'routine_id':'missing'}]),('cycle',[{'routine_id':None}])]:
   with self.assertRaises(Invalid):self.save(mode,steps)
  p=self.save()
  for index in [-1,4,True,1.5]:
   with self.assertRaises(Invalid):self.activate(p,start_index=index)
  with self.assertRaises(Invalid):self.save('flexible',weekly_target=0)
 def test_week_boundary_resets_count_but_keeps_flexible_position(self):
  self.day='2026-11-21';p=self.save('flexible',weekly_target=4);self.activate(p)
  self.finish(self.routines[0]['id']);self.assertEqual(self.today()['weekly_completed'],1)
  self.day='2026-11-22';self.assertEqual(self.today()['weekly_completed'],0);self.assertEqual(self.today()['name'],'Pull')
 def test_editing_program_during_workout_does_not_advance_revised_sequence(self):
  p=self.save('flexible');self.activate(p);w=self.call('training_session',mode='start',routine_id=self.routines[0]['id'])
  self.call('program_save',**{**p,'expected_revision':p['revision'],'steps':list(reversed(p['steps']))})
  w['sets'][0]['completed']=True
  self.call('training_session',mode='finish',id=w['id'],expected_revision=w['revision'],sets=w['sets'])
  self.assertEqual(self.today()['name'],'Legs');self.assertEqual(self.today()['status'],'workout')
 def test_delete_program_preserves_templates_and_history(self):
  p=self.save();self.activate(p);history=self.s.dispatch('workouts')
  with self.assertRaises(Invalid):self.call('routine_delete',id=self.routines[0]['id'],expected_revision=1)
  self.call('program_delete',id=p['id'],expected_revision=1)
  self.assertIsNone(self.today());self.assertEqual(len(self.overview()['routines']),3);self.assertEqual(self.s.dispatch('workouts'),history)
 def test_deactivation_and_reactivation_offset(self):
  p=self.save('flexible');self.activate(p)
  self.call('program_activate',program_id=None,expected_revision=self.overview()['program_state']['revision']);self.assertIsNone(self.today())
  self.activate(p,start_index=2);self.assertEqual(self.today()['name'],'Legs')

 def test_timed_flexible_resets_to_first_even_when_unfinished(self):
  p=self.save('flexible',reset_days=7);self.activate(p,start_index=1)
  self.finish(self.routines[1]['id']);self.day='2026-11-24'
  self.assertEqual((self.today()['name'],self.today()['days_remaining'],self.today()['period_completed']),('Legs',1,1))
  self.day='2026-11-25'
  self.assertEqual((self.today()['name'],self.today()['period_completed'],self.today()['days_remaining']),('Push',0,7))
  self.assertEqual(self.today()['reset_date'],'2026-12-02')
  self.finish(self.routines[0]['id']);self.day='2026-11-26';self.assertEqual(self.today()['name'],'Pull')

 def test_multiple_periods_pass_without_opening_app(self):
  p=self.save('flexible',reset_days=3);self.activate(p,start_index=2)
  self.day='2026-12-19';self.assertEqual(self.today()['name'],'Push')
  self.assertEqual(self.today()['period'],10);self.assertEqual(self.today()['days_remaining'],2)

 def test_period_coverage_counts_each_slot_once_not_extra_sessions(self):
  p=self.save('flexible',reset_days=7);self.activate(p)
  for r in self.routines:self.finish(r['id'])
  self.assertEqual(self.today()['period_completed'],3);self.assertEqual(self.today()['completed_indices'],[0,1,2])
  self.day='2026-11-19';self.finish(self.routines[0]['id']);self.assertEqual(self.today()['period_completed'],3)
  self.day='2026-11-25';self.assertEqual(self.today()['completed_indices'],[])

 def test_rest_and_unrelated_workout_do_not_cover_sequence(self):
  p=self.save('flexible',reset_days=7);self.activate(p)
  self.call('program_rest',rest=True,expected_revision=self.overview()['program_state']['revision'])
  self.finish(self.routines[2]['id']);self.assertEqual(self.today()['period_completed'],0)
  self.day='2026-11-25';self.assertEqual(self.today()['name'],'Push');self.assertEqual(self.today()['period_completed'],0)

 def test_workout_open_across_reset_does_not_advance_new_period(self):
  p=self.save('flexible',reset_days=1);self.activate(p)
  w=self.call('training_session',mode='start',routine_id=self.routines[0]['id']);w['sets'][0]['completed']=True
  self.day='2026-11-19';self.call('training_session',mode='finish',id=w['id'],expected_revision=1,sets=w['sets'])
  self.assertEqual(self.today()['name'],'Push');self.assertEqual(self.today()['period_completed'],0)
  self.assertEqual(len(self.s.dispatch('workouts')),1)

 def test_backdated_completion_does_not_advance_current_period(self):
  p=self.save('flexible',reset_days=7);self.activate(p)
  self.day='2026-11-25';self.finish(self.routines[0]['id'],date='2026-11-24')
  self.assertEqual(self.today()['name'],'Push');self.assertEqual(self.today()['period_completed'],0)

 def test_period_anchor_validation_future_date_and_leap_year(self):
  for value in (0,-1,366,True,2.5,'7'):
   with self.subTest(value=value),self.assertRaises(Invalid):self.save('flexible',reset_days=value)
  p=self.save('flexible',reset_days=7);self.activate(p,start_date='2027-01-01',start_index=2)
  self.assertEqual(self.today()['status'],'upcoming');self.assertEqual(self.overview()['program_calendar'],[])
  self.day='2027-01-01';self.assertEqual(self.today()['name'],'Legs')
  self.day='2027-01-08';self.assertEqual(self.today()['name'],'Push')
  self.day='2028-02-28';self.activate(p)
  self.day='2028-03-05';self.assertEqual(self.today()['days_remaining'],1)
  self.day='2028-03-06';self.assertEqual(self.today()['period'],1)

 def test_change_or_remove_reset_keeps_current_place(self):
  p=self.save('flexible',reset_days=7);self.activate(p);self.finish(self.routines[0]['id'])
  self.day='2026-11-19';p=self.call('program_save',**{**p,'expected_revision':1,'reset_days':10})
  self.assertEqual(self.today()['name'],'Pull');self.assertEqual(self.today()['reset_date'],'2026-11-28')
  p=self.call('program_save',**{**p,'expected_revision':2,'reset_days':None})
  self.day='2027-02-01';self.assertEqual(self.today()['name'],'Pull');self.assertIsNone(self.today()['reset_days'])

 def test_notes_edit_keeps_period_coverage_and_calendar_history(self):
  p=self.save('flexible',reset_days=7);self.activate(p);self.finish(self.routines[0]['id'])
  self.day='2026-11-20';self.call('program_save',**{**p,'expected_revision':1,'coaching_notes':'Keep good form.'})
  self.assertEqual(self.today()['period_completed'],1);self.assertEqual(self.today()['days_remaining'],5)
  windows=self.overview()['program_calendar'];self.assertEqual(len(windows),2)
  self.assertEqual(windows[0]['until'],'2026-11-20');self.assertEqual(windows[1]['from'],'2026-11-20')

 def test_calendar_starts_when_enabled_not_backdated_start(self):
  p=self.save('flexible',reset_days=7);self.activate(p,start_date='2026-11-01')
  w=self.overview()['program_calendar'][0]
  self.assertEqual(w['from'],'2026-11-18');self.assertEqual(w['anchor_date'],'2026-11-01')
  self.day='2026-11-21';self.call('program_activate',program_id=None,expected_revision=self.overview()['program_state']['revision'])
  self.assertEqual(self.overview()['program_calendar'][0]['until'],'2026-11-21')

 def test_calendar_keeps_snapshot_after_switch_delete_and_rename(self):
  p=self.save('flexible',reset_days=7);self.activate(p)
  self.day='2026-11-20';q=self.save('cycle');self.activate(q)
  self.day='2026-11-21';self.call('program_delete',id=p['id'],expected_revision=1)
  r=self.routines[0];self.call('routine_save',**{**r,'expected_revision':1,'name':'Renamed'})
  windows=self.overview()['program_calendar'];self.assertEqual(windows[0]['steps'][0],'Push')
  self.assertEqual((windows[0]['from'],windows[0]['until']),('2026-11-18','2026-11-20'))
  self.assertEqual(windows[1]['from'],'2026-11-20')

 def test_legacy_activation_does_not_invent_past_calendar(self):
  p=self.save('flexible');self.activate(p)
  with self.s.connection() as db:db.execute("DELETE FROM documents WHERE kind='program_calendar'");db.commit()
  self.day='2026-11-21';self.assertEqual(self.overview()['program_calendar'][0]['from'],'2026-11-21')

 def test_join_sunday_period_midweek_without_inventing_history(self):
  p=self.save('flexible',reset_days=7)
  self.activate(p,start_date='2026-11-15',start_index=2,completed_indices=[0,1])
  self.assertEqual(self.today()['name'],'Legs');self.assertEqual(self.today()['period_completed'],2)
  self.assertEqual(self.today()['reset_date'],'2026-11-22')
  self.assertEqual(self.s.dispatch('workouts'),[])
  self.assertEqual(self.overview()['program_calendar'][0]['from'],'2026-11-18')
  self.day='2026-11-22';self.assertEqual(self.today()['name'],'Push');self.assertEqual(self.today()['period_completed'],0)
 def test_join_old_anchor_honors_current_position_and_custom_period(self):
  p=self.save('flexible',reset_days=10)
  self.activate(p,start_date='2026-10-25',start_index=1,completed_indices=[0])
  self.assertEqual(self.today()['name'],'Pull');self.assertEqual(self.today()['period'],2)
  self.assertEqual(self.today()['period_start'],'2026-11-14');self.assertEqual(self.today()['reset_date'],'2026-11-24')
  self.day='2026-11-24';self.assertEqual(self.today()['index'],0);self.assertEqual(self.today()['period_completed'],0)
 def test_initial_progress_and_new_completion_union_skip_done_gaps(self):
  p=self.save('flexible',reset_days=7)
  self.activate(p,start_date='2026-11-15',start_index=0,completed_indices=[1])
  self.finish(self.routines[0]['id']);self.assertEqual(self.today()['period_completed'],2)
  self.assertEqual(self.today()['index'],2);self.day='2026-11-19'
  self.finish(self.routines[2]['id']);self.assertEqual(self.today()['period_completed'],3)
  self.assertEqual(self.today()['name'],'All workouts complete');self.assertEqual(self.today()['status'],'rest')
  self.assertEqual(len(self.s.dispatch('workouts')),2)
 def test_initial_progress_validated(self):
  p=self.save('flexible',reset_days=7)
  for value in [[True],[3],[-1],[0,0],'0']:
   with self.subTest(value=value),self.assertRaises(Invalid):self.activate(p,completed_indices=value)
  with self.assertRaises(Invalid):self.activate(p,start_date='2026-12-01',completed_indices=[0])
  p=self.save('cycle')
  with self.assertRaises(Invalid):self.activate(p,completed_indices=[0])
 def test_initial_progress_survives_notes_but_not_reordered_steps(self):
  p=self.save('flexible',reset_days=5);self.activate(p,completed_indices=[0],start_index=1)
  p=self.call('program_save',**{**p,'expected_revision':p['revision'],'coaching_notes':'Keep going'})
  self.assertEqual(self.today()['period_completed'],1)
  self.call('program_save',**{**p,'expected_revision':p['revision'],'steps':list(reversed(p['steps']))})
  self.assertEqual(self.today()['period_completed'],0)

 def test_start_today_and_reset_sunday_are_independent(self):
  self.day='2026-11-19';p=self.save('flexible',reset_days=7)
  self.activate(p,start_date=self.day,reset_anchor_date='2026-11-15',start_index=2,completed_indices=[0,1])
  self.assertEqual(self.today()['start_date'],'2026-11-19');self.assertEqual(self.today()['period_start'],'2026-11-15')
  self.assertEqual(self.today()['reset_date'],'2026-11-22');self.assertEqual(self.today()['name'],'Legs')
  self.day='2026-11-22';self.assertEqual(self.today()['name'],'Push');self.assertEqual(self.today()['period_completed'],0)
 def test_other_weekday_and_custom_period_from_separate_anchor(self):
  self.day='2026-11-19';p=self.save('flexible',reset_days=7)
  self.activate(p,start_date=self.day,reset_anchor_date='2026-11-17',start_index=1)
  self.assertEqual(self.today()['reset_date'],'2026-11-24')
  p=self.call('program_save',**{**p,'expected_revision':p['revision'],'reset_days':10})
  self.assertEqual(self.today()['reset_date'],'2026-11-27');self.assertEqual(self.today()['name'],'Pull')
 def test_future_start_keeps_offset_with_older_reset_anchor(self):
  p=self.save('flexible',reset_days=7)
  self.activate(p,start_date='2026-12-02',reset_anchor_date='2026-11-15',start_index=2)
  self.assertEqual(self.today()['status'],'upcoming');self.day='2026-12-02'
  self.assertEqual(self.today()['name'],'Legs');self.assertEqual(self.today()['reset_date'],'2026-12-06')
  self.day='2026-12-06';self.assertEqual(self.today()['name'],'Push')
 def test_reject_anchor_after_use_from(self):
  p=self.save('flexible',reset_days=7)
  with self.assertRaises(Invalid):self.activate(p,start_date='2026-11-19',reset_anchor_date='2026-11-22')

if __name__=='__main__':unittest.main()
