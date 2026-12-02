import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat

class MealVariationTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'one.sqlite')
  self.base={'recipe_id':'1','name':'Quesadilla','yield':1,'calories':440,'protein':12,'instructions':'Fold and cook.','ingredients':[{'name':'Tortilla','quantity':2,'unit':'each','state':'ready','nutrition':{'basis_quantity':1,'basis_unit':'each','calories':220,'protein_g':6,'estimated':True,'source':'Test estimate'}}]}
  self.r=self.s.dispatch('recipe_save',{'request_id':'recipe',**self.base})
  self.s.dispatch('count',{'request_id':'count','item_id':self.r['ingredients'][0]['item_id'],'quantity':10})
  self.s.dispatch('plan',{'request_id':'plan','week':'2026-11-15','meals':[{'date':d,'slot':'dinner','recipe_id':'1'} for d in ('2026-11-18','2026-11-19')]})
  self.variant=copy.deepcopy(self.base);self.variant.update(name='Quesadilla · 1 tortilla',calories=220,protein=6);self.variant['ingredients'][0]['quantity']=1
 def tearDown(self):self.tmp.cleanup()
 def save_variant(self):
  self.s.dispatch('plan_slot',{'request_id':'variation','date':'2026-11-18','slot':'dinner','recipe_id':'1','recipe_override':self.variant})
  with self.s.connection() as db:return self.s.get(db,'plan','2026-11-15')['meals'][0]
 def test_cook_saved_variation_without_another_planned_slot(self):
  slot=self.save_variant()
  event=self.s.dispatch('meal',{'request_id':'cook','event_id':'pot','variation_id':slot['variation_id'],'prepared':6,'eaten':1,'date':'2026-11-18'})
  self.assertEqual((event['recipe_snapshot']['name'],event['calories'],event['variation_id']),(self.variant['name'],220,slot['variation_id']))
  batch=self.s.dispatch('inventory',{'prepared_only':True})[0]
  self.assertEqual((batch['quantity'],batch['servings_made']),(5,6))
  with self.assertRaises(Invalid):
   self.s.dispatch('meal',{'request_id':'wrong-plan','event_id':'wrong','mode':'leftover','batch_id':batch['item_id'],'eaten':1,'date':'2026-11-19','plan_slot':'dinner'})
  self.assertEqual(self.s.dispatch('recipes',{'recipe_id':'1'}),self.r)

 def test_snapshot_projection_cooking_retry_undo_and_recipe_isolation(self):
  m=self.save_variant();self.assertEqual(self.s.dispatch('recipes',{'recipe_id':'1'}),self.r)
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-18'})['projected_calories'],220)
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-19'})['projected_calories'],440)
  self.assertEqual(self.s.dispatch('nutrition',{}),[])
  args={'request_id':'eat','event_id':'eat','date':'2026-11-18','plan_slot':'dinner','expected_plan':m,'prepared':1,'eaten':1}
  event=self.s.dispatch('meal',args);self.s.dispatch('meal',args)
  self.assertEqual(event['calories'],220);self.assertEqual(event['recipe_snapshot']['ingredients'][0]['quantity'],1)
  with self.s.connection() as db:self.assertEqual(self.s.get(db,'inventory',self.r['ingredients'][0]['item_id'])['quantity'],9)
  day=self.s.dispatch('day_plan',{'date':'2026-11-18'});self.assertEqual(day['projected_calories'],220);self.assertEqual(day['remaining_planned_meals'],[])
  self.s.dispatch('meal',{'request_id':'undo','event_id':'eat','expected_revision':1,'prepared':0,'eaten':0})
  self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-18'})['calories'],0)
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-18'})['projected_calories'],220)
  self.assertEqual(Store(Path(self.tmp.name)/'other.sqlite').dispatch('recipes',{}),[])
 def test_slot_edit_preserves_variation_and_explicit_clear_restores_recipe(self):
  self.save_variant();self.s.dispatch('plan_slot',{'request_id':'skip','date':'2026-11-18','slot':'dinner','status':'skipped'})
  self.s.dispatch('plan_slot',{'request_id':'restore','date':'2026-11-18','slot':'dinner','status':'planned'})
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-18'})['projected_calories'],220)
  self.s.dispatch('plan_slot',{'request_id':'standard','date':'2026-11-18','slot':'dinner','recipe_override':None})
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-18'})['projected_calories'],440)
 def test_snapshot_survives_base_change_and_stale_log_rejected(self):
  m=self.save_variant();self.s.dispatch('recipe_save',{'request_id':'rename',**self.base,'name':'New name','expected_revision':1})
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-18'})['remaining_planned_meals'][0]['name'],self.variant['name'])
  self.s.dispatch('plan_slot',{'request_id':'change','date':'2026-11-18','slot':'dinner','servings':2})
  with self.assertRaises(Invalid):self.s.dispatch('meal',{'request_id':'stale','event_id':'stale','date':'2026-11-18','plan_slot':'dinner','expected_plan':m})
  self.assertEqual(self.s.dispatch('nutrition',{}),[])
 def test_chat_saves_ingredient_based_variation_and_uses_it_when_eaten(self):
  self.s.dispatch('settings',{'request_id':'settings','chat_auto_save':True});c=Chat(self.s,'test')
  reply={'message':'Planned your one-tortilla quesadilla.','proposal':{'action':'plan_slot','args':{'date':'2026-11-18','slot':'dinner','recipe_id':'1','recipe_override':self.variant}}}
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply):self.assertTrue(c.send('planit','One tortilla tonight')['saved'])
  reply={'message':'Logged your quesadilla.','proposal':{'action':'meal','args':{'date':'2026-11-18','recipe_id':'1','plan_slot':'dinner','prepared':1,'eaten':1}}}
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply):self.assertTrue(c.send('ateit','I ate dinner')['saved'])
  self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-18'})['calories'],220)
  bad=copy.deepcopy(self.variant);bad['calories']=440
  with self.assertRaises(Invalid):c.validate_recipe_reply({'proposal':{'action':'plan_slot','args':{'recipe_override':bad}}})
 def test_permanent_variation_survives_plan_replacement_and_reuses_exact_snapshot(self):
  slot=self.save_variant();vid=slot['variation_id'];record=self.s.dispatch('meal_variations',{'id':vid})
  self.assertEqual(record['recipe']['ingredients'][0]['quantity'],1)
  self.assertEqual(record['planned_for'],[{'date':'2026-11-18','slot':'dinner'}])
  self.s.dispatch('plan_slot',{'request_id':'clear','date':'2026-11-18','slot':'dinner','recipe_override':None})
  self.assertEqual(self.s.dispatch('meal_variations',{'id':vid}),record)
  self.s.dispatch('plan_slot',{'request_id':'reuse','date':'2026-11-19','slot':'dinner','variation_id':vid})
  reused=self.s.dispatch('day_plan',{'date':'2026-11-19'})['remaining_planned_meals'][0]
  self.assertEqual(reused['variation_id'],vid);self.assertEqual(reused['calories'],220)
  self.assertEqual(len(self.s.dispatch('meal_variations',{})),1)
  other=Store(Path(self.tmp.name)/'other.sqlite')
  with self.assertRaises(Invalid):other.dispatch('meal_variations',{'id':vid})
  revised=copy.deepcopy(self.variant);revised['ingredients'][0]['quantity']=3;revised.update(calories=660,protein=18)
  self.s.dispatch('plan_slot',{'request_id':'newversion','date':'2026-11-19','slot':'dinner','recipe_override':revised})
  self.assertEqual(len(self.s.dispatch('meal_variations',{})),2)
  self.assertEqual(self.s.dispatch('meal_variations',{'id':vid})['recipe'],record['recipe'])
 def test_chat_context_remembers_variation_after_the_slot_is_cleared(self):
  slot=self.save_variant();self.s.dispatch('plan_slot',{'request_id':'clear','date':'2026-11-18','slot':'dinner','recipe_override':None})
  self.s.dispatch('settings',{'request_id':'autosave','chat_auto_save':True})
  c=Chat(self.s,'test')
  reply={'message':'Planned the one-tortilla version again.','proposal':{'action':'plan_slot','args':{'date':'2026-11-19','slot':'dinner','variation_id':slot['variation_id']}}}
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply) as model:
   self.assertTrue(c.send('reuse','Use the one-tortilla version again tomorrow')['saved'])
   self.assertIn('meal_variations',model.call_args.args[0][1]['content']);self.assertIn(slot['variation_id'],model.call_args.args[0][1]['content'])
  self.assertEqual(self.s.dispatch('day_plan',{'date':'2026-11-19'})['projected_calories'],220)

 def test_chat_can_change_and_eat_variation_atomically(self):
  self.s.dispatch('settings',{'request_id':'autosave-batch','chat_auto_save':True});c=Chat(self.s,'test')
  proposal={'action':'batch_update','args':{'changes':[
   {'action':'plan_slot','args':{'date':'2026-11-18','slot':'dinner','recipe_id':'1','recipe_override':self.variant}},
   {'action':'meal','args':{'date':'2026-11-18','recipe_id':'1','plan_slot':'dinner','prepared':1,'eaten':1}}]}}
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Logged your one-tortilla dinner.','proposal':proposal}):
   row=c.send('ate-variant','I ate it with one tortilla this time. Keep the permanent recipe.');self.assertTrue(row['saved']);c.send('ate-variant','I ate it with one tortilla this time. Keep the permanent recipe.')
  day=self.s.dispatch('day_plan',{'date':'2026-11-18'})
  self.assertEqual(day['logged_calories'],220);self.assertEqual(day['logged_protein_g'],6)
  self.assertEqual(day['remaining_planned_meals'],[]);self.assertEqual(len(day['logged_food']),1)
  self.assertEqual(self.s.dispatch('recipes',{})[0]['calories'],440)
  self.assertEqual(len(self.s.dispatch('events',{})),1)
 def test_combined_variation_meal_rejects_stale_snapshot_atomically(self):
  with self.s.connection() as db:before=copy.deepcopy(self.s.get(db,'plan','2026-11-15')['meals'][0])
  changes=[{'action':'plan_slot','args':{'date':before['date'],'slot':before['slot'],'recipe_id':'1','recipe_override':self.variant,'expected_slot':before}},
   {'action':'meal','args':{'event_id':'stale-batch','date':before['date'],'plan_slot':before['slot'],'expected_plan':{**before,'servings':99},'prepared':1,'eaten':1}}]
  with self.assertRaises(Invalid):self.s.dispatch('batch_update',{'request_id':'stale-batch','changes':changes})
  with self.s.connection() as db:self.assertEqual(self.s.get(db,'plan','2026-11-15')['meals'][0],before)
  self.assertEqual(self.s.dispatch('nutrition',{}),[])
