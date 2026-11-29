import tempfile, unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from grocery import Store

class VolumeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'db.sqlite');self.day='2026-11-19'
  self.clock=patch.object(self.s,'current_day',side_effect=lambda db:self.day);self.clock.start()
  self.rows=[dict(exercise='Bench Press (Barbell)',weight=100,reps=8,set_type=k,rpe=8,superset_id='pair') for k in ['warmup','normal','drop']]+[dict(exercise='Lat Pulldown (Cable)',weight=80,reps=10,superset_id='pair')]
  self.rows=[{**row,'weight_unit':'lb'} for row in self.rows]
  self.r=self.call('routine_save',name='Upper',sets=self.rows)
 def tearDown(self):self.clock.stop();self.tmp.cleanup()
 def call(self,action,**args):return self.s.dispatch(action,{'request_id':str(uuid4()),**args})
 def setup_program(self,mode='flexible',**kw):
  self.p=self.call('program_save',name='Test',mode=mode,steps=[{'routine_id':self.r['id']}],**kw)
  self.call('program_activate',program_id=self.p['id'],program_revision=1,expected_revision=0)
 def volume(self):return self.call('training')['program_volume'][self.p['id']]
 def finish(self):
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  for row in w['sets']:row['completed']=True;row['rpe']=8
  return self.call('training_session',**w,mode='finish',expected_revision=w['revision'])
 def test_primary_only_no_secondary_double_count_warmup_excluded(self):
  self.setup_program(reset_days=10);v=self.volume()
  self.assertEqual(v['rows'],[dict(name='Chest',planned=2,completed=0),dict(name='Back',planned=1,completed=0)])
  self.assertEqual(v['until'],'2026-11-29')
  saved=self.finish();v=self.volume();self.assertEqual([r['completed'] for r in v['rows']],[2,1])
  self.assertEqual(saved['sets'][0]['set_type'],'warmup');self.assertEqual(saved['sets'][0]['rpe'],8)
  with self.s.connection() as db:run=self.s.get(db,'training_run',saved['id'])
  self.assertEqual(run['sets'][0]['superset_id'],'pair')
  self.day='2026-11-29';self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
 def test_manual_midcycle_completion_does_not_invent_volume(self):
  self.setup_program(reset_days=7)
  state=self.call('training')['program_state']
  self.call('program_activate',program_id=self.p['id'],program_revision=1,expected_revision=state['revision'],completed_indices=[0])
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
  self.assertEqual(self.volume()['unlogged_completed_workouts'],1)
 def join_midcycle(self,completed=[0]):
  state=self.call('training')['program_state']
  self.call('program_activate',program_id=self.p['id'],program_revision=self.p['revision'],expected_revision=state['revision'],reset_anchor_date='2026-11-15',completed_indices=completed)
 def log(self,day='2026-11-17',name='Upper',rows=None):
  return self.call('workout_save',session_id=str(uuid4()),expected_revision=0,date=day,activity=name,sets=self.rows if rows is None else rows)
 def test_imported_before_activation_uses_actual_sets_and_corrections(self):
  self.setup_program(reset_days=7)
  saved=self.log(rows=self.rows[:2]);self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[1,0])
  self.assertEqual(self.volume()['unlogged_completed_workouts'],0)
  self.call('workout_save',session_id=saved['id'],expected_revision=saved['revision'],date=saved['day'],activity=saved['activity'],sets=self.rows)
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[2,1])
 def test_renamed_template_matches_exercises_not_set_counts(self):
  self.setup_program(reset_days=7)
  self.log(name='Old splitter',rows=self.rows+[self.rows[1]])
  self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[3,1])
 def test_history_outside_window_or_unmarked_is_not_counted(self):
  self.setup_program(reset_days=7)
  self.log(day='2026-11-14');self.log(day='2026-11-20');self.log(name='Unrelated',rows=[self.rows[1]])
  self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
  self.log();self.join_midcycle(completed=[])
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
 def test_latest_matching_session_only_and_next_period_clears(self):
  self.setup_program(reset_days=7)
  self.log(day='2026-11-16');self.log(day='2026-11-17',rows=self.rows[:2]);self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[1,0])
  self.day='2026-11-22'
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
  self.assertEqual(self.volume()['unlogged_completed_workouts'],0)
 def test_ambiguous_renamed_templates_not_guessed(self):
  self.setup_program(reset_days=7)
  other=self.call('routine_save',name='Another upper',sets=self.rows)
  self.p=self.call('program_save',id=self.p['id'],expected_revision=1,name='Test',mode='flexible',reset_days=7,steps=[{'routine_id':self.r['id']},{'routine_id':other['id']}])
  self.log(name='Unknown old name');self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
  self.assertEqual(self.volume()['unlogged_completed_workouts'],1)
 def test_repeated_template_requires_distinct_sessions(self):
  self.setup_program(reset_days=7)
  self.p=self.call('program_save',id=self.p['id'],expected_revision=1,name='Test',mode='flexible',reset_days=7,steps=[{'routine_id':self.r['id']}]*2)
  self.log();self.join_midcycle(completed=[0,1])
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[2,1])
  self.assertEqual(self.volume()['unlogged_completed_workouts'],1)
 def test_native_run_not_counted_twice_and_name_edit_keeps_volume(self):
  self.setup_program(reset_days=7);self.finish()
  self.p=self.call('program_save',id=self.p['id'],expected_revision=1,name='Renamed',mode='flexible',reset_days=7,steps=self.p['steps'])
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[2,1])
  self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[2,1])
 def test_correction_to_native_log_updates_volume(self):
  self.setup_program(reset_days=7);saved=self.finish()
  self.call('workout_save',session_id=saved['id'],expected_revision=saved['revision'],date=saved['day'],activity=saved['activity'],sets=self.rows[:2])
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[1,0])
 def test_other_program_session_not_reused_for_initial_progress(self):
  self.setup_program(reset_days=7);self.finish()
  self.p=self.call('program_save',name='Different program',mode='flexible',reset_days=7,steps=[{'routine_id':self.r['id']}])
  self.join_midcycle()
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
 def test_unrelated_workout_not_counted(self):
  self.setup_program(reset_days=7)
  w=self.call('training_session',mode='start')
  self.call('training_session',**{**w,'sets':[{**self.rows[1],'completed':True}]},mode='finish',expected_revision=w['revision'])
  self.assertEqual([r['completed'] for r in self.volume()['rows']],[0,0])
 def test_cycle_resets_and_inactive_has_planned_only(self):
  self.setup_program(mode='cycle');self.finish();self.assertEqual(self.volume()['rows'][0]['completed'],2)
  self.day='2026-11-20';self.assertEqual(self.volume()['rows'][0]['completed'],0)
  current=self.call('training')['program_state'];self.call('program_activate',program_id=None,expected_revision=current['revision'])
  self.assertFalse(self.volume()['active']);self.assertEqual(self.volume()['rows'][0]['planned'],2)
if __name__=='__main__':unittest.main()
