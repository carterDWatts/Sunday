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
 def test_default_update_saves_structure_and_completed_values_but_not_effort(self):
  saved=self.finish();updated=self.update(saved)
  self.assertEqual(updated['name'],'Push');self.assertEqual(len(updated['sets']),2)
  self.assertEqual(updated['sets'][0]['set_type'],'warmup');self.assertEqual(updated['sets'][1]['set_type'],'drop')
  self.assertEqual(updated['sets'][0]['rest_seconds'],60);self.assertEqual(updated['sets'][1]['superset_id'],'pair')
  self.assertEqual((updated['sets'][0]['weight'],updated['sets'][0]['reps']),(110,9))
  self.assertIsNone(updated['sets'][1]['weight']);self.assertIsNone(updated['sets'][1]['reps'])
  self.assertTrue(all(not r['completed'] and 'rpe' not in r for r in updated['sets']))
  self.assertEqual(self.call('workouts',session_id=saved['id']),saved)
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  self.assertEqual((w['sets'][0]['weight'],w['sets'][0]['reps']),(110,9))
  self.assertNotIn('rpe',w['sets'][0]);self.assertIsNone(w['sets'][1]['reps'])
 def test_offline_finish_can_update(self):
  saved=self.finish(True);updated=self.update(saved,update_scope='layout')
  self.assertEqual([(r['set_type'],r['weight'],r['reps']) for r in updated['sets']],[('warmup',110,9),('drop',None,None)])
 def test_full_update_persists_added_reordered_and_skipped_sets_across_later_workouts(self):
  live=self.call('training_session',mode='start',routine_id=self.r['id'])
  first=live['sets'][0]
  added={**first,'client_set_id':'new','weight':55.25,'weight_unit':'kg','reps':10,'completed':True}
  skipped={**first,'client_set_id':'skip','weight':999,'reps':99,'completed':False}
  first.update(completed=True,weight=115.75,reps=7,rest_seconds=45)
  timed=dict(exercise='Run',tracking_type='distance_duration',client_set_id='run',duration_seconds=215,distance=0.5,distance_unit='mi',completed=True)
  saved=self.call('training_session',mode='finish',id=live['id'],expected_revision=1,sets=[skipped,added,first,timed])
  updated=self.update(saved,update_scope='template')
  with self.s.connection() as db:self.assertEqual(self.s.get(db,'routine',self.r['id']),updated)
  self.assertEqual([(r['weight'],r['reps']) for r in updated['sets'][:3]],[(None,None),(55.25,10),(115.75,7)])
  self.assertEqual(updated['sets'][1]['weight_unit'],'kg')
  self.assertEqual(updated['sets'][2]['rest_seconds'],45)
  self.assertEqual([updated['sets'][3][k] for k in ('duration_seconds','distance','distance_unit')],[215,0.5,'mi'])
  later=self.call('training_session',mode='start',routine_id=self.r['id'])
  later['sets'][0].update(weight=80,reps=6,completed=True)
  self.call('training_session',mode='finish',id=later['id'],expected_revision=1,sets=later['sets'])
  again=self.call('training_session',mode='start',routine_id=self.r['id'])
  self.assertEqual([(r['weight'],r['reps']) for r in again['sets'][:3]],[(80,6),(55.25,10),(115.75,7)])
 def test_full_update_uses_corrections_made_before_accepting(self):
  saved=self.finish()
  self.call('workout_save',session_id=saved['id'],expected_revision=1,date=saved['day'],activity='Push',
            sets=[{**saved['sets'][0],'weight':95.5,'reps':12}])
  updated=self.update(saved,update_scope='template')
  self.assertEqual((updated['sets'][0]['weight'],updated['sets'][0]['reps']),(95.5,12))
 def test_explicit_zero_replaces_a_positive_weight_in_either_save_mode(self):
  for scope in ('values','template'):
   with self.subTest(scope=scope):
    r=self.call('routine_save',name=scope,sets=[dict(exercise='Decline Crunch',weight=10,reps=8,rest_seconds=90)])
    w=self.call('training_session',mode='start',routine_id=r['id'])
    w['sets'][0].update(weight=0,reps=12,completed=True,rest_seconds=60)
    saved=self.call('training_session',mode='finish',id=w['id'],expected_revision=1,sets=w['sets'])
    updated=self.call('routine_save',id=r['id'],expected_revision=1,source_workout_id=saved['id'],update_scope=scope)
    restarted=self.call('training_session',mode='start',routine_id=r['id'])
    for source in [saved,updated,restarted]:
     row=source['sets'][0]
     self.assertEqual((row['weight'],row['weight_unit'],row['reps']),(0,'lb',12))
    self.assertEqual(restarted['sets'][0]['rest_seconds'],60 if scope=='template' else 90)
    self.call('training_session',mode='discard',id=restarted['id'],expected_revision=1)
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

 def test_values_only_matches_original_sets_after_reorder_deletion_and_warmup(self):
  routine=self.call('routine_save',name='Three sets',sets=[dict(exercise='Press',weight=w,reps=8,rest_seconds=90) for w in (100,90,80)])
  live=self.call('training_session',mode='start',routine_id=routine['id'])
  first,second,third=live['sets']
  first.update(weight=105.25,reps=9,completed=True,rest_seconds=30)
  third.update(weight=85.75,reps=10,completed=True)
  warm={**first,'client_set_id':'one-off-warm','weight':25,'set_type':'warmup'}
  extra={**first,'client_set_id':'one-off-work','weight':999}
  saved=self.call('training_session',mode='finish',id=live['id'],expected_revision=1,sets=[warm,third,extra,first])
  updated=self.call('routine_save',id=routine['id'],source_workout_id=saved['id'],expected_revision=1,update_scope='values')
  expected=[(105.25,9),(90,8),(85.75,10)]
  for template in (updated,self.call('training_session',mode='start',routine_id=routine['id'])):
   self.assertEqual([(r['weight'],r['reps']) for r in template['sets']],expected)
   self.assertTrue(all(r['rest_seconds']==90 and r['set_type']=='normal' for r in template['sets']))
  self.assertEqual([r['weight'] for r in saved['sets']],[25,85.75,999,105.25])
 def test_one_off_exercise_is_history_only_even_when_saving_layout(self):
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  source=w['sets'][0]
  swap=dict(exercise='Pulldown',exercise_group='replacement',client_set_id='new-set',swap_for_set=source['client_set_id'],weight=55,reps=10,completed=True)
  added=dict(exercise='Calf raise',weight=20,reps=12)
  saved=self.call('training_session',mode='finish',id=w['id'],expected_revision=1,sets=[swap,added])
  updated=self.update(saved)
  self.assertEqual([r['exercise'] for r in updated['sets']],['Bench','Calf raise'])
  self.assertEqual([r['exercise'] for r in saved['sets']],['Pulldown'])
  self.assertEqual(updated['sets'][0]['weight'],100)
 def test_values_only_never_imports_the_substitute(self):
  earlier=self.call('training_session',mode='start',routine_id=self.r['id'])
  earlier['sets'][0].update(completed=True,weight=122.5)
  self.call('training_session',mode='finish',id=earlier['id'],expected_revision=1,sets=earlier['sets'])
  w=self.call('training_session',mode='start',routine_id=self.r['id'])
  swap={**w['sets'][0],'exercise':'Row','completed':True,'weight':450,'swap_for_set':w['sets'][0]['client_set_id'],'client_set_id':'swap'}
  saved=self.call('training_session',mode='finish',id=w['id'],expected_revision=1,sets=[swap])
  self.assertEqual(self.call('training')['routines'][0]['sets'][0]['weight'],122.5)
  updated=self.update(saved,update_scope='values')
  self.assertEqual([(r['exercise'],r['weight']) for r in updated['sets']],[('Bench',122.5)])
