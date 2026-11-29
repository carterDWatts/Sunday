import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid,ROOT
from chat import Chat
class NutritionEditTest(unittest.TestCase):
 def test_correction_retry_stock_and_undo(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');s.dispatch('catalogue_import',{'request_id':'import','catalogue':json.loads((ROOT/'tests/fixtures/catalogue.json').read_text())})
   # catalogue_import takes recipes as the catalogue argument via helper below
   recipe=s.dispatch('recipes',{})[0]
   e=s.dispatch('meal',{'request_id':'meal','event_id':'e','recipe_id':recipe['recipe_id'],'date':'2026-11-16','prepared':1,'eaten':1})
   before=s.dispatch('inventory',{});row=s.dispatch('nutrition',{})[0]
   args={'request_id':'edit','id':row['id'],'expected_entry':row,'calories':815,'protein_g':57}
   s.dispatch('nutrition_edit',args);s.dispatch('nutrition_edit',args)
   self.assertEqual(len(s.dispatch('nutrition',{})),1);self.assertEqual(s.dispatch('daily',{'date':'2026-11-16'})['calories'],815)
   self.assertEqual(before,s.dispatch('inventory',{}))
   with self.assertRaises(Invalid):s.dispatch('nutrition_edit',{**args,'request_id':'stale'})
   e=s.dispatch('events',{'event_id':'e'})
   s.dispatch('meal',{'request_id':'undo','event_id':'e','expected_revision':e['revision'],'recipe_id':recipe['recipe_id'],'date':'2026-11-16','prepared':0,'eaten':0})
   self.assertEqual(s.dispatch('daily',{'date':'2026-11-16'})['calories'],0)
 def test_chat_edit_and_remove(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');c=Chat(s,'a')
   s.dispatch('food_log',{'request_id':'food','event_id':'f','date':'2026-11-16','description':'Lunch','calories':900,'protein_g':47})
   proposal={'action':'nutrition_edit','args':{'id':'f','calories':875,'protein_g':50}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Updated','proposal':proposal}):c.send('edit','Correct lunch')
   c.accept('edit');c.accept('edit');self.assertEqual(s.dispatch('nutrition',{})[0]['calories'],875)
   row=s.dispatch('nutrition',{})[0]
   with self.assertRaises(Invalid):Store(Path(d)/'b.sqlite').dispatch('nutrition_edit',{'request_id':'no','id':'f','expected_entry':row,'calories':1})
   with self.assertRaises(Invalid):s.dispatch('food_log',{'request_id':'bad','event_id':'f2','id':'f','description':'x','calories':1,'protein_g':1})
   s.dispatch('nutrition_edit',{'request_id':'remove','id':'f','expected_entry':row,'remove':True})
   self.assertEqual(s.dispatch('nutrition',{}),[]);self.assertEqual(s.dispatch('daily',{'date':'2026-11-16'})['calories'],0)
