import tempfile,unittest,uuid
from pathlib import Path
from grocery import Store,Invalid
class LibraryTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'a.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def call(self,action,**args):return self.store.dispatch(action,dict(args,request_id=str(uuid.uuid4())))
 def test_order_folders_revision_and_history(self):
  a=self.call('routine_save',name='Push',sets=[{'exercise':'Bench','reps':8,'weight':100}]);b=self.call('routine_save',name='Pull',sets=[{'exercise':'Row','reps':8,'weight':100}])
  self.call('workout_save',session_id='history',expected_revision=0,date='2026-11-18',activity='Push',sets=[{'exercise':'Bench','weight':100,'weight_unit':'lb','reps':8}])
  history=self.store.dispatch('workouts');routines=self.store.dispatch('training')['routines'];layout=self.store.dispatch('training')['library']
  self.assertCountEqual(layout['folders'][0]['routine_ids'],[a['id'],b['id']])
  saved=self.call('training_library',expected_revision=0,folders=[{'id':'weekly','name':'Weekly','routine_ids':[b['id']]},{'id':'other','name':'Other','routine_ids':[a['id']]}])
  self.assertEqual(self.store.dispatch('training')['library'],saved)
  with self.assertRaises(Invalid):self.call('training_library',expected_revision=0,folders=saved['folders'])
  with self.assertRaises(Invalid):self.call('training_library',expected_revision=1,folders=[{'id':'x','name':'X','routine_ids':[a['id'],a['id']]}])
  with self.assertRaises(Invalid):self.call('training_library',expected_revision=1,folders=[{'id':'x','name':'X','routine_ids':['another-account']}])
  self.assertEqual(self.store.dispatch('workouts'),history);self.assertEqual(self.store.dispatch('training')['routines'],routines)
  self.assertEqual(Store(Path(self.tmp.name)/'b.sqlite').dispatch('training')['library']['revision'],0)
  c=self.call('routine_save',name='Legs',sets=[{'exercise':'Squat','reps':8,'weight':100}]);self.assertIn(c['id'],self.store.dispatch('training')['library']['folders'][0]['routine_ids'])

 def test_delete_only_template_and_preserve_history_and_active(self):
  r=self.call('routine_save',name='Push',sets=[{'exercise':'Bench','reps':8,'weight':100}])
  other=self.call('routine_save',name='Pull',sets=[{'exercise':'Row','reps':8,'weight':80}])
  self.call('workout_save',session_id='history',expected_revision=0,date='2026-11-18',activity='Push',sets=[{'exercise':'Bench','weight':100,'weight_unit':'lb','reps':8}])
  active=self.call('training_session',mode='start',routine_id=r['id']);history=self.store.dispatch('workouts')
  with self.assertRaises(Invalid):self.call('routine_delete',id=r['id'],expected_revision=0)
  with self.assertRaises(Invalid):self.call('routine_delete',id='another-account',expected_revision=1)
  request={'id':r['id'],'expected_revision':1,'request_id':str(uuid.uuid4())}
  deleted=self.store.dispatch('routine_delete',request)
  self.assertEqual(self.store.dispatch('routine_delete',request),deleted)
  state=self.store.dispatch('training')
  self.assertEqual([x['id'] for x in state['routines']],[other['id']]);self.assertEqual(state['active'],active)
  self.assertEqual(self.store.dispatch('workouts'),history)
  self.assertNotIn(r['id'],[rid for f in state['library']['folders'] for rid in f['routine_ids']])
  self.assertEqual(state['library']['revision'],1)
  with self.assertRaises(Invalid):self.call('training_library',expected_revision=0,folders=state['library']['folders'])
