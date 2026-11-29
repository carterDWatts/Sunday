import tempfile,unittest,uuid
from pathlib import Path
from grocery import Store

class TrainingMemoryTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'a.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def call(self,action,**args):return self.s.dispatch(action,dict(args,request_id=str(uuid.uuid4())))
 def routine(self,name):return self.call('routine_save',name=name,sets=[dict(exercise='Bench',exercise_group=name,weight=100,reps=8,weight_unit='lb',rest_seconds=120) for _ in range(3)])
 def finish(self,routine,values,day):
  w=self.call('training_session',mode='start',routine_id=routine['id'])
  for row,(weight,reps,complete) in zip(w['sets'],values):row.update(weight=weight,reps=reps,completed=complete)
  return self.call('training_session',**dict(w,mode='finish',date=day,expected_revision=w['revision']))
 def test_last_run_per_template_and_set_position(self):
  a=self.routine('Push A');b=self.routine('Push B')
  self.finish(a,[(150,8,True),(145,7,False),(140,6,True)],'2026-11-01')
  self.finish(b,[(200,5,True),(195,4,True),(190,3,True)],'2026-11-02')
  byid={r['id']:r for r in self.s.dispatch('training')['routines']}
  self.assertEqual([150,100,140],[r['weight'] for r in byid[a['id']]['sets']])
  self.assertEqual([200,195,190],[r['weight'] for r in byid[b['id']]['sets']])
  # A later, lighter session replaces earlier results, not with a PR from B.
  self.finish(a,[(120,10,True),(115,9,True),(110,8,True)],'2026-11-03')
  history=self.s.dispatch('workouts')
  w=self.call('training_session',mode='start',routine_id=a['id'])
  self.assertEqual([120,115,110],[r['weight'] for r in w['sets']])
  self.assertEqual([10,9,8],[r['reps'] for r in w['sets']])
  self.assertTrue(all(not r['completed'] for r in w['sets']))
  w['sets'][0].update(weight=999,completed=True)
  self.call('training_session',**dict(w,mode='discard',expected_revision=w['revision']))
  self.assertEqual(history,self.s.dispatch('workouts'))
  w=self.call('training_session',mode='start',routine_id=a['id'])
  self.assertEqual(120,w['sets'][0]['weight'])
  self.assertEqual([],Store(Path(self.tmp.name)/'b.sqlite').dispatch('training')['routines'])
 def test_no_inferred_link_to_imported_history(self):
  self.call('workout_save',session_id='old',expected_revision=0,date='2026-11-01',activity='Push A',sets=[dict(exercise='Bench',weight=999,weight_unit='lb',reps=8)])
  old=self.s.dispatch('workouts');r=self.routine('Push A')
  w=self.call('training_session',mode='start',routine_id=r['id'])
  self.assertEqual(100,w['sets'][0]['weight']);self.assertEqual(old,self.s.dispatch('workouts'))
 def test_finished_sets_keep_original_slots_and_last_values(self):
  r=self.routine('Push');saved=self.finish(r,[(150,8,True),(140,7,False),(130,6,True)],'2026-11-01')
  self.assertEqual([1,3],[row['set_number'] for row in saved['sets']])
  for history in [self.s.dispatch('workouts'),[self.s.dispatch('workouts',{'session_id':saved['id']})]]:
   self.assertEqual([0,2],[row.get('exercise_set_index',row['set_number']-1) for row in history[0]['sets']])
  w=self.call('training_session',mode='start',routine_id=r['id'])
  self.assertEqual([(150,8),(100,8),(130,6)],[(row['weight'],row['reps']) for row in w['sets']])
 def test_older_compacted_history_recovers_slots_without_rewriting_data(self):
  r=self.routine('Push');saved=self.finish(r,[(150,8,False),(140,7,False),(130,6,True)],'2026-11-01')
  # Reproduce old releases: only the third set was done, but was logged as #1.
  with self.s.connection() as db:db.execute('UPDATE training_sets SET set_number=1 WHERE session_id=?',(saved['id'],));db.commit()
  for history in [self.s.dispatch('workouts'),[self.s.dispatch('workouts',{'session_id':saved['id']})]]:
   row=history[0]['sets'][0];self.assertEqual(1,row['set_number']);self.assertEqual(2,row['exercise_set_index'])
  with self.s.connection() as db:self.assertEqual(1,db.execute('SELECT set_number FROM training_sets WHERE session_id=?',(saved['id'],)).fetchone()[0])
  # A later correction is authoritative over the old run snapshot.
  corrected=self.call('workout_save',session_id=saved['id'],expected_revision=1,date='2026-11-01',activity='Push',sets=[{**saved['sets'][0],'set_number':2}])
  self.assertEqual(2,corrected['sets'][0]['set_number']);self.assertNotIn('exercise_set_index',corrected['sets'][0])
  self.assertNotIn('exercise_set_index',self.s.dispatch('workouts')[0]['sets'][0])
 def test_slots_restart_for_each_exercise_group(self):
  r=self.call('routine_save',name='Pairs',sets=[dict(exercise='Bench',exercise_group=group,weight=100,reps=8,weight_unit='lb') for group in ['a','b','a','b','a','b']])
  saved=self.finish(r,[(110,8,True),(60,8,True),(100,7,False),(55,7,True),(90,6,True),(50,6,False)],'2026-11-01')
  self.assertEqual([1,1,2,3],[row['set_number'] for row in saved['sets']])
if __name__=='__main__':unittest.main()
