import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from chat import Chat
from grocery import Store, Invalid

class PlanningTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'test.sqlite');self.chat=Chat(self.store,'test')
  self.env=patch.dict('os.environ',{'OPENAI_API_KEY':'test','SUNDAY_CHAT_MODEL':'test'});self.env.start()
  self.store.dispatch('recipe_save',{'request_id':'recipe','recipe_id':'1','name':'Rice','yield':1,'calories':200,'protein':4,'ingredients':[{'name':'Rice','quantity':2,'unit':'oz','state':'dry'}]})
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def propose(self,id='p',servings=1):
  proposal={'action':'grocery_plan','args':{'week':'2026-11-15','date':'2026-11-15','meals':[{'date':'2026-11-16','slot':'dinner','recipe_id':'1','servings':servings}],'preferences':{}}}
  with patch.object(self.chat,'model',return_value={'message':'A suggested week.','proposal':proposal}):return self.chat.send(id,'Plan next week' if id=='p' else 'Change servings')
 def test_preview_no_writes_and_unknown_stock(self):
  before=self.store.dispatch('inventory',{})
  p=self.propose();self.assertEqual(self.store.dispatch('runs',{}),[])
  self.assertEqual(self.store.dispatch('export',{})['plans'],[])
  self.assertEqual(before,self.store.dispatch('inventory',{}))
  self.assertIsNone(p['proposal']['preview']['shopping']['items'][0]['on_hand'])
 def test_conversational_approval_retry(self):
  self.propose();reply=self.chat.send('yes','looks good')
  self.assertIn('saved',reply['assistant'])
  self.assertEqual(reply,self.chat.send('yes','looks good'))
  self.assertEqual(len(self.store.dispatch('runs',{})),1)
  self.assertEqual(self.store.dispatch('nutrition',{}),[])
 def test_order_it_never_records_purchase(self):
  self.propose();r=self.chat.send('order','ok order it')
  self.assertIn('Nothing has been ordered',r['assistant'])
  self.assertEqual(self.store.dispatch('orders',{}),[])
  self.assertEqual(self.store.dispatch('runs',{})[0]['status'],'planning')
 def test_revision_and_old_draft_protection(self):
  p=self.propose();self.propose('revision',2)
  with self.assertRaises(Invalid):self.chat.accept(p['id'])
  self.chat.send('yes','save this plan')
  self.assertEqual(self.store.dispatch('runs',{})[0]['meals'][0]['servings'],2)
 def test_external_plan_change_blocks_stale_save(self):
  self.propose()
  self.store.dispatch('plan',{'request_id':'elsewhere','week':'2026-11-15','meals':[]})
  with self.assertRaises(Invalid):self.chat.accept('p')
  self.assertEqual(self.store.dispatch('runs',{}),[])
 def test_invalid_proposal_rolls_back_preferences(self):
  with self.assertRaises(Invalid):self.chat.prepare_plan({'week':'2026-11-15','meals':[{'date':'2026-11-16','slot':'dinner','recipe_id':'missing'}],'preferences':{'budget':100}},'bad')
  self.assertNotIn('budget',self.store.dispatch('status',{})['settings'])
 def test_saved_week_updates_same_run(self):
  self.propose();self.chat.accept('p');self.propose('revision',3);self.chat.accept('revision')
  runs=self.store.dispatch('runs',{});self.assertEqual(len(runs),1);self.assertEqual(runs[0]['meals'][0]['servings'],3)
 def test_whole_serving_account_rejects_fractional_plans(self):
  self.store.dispatch('settings',{'request_id':'whole','whole_serving_plans':True})
  with self.assertRaises(Invalid):self.propose('fraction',1.2)
  self.assertEqual(self.store.dispatch('runs',{}),[])
  result=self.propose('whole',1)
  self.assertEqual(result['proposal']['args']['meals'][0]['servings'],1)
