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
 def test_unsaved_warmup_and_skipped_set_do_not_shift_working_slots(self):
  routine=self.routine('A')
  live=self.call('training_session',mode='start',routine_id=routine['id'])
  rows=live['sets']
  for index,row in enumerate(rows):
   row.update(client_set_id='work-'+str(index),weight=180-index*20,reps=8+index,completed=index!=1)
  rows.insert(0,{**rows[0],'client_set_id':'warm','set_type':'warmup','weight':60,'completed':False})
  old=self.call('training_session',**dict(live,mode='finish',expected_revision=live['revision']))
  self.assertEqual([0,2],[r['performance_set_index'] for r in old['sets']])
  self.assertEqual([2,4],[r['set_number'] for r in old['sets']])
  def inputs():
   effective=self.s.dispatch('training')['routines'][0]
   return [(r['weight'],r['reps']) for r in effective['sets']]
  self.assertEqual(inputs(),[(180,8),(100,8),(140,10)])
  with self.s.connection() as db:self.assertEqual(self.s.get(db,'routine',routine['id']),routine)
  old['sets'][-1].update(weight=145,reps=11)
  self.call('workout_save',session_id=old['id'],activity=old['activity'],date=old['day'],sets=old['sets'],expected_revision=1)
  self.assertEqual(inputs(),[(180,8),(100,8),(145,11)])
  next_workout=self.call('training_session',mode='start',routine_id=routine['id'])
  self.assertEqual([(r['weight'],r['reps']) for r in next_workout['sets']],inputs())
  self.assertEqual([(r['performance_set_index'],r['weight']) for r in next_workout['progression_previous']],[(0,180),(2,145)])

 def test_accepting_inserted_warmup_preserves_independent_working_defaults(self):
  routine=self.call('routine_save',name='A',sets=[dict(exercise='Press',weight=w,reps=8) for w in [101,102,103]])
  live=self.call('training_session',mode='start',routine_id=routine['id'])
  for i,row in enumerate(live['sets']):row.update(weight=180-i*10,completed=i!=2)
  live['sets'].insert(1,{**live['sets'][0],'set_type':'warmup','weight':80})
  saved=self.call('training_session',**dict(live,mode='finish',expected_revision=live['revision']))
  updated=self.call('routine_save',id=routine['id'],expected_revision=1,source_workout_id=saved['id'])
  self.assertEqual([s['weight'] for s in updated['sets']],[101,None,102,103])
  next_workout=self.call('training_session',mode='start',routine_id=routine['id'])
  self.assertEqual([s['weight'] for s in next_workout['sets']],[180,80,170,103])

 def test_recreated_group_uses_same_movement_only_when_unambiguous(self):
  r=self.routine('A')
  self.finish(r,[(180,8,True),(150,9,True),(140,10,True)],'2026-11-01')
  new_rows=[{**row,'exercise_group':'new'} for row in r['sets']]
  self.call('routine_save',id=r['id'],expected_revision=1,name='A',sets=new_rows)
  view=self.s.dispatch('training')
  self.assertEqual([s['weight'] for s in view['routines'][0]['sets']],[180,150,140])
  self.assertTrue(all(s['exercise_key']=='new' for s in view['previous_sets'][r['id']]))
  self.call('routine_save',id=r['id'],expected_revision=2,name='A',sets=[*new_rows,{**new_rows[0],'exercise_group':'another'}])
  self.assertEqual([s['weight'] for s in self.s.dispatch('training')['routines'][0]['sets']],[100,100,100,100])

 def test_slots_restart_for_each_exercise_group(self):
  r=self.call('routine_save',name='Pairs',sets=[dict(exercise='Bench',exercise_group=group,weight=100,reps=8,weight_unit='lb') for group in ['a','b','a','b','a','b']])
  saved=self.finish(r,[(110,8,True),(60,8,True),(100,7,False),(55,7,True),(90,6,True),(50,6,False)],'2026-11-01')
  self.assertEqual([1,1,2,3],[row['set_number'] for row in saved['sets']])
if __name__=='__main__':unittest.main()
