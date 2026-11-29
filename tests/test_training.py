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
