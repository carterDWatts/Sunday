import copy,tempfile,unittest,uuid
from pathlib import Path
from datetime import datetime,timezone
from grocery import Store,Invalid

class TemplateAfterWorkout(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.s=Store(Path(self.tmp.name)/'test.sqlite')
  self.r=self.call('routine_save',name='Push',sets=[{'exercise':'Bench','exercise_group':'bench','weight':100,'reps':8,'weight_unit':'lb','rest_seconds':120}])
 def call(self,action,**args):return self.s.dispatch(action,{'request_id':str(uuid.uuid4()),**args})
 def finish(self,offline=False):
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  w['sets'][0].update(completed=True,weight=110,reps=9,rpe=8,set_type='warmup',superset_id='pair',rest_seconds=60)
  w['sets'].append({'exercise':'Row','exercise_group':'row','weight':999,'reps':99,'completed':False,'set_type':'drop','superset_id':'pair','rest_seconds':90})
  if offline:
   self.call('training_session',mode='discard',id=w['id'],expected_revision=w['revision'])
   w.update(id=str(uuid.uuid4()),revision=0,_offlineNew=True)
   saved=self.call('training_session',mode='offline_commit',intent='finish',workout=w,finished_at=datetime.now(timezone.utc).isoformat())
  else:saved=self.call('training_session',**w,mode='finish',expected_revision=w['revision'])
  return saved
 def update(self,saved,**args):return self.call('routine_save',id=self.r['id'],source_workout_id=saved['id'],expected_revision=self.r['revision'],**args)
 def test_finish_does_not_change_template(self):
  self.finish()
  with self.s.connection() as db:self.assertEqual(self.s.get(db,'routine',self.r['id']),self.r)
 def test_accept_carries_structure_and_never_effort_or_unperformed_values(self):
  saved=self.finish();updated=self.update(saved)
  self.assertEqual(updated['name'],'Push');self.assertEqual(len(updated['sets']),2)
  self.assertEqual(updated['sets'][0]['set_type'],'warmup');self.assertEqual(updated['sets'][1]['set_type'],'drop')
  self.assertEqual(updated['sets'][0]['rest_seconds'],60);self.assertEqual(updated['sets'][1]['superset_id'],'pair')
  self.assertEqual(updated['sets'][0]['weight'],100);self.assertIsNone(updated['sets'][1]['weight'])
  self.assertTrue(all(not r['completed'] and 'rpe' not in r for r in updated['sets']))
  self.assertEqual(self.call('workouts',session_id=saved['id']),saved)
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  self.assertEqual((w['sets'][0]['weight'],w['sets'][0]['reps']),(110,9))
  self.assertNotIn('rpe',w['sets'][0]);self.assertIsNone(w['sets'][1]['reps'])
 def test_offline_finish_can_update(self):
  saved=self.finish(True);self.assertEqual(len(self.update(saved)['sets']),2)
 def test_replay_is_idempotent(self):
  saved=self.finish();args=dict(id=self.r['id'],source_workout_id=saved['id'],expected_revision=1,request_id='stable')
  a=self.s.dispatch('routine_save',args);self.assertEqual(a,self.s.dispatch('routine_save',args));self.assertEqual(a['revision'],2)
 def test_concurrent_template_change_is_preserved(self):
  saved=self.finish();new=self.call('routine_save',**self.r,expected_revision=1)
  with self.assertRaises(Invalid):self.update(saved)
  # A caller cannot bypass the start revision by fetching the new one.
  with self.assertRaises(Invalid):self.call('routine_save',id=self.r['id'],source_workout_id=saved['id'],expected_revision=new['revision'])
 def test_wrong_template_rejected(self):
  saved=self.finish();other=self.call('routine_save',name='Other',sets=self.r['sets'])
  with self.assertRaises(Invalid):self.call('routine_save',id=other['id'],source_workout_id=saved['id'],expected_revision=1)
 def test_missing_or_deleted_template_does_not_recreate(self):
  saved=self.finish();self.call('routine_delete',id=self.r['id'],expected_revision=1)
  with self.assertRaises(Invalid):self.call('routine_save',id=self.r['id'],source_workout_id=saved['id'],expected_revision=0)
 def test_not_finished_rejected(self):
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  with self.assertRaises(Invalid):self.update({'id':'live:'+w['id']})
