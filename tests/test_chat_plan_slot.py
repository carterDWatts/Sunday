import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat
class PlanSlotTest(unittest.TestCase):
 def test_chat_choice_replaces_only_slot_without_logging_food(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'test.sqlite')
   s.dispatch('settings',{'request_id':'settings','chat_auto_save':True})
   for rid in ('1','9'):s.dispatch('recipe_save',{'request_id':'r'+rid,'recipe_id':rid,'name':'Meal '+rid,'calories':500,'protein':30,'ingredients':[{'name':'Rice','quantity':1,'unit':'cup','state':'dry'}]})
   meals=[{'date':'2026-11-16','slot':'dinner','recipe_id':'9'},{'date':'2026-11-17','slot':'dinner','recipe_id':'9'}]
   old=s.dispatch('plan',{'request_id':'plan','week':'2026-11-15','meals':meals})
   c=Chat(s,'test');proposal={'action':'plan_slot','args':{'date':'2026-11-16','slot':'dinner','recipe_id':'1','servings':1}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Dinner changed to meal 1.','proposal':proposal}):
    row=c.send('choose','Make dinner 1');self.assertTrue(row['saved']);c.send('choose','Make dinner 1')
   with s.connection() as db:plan=s.get(db,'plan','2026-11-15')
   self.assertEqual(plan['meals'][0]['recipe_id'],'1');self.assertEqual(plan['meals'][1],old['meals'][1]);self.assertEqual(s.dispatch('nutrition',{}),[]);self.assertEqual(s.dispatch('events',{}),[])
   with self.assertRaises(Invalid):s.dispatch('plan_slot',{'request_id':'stale','date':'2026-11-16','slot':'dinner','recipe_id':'9','expected_slot':old['meals'][0]})
 def test_actual_food_and_remaining_plan_reconcile_together(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'test.sqlite')
   s.dispatch('settings',{'request_id':'goals','calorie_goal':2150,'protein_goal_g':120,'calorie_reserve':300})
   for rid,cal,protein in [('1',950,61),('3',750,68)]:s.dispatch('recipe_save',{'request_id':'r'+rid,'recipe_id':rid,'name':'Meal '+rid,'calories':cal,'protein':protein,'ingredients':[{'name':'Rice','quantity':1,'unit':'cup','state':'dry'}]})
   s.dispatch('plan',{'request_id':'plan','week':'2026-11-15','meals':[{'date':'2026-11-16','slot':'lunch','recipe_id':'3'},{'date':'2026-11-16','slot':'dinner','recipe_id':'1'}]})
   s.dispatch('food_log',{'request_id':'bowl','event_id':'bowl','date':'2026-11-16','description':'Restaurant bowl and latte','quantity_text':'one each','calories':1120,'protein_g':59})
   before=s.dispatch('day_plan',{'date':'2026-11-16'});self.assertEqual(before['projected_calories'],2820)
   s.dispatch('plan_slot',{'request_id':'replace-lunch','date':'2026-11-16','slot':'lunch','status':'skipped'})
   after=s.dispatch('day_plan',{'date':'2026-11-16'});self.assertEqual(after['projected_calories'],2070);self.assertEqual(after['projected_protein_g'],120);self.assertEqual(len(after['logged_food']),1)
