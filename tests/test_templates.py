import hashlib,tempfile,unittest
from pathlib import Path
from grocery import Store,Invalid
from movements import CATALOGUE

class TemplateTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'a.sqlite');self.other=Store(Path(self.tmp.name)/'b.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def call(self,action,**args):return self.s.dispatch(action,{'request_id':hashlib.sha256(str(args).encode()).hexdigest(),**args})
 def test_units_are_account_preferences_not_history_migrations(self):
  self.call('workout_save',session_id='historic',expected_revision=0,date='2026-11-17',activity='Push',sets=[{'exercise':'Bench','weight':186,'weight_unit':'lb','reps':8}])
  history=self.s.dispatch('workouts')
  self.call('profile_update',unit_system='metric')
  with self.s.connection() as db:
   self.assertEqual('metric',self.s.get(db,'meta','settings')['unit_system'])
  with self.other.connection() as db:
   self.assertNotEqual('metric',self.other.get(db,'meta','settings',{}).get('unit_system'))
  self.assertEqual(history,self.s.dispatch('workouts'))
  with self.assertRaises(Invalid):self.call('settings',unit_system='bad')
 def test_read_only_catalogue_and_aliases(self):
  before=hashlib.sha256(CATALOGUE.read_bytes()).hexdigest();rows=self.s.dispatch('movements');self.assertGreaterEqual(len(rows),20)
  self.assertEqual(len(rows),len({m['id'] for m in rows}))
  iso=next(m for m in rows if m['name']=='Iso-Lateral Bench Press (Machine)');self.assertIn('iso lat bench',iso['aliases']);self.assertIn('chest',iso['body_parts'])
  self.assertEqual(before,hashlib.sha256(CATALOGUE.read_bytes()).hexdigest())
 def test_template_metadata_order_and_workouts_unchanged(self):
  self.call('workout_save',session_id='history',expected_revision=0,date='2026-11-17',activity='Old workout',sets=[{'exercise':'iso lat bench','weight':186,'weight_unit':'lb','reps':8}])
  history=self.s.dispatch('workouts');rows=self.s.dispatch('movements');iso=next(m for m in rows if m['name']=='Iso-Lateral Bench Press (Machine)');plank=next(m for m in rows if m['name']=='Plank')
  args={'name':'Push','sets':[{'exercise':'untrusted name','movement_id':iso['id'],'exercise_group':'a','weight':186,'reps':8,'rest_seconds':150},{'exercise':plank['name'],'movement_id':plank['id'],'exercise_group':'b','duration_seconds':45,'rest_seconds':30}]}
  saved=self.call('routine_save',**args)
  self.assertEqual(saved['sets'][0]['exercise'],iso['name']);self.assertEqual(saved['sets'][0]['rest_seconds'],150);self.assertEqual(saved['sets'][1]['duration_seconds'],45);self.assertEqual(saved['sets'][1]['tracking_type'],'duration')
  self.assertEqual(history,self.s.dispatch('workouts'));self.assertIsNone(self.s.dispatch('training')['active'])
  again=self.call('routine_save',**args);self.assertEqual(saved,again)
  edited=self.call('routine_save',id=saved['id'],expected_revision=1,name='Push edit',sets=saved['sets'][::-1]);self.assertEqual(edited['sets'][0]['movement_id'],plank['id'])
  with self.assertRaises(Invalid):self.call('routine_save',id=saved['id'],expected_revision=1,name='Stale',sets=saved['sets'])
 def test_account_custom_exercises_and_validation(self):
  custom=self.call('movement_save',name='My timed hold',body_parts=['core'],tracking_type='duration')
  self.assertTrue(any(m['id']==custom['id'] for m in self.s.dispatch('movements')));self.assertFalse(any(m['id']==custom['id'] for m in self.other.dispatch('movements')))
  with self.assertRaises(Invalid):self.other.dispatch('routine_save',{'request_id':'cross','name':'No','sets':[{'exercise':custom['name'],'movement_id':custom['id']}]})
  for name,parts,kind in [('my timed hold',['core'],'duration'),('Invalid',['invented'],'duration'),('Invalid',['core'],'invented')]:
   with self.assertRaises(Invalid):self.call('movement_save',name=name,body_parts=parts,tracking_type=kind)
  for rest in [-1,3601,2.5]:
   with self.assertRaises(Invalid):self.call('routine_save',name='No',sets=[{'exercise':'Bench','rest_seconds':rest}])
  self.assertEqual([],self.s.dispatch('workouts'));self.assertEqual([],self.other.dispatch('workouts'))
 def test_decline_crunch_tracks_added_weight_from_zero(self):
  movement=next(m for m in self.s.dispatch('movements') if m['name']=='Decline Crunch')
  self.assertEqual(movement['tracking_type'],'weight_reps')
  routine=self.call('routine_save',name='Core',sets=[{'exercise':movement['name'],'movement_id':movement['id'],'weight':0,'weight_unit':'lb','reps':12}])
  workout=self.call('training_session',mode='start',routine_id=routine['id'])
  row=workout['sets'][0];self.assertEqual(row['weight'],0);self.assertEqual(row['tracking_type'],'weight_reps')
  row['completed']=True
  self.call('training_session',mode='finish',id=workout['id'],expected_revision=workout['revision'],sets=[row],date='2026-11-17')
  workout=self.call('training_session',mode='start',routine_id=routine['id'],request_id='start-with-added-weight')
  self.assertEqual(workout['sets'][0]['weight'],0)
  row={**workout['sets'][0],'weight':10,'completed':True}
  self.call('training_session',mode='finish',id=workout['id'],expected_revision=workout['revision'],sets=[row],date='2026-11-18')
  self.assertEqual(self.s.dispatch('training')['routines'][0]['sets'][0]['weight'],10)
if __name__=='__main__':unittest.main()
