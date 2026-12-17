import tempfile,unittest,copy
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat,GOALS_PROMPT,COACHING_PROMPT

class GoalsTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'one.sqlite')
  self.day=patch.object(Store,'current_day',return_value='2026-11-18');self.day.start()
 def tearDown(self):self.day.stop();self.tmp.cleanup()
 def scan(self,id,day,**values):return self.s.dispatch('scan_save',{'request_id':'scan:'+id,'id':id,'day':day,**values})
 def save(self,**args):return self.s.dispatch('goal_save',{'request_id':args.pop('request_id','save'),**args})
 def workout(self,id,day,exercise,weight,reps,**extra):return self.s.dispatch('workout_save',{'request_id':'work:'+id,'session_id':id,'expected_revision':0,'date':day,'activity':id,'sets':[{'exercise':exercise,'weight':weight,'weight_unit':'lb','reps':reps,**extra}]})
 def test_scan_baseline_relative_gain_progress_and_isolation(self):
  self.scan('one','2026-11-01',body_fat_fraction=.236,lean_mass_lb=113,total_mass_lb=154.8)
  goal=self.save(metric='lean_mass_lb',target_delta=5,title='Gain lean mass')
  self.assertEqual(goal['target'],118);self.assertEqual(goal['baseline']['value'],113)
  self.scan('two','2026-11-18',lean_mass_lb=115)
  g=self.s.dispatch('goals',{})[0];self.assertEqual(g['progress_percent'],40);self.assertEqual(g['remaining'],3)
  self.scan('future','2026-11-20',lean_mass_lb=130)
  self.assertEqual(self.s.dispatch('goals',{})[0]['current']['value'],115)
  other=Store(Path(self.tmp.name)/'two.sqlite');self.assertEqual(other.dispatch('goals',{}),[])
  bf=self.save(request_id='bf',metric='body_fat_pct',target=20)
  self.assertAlmostEqual(bf['baseline']['value'],23.6);self.assertFalse(bf['target_met'])
 def test_no_scan_and_missing_metric_are_unknown(self):
  with self.assertRaises(Invalid):self.save(metric='lean_mass_lb',target_delta=5)
  g=self.save(metric='body_fat_pct',target=20);self.assertIsNone(g['current']);self.assertIsNone(g['progress_percent'])
  self.scan('one','2026-11-18',body_fat_fraction=.24)
  self.assertFalse(self.s.dispatch('goals',{})[0]['target_met'])
 def test_zero_added_weight_is_a_working_weight_but_not_a_max_estimate(self):
  self.workout('zero','2026-11-15','Decline Crunch',0,12)
  self.workout('blank','2026-11-17','Decline Crunch',None,13)
  goal=self.save(metric='strength_weight',exercise='Decline Crunch',target_reps=12,target=10)
  self.assertEqual(goal['baseline']['value'],0)
  self.assertEqual(goal['current']['source_id'],'zero')
  self.assertEqual(goal['current']['set']['reps'],12)
  estimate=self.save(request_id='estimated',metric='strength_e1rm',exercise='Decline Crunch',target=15)
  self.assertIsNone(estimate['current'])
 def test_strength_uses_matching_exercise_reps_and_sources(self):
  self.workout('one','2026-11-01','Barbell Bench Press',150,5)
  self.workout('wrong','2026-11-18','Machine Bench Press',300,8)
  self.workout('lowreps','2026-11-18','Barbell Bench Press',190,1)
  self.workout('warm','2026-11-18','Barbell Bench Press',200,5,set_type='warmup')
  g=self.save(metric='strength_weight',exercise='barbell bench press',target_reps=5,target=200)
  self.assertEqual(g['baseline']['value'],150)
  self.workout('later','2026-11-18','Barbell Bench Press',175,6)
  p=self.s.dispatch('goals',{})[0];self.assertEqual(p['progress_percent'],50);self.assertEqual(p['current']['set']['reps'],6)
  g=self.save(request_id='estimated',metric='strength_e1rm',exercise='Barbell Bench Press',target=240)
  self.assertEqual(g['current']['value'],210)
 def test_goal_revision_status_and_no_nutrition_changes(self):
  g=self.save(metric='body_fat_pct',target=20,plan='Discuss a sustainable phase.')
  before=self.s.dispatch('status',{})['settings']
  p=self.save(request_id='pause',id=g['id'],expected_revision=1,status='paused')
  self.assertEqual(p['target'],20);self.assertEqual(p['status'],'paused');self.assertEqual(p['plan'],g['plan'])
  with self.assertRaises(Invalid):self.save(request_id='stale',id=g['id'],expected_revision=1,target=19)
  self.assertEqual(before,self.s.dispatch('status',{})['settings'])
 def test_chat_saves_batch_and_has_fresh_goals_next_turn(self):
  self.scan('one','2026-11-01',lean_mass_lb=113,body_fat_fraction=.236)
  self.s.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
  c=Chat(self.s,'owner');reply={'message':'Saved both goals.','proposal':{'action':'batch_update','args':{'changes':[{'action':'goal_save','args':{'metric':'body_fat_pct','target':20}},{'action':'goal_save','args':{'metric':'lean_mass_lb','target_delta':5}}]}}}
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply):
   result=c.send('both','I want 20% body fat and five more pounds of lean mass.');self.assertTrue(result['saved']);c.accept('both')
  self.assertEqual(len(self.s.dispatch('goals',{})),2)
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Let us plan.','proposal':None}) as model:
   c.send('next','Plan meals and training')
   messages=model.call_args.args[0];self.assertIn(GOALS_PROMPT,messages[0]['content']);self.assertIn(COACHING_PROMPT,messages[0]['content']);self.assertIn('"target":118.0',messages[1]['content']);self.assertIn('"goals":',messages[1]['content'])
 def test_invalid_batch_does_not_partially_save(self):
  with self.assertRaises(Invalid):self.s.dispatch('batch_update',{'request_id':'batch','changes':[{'action':'goal_save','args':{'metric':'body_fat_pct','target':20}},{'action':'goal_save','args':{'metric':'strength_weight','exercise':'Bench','target':200}}]})
  self.assertEqual(self.s.dispatch('goals',{}),[])
