import tempfile,unittest
from pathlib import Path
from grocery import Store,Invalid
class TrainingTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def test_routine_resume_finish_and_retry(self):
  routine=self.s.dispatch('routine_save',{'request_id':'routine','name':'Push','sets':[{'exercise':'Bench','weight':100,'weight_unit':'lb','reps':8}]})
  a={'request_id':'start','mode':'start','routine_id':routine['id']};w=self.s.dispatch('training_session',a)
  self.assertEqual(w,self.s.dispatch('training_session',a))
  self.assertEqual(self.s.dispatch('training',{})['active'],w)
  self.assertIsNone(Store(Path(self.tmp.name)/'other.sqlite').dispatch('training',{})['active'])
  with self.assertRaises(Invalid):self.s.dispatch('training_session',{'request_id':'second','mode':'start'})
  w['sets'][0]['completed']=True
  saved=self.s.dispatch('training_session',{**w,'request_id':'save','mode':'save','expected_revision':w['revision']})
  with self.assertRaises(Invalid):self.s.dispatch('training_session',{**w,'request_id':'stale','mode':'save','expected_revision':w['revision']})
  finish={**saved,'request_id':'finish','mode':'finish','expected_revision':saved['revision']}
  result=self.s.dispatch('training_session',finish)
  self.assertEqual(result,self.s.dispatch('training_session',finish));self.assertEqual(len(result['sets']),1)
  self.assertIsNone(self.s.dispatch('training',{})['active']);self.assertEqual(len(self.s.dispatch('workouts',{})),1)
  self.assertFalse(self.s.dispatch('training',{})['routines'][0]['sets'][0]['completed'])
 def test_unfinished_sets_not_logged(self):
  w=self.s.dispatch('training_session',{'request_id':'start','mode':'start'})
  with self.assertRaises(Invalid):self.s.dispatch('training_session',{**w,'request_id':'finish','mode':'finish','expected_revision':1})
  self.s.dispatch('training_session',{**w,'request_id':'discard','mode':'discard','expected_revision':1})
  self.assertEqual(self.s.dispatch('workouts',{}),[])

 def test_watch_late_set_preserves_slots_corrections_and_current_session(self):
  def act(mode,rid,**fields):return self.s.dispatch('training_session',{'mode':mode,'request_id':rid,**fields})
  w=act('start','start')
  rows=[{'exercise':'Bench','weight':95,'reps':8,'client_set_id':token,'completed':token!='second'} for token in ('first','second','third')]
  saved=act('finish','done',id=w['id'],expected_revision=1,sets=rows)
  current=act('start','next')
  saved['sets'][2-1]['weight']=101.25
  self.s.dispatch('workout_save',{'request_id':'correct','session_id':saved['id'],'activity':'Push','date':saved['day'],'expected_revision':1,'notes':'Edited on phone','sets':saved['sets']})
  event={'id':w['id'],'token':'second','values':{'kind':'weight_reps','weightUnit':'lb','weight':98.75,'reps':7}}
  for retry in range(2):
   self.assertEqual(act('watch_completed_set','late'+str(retry),**event)['merged'],retry==0)
  record=self.s.dispatch('workouts',{'session_id':saved['id']})
  self.assertEqual([(s['set_number'],s['weight']) for s in record['sets']],[(1,95),(2,98.75),(3,101.25)])
  self.assertEqual(record['notes'],'Edited on phone')
  self.assertEqual(self.s.dispatch('training',{})['active']['id'],current['id'])
