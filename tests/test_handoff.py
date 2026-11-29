import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store, Invalid
from chat import Chat

class HandoffTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'a.sqlite')
  self.s.dispatch('recipe_save',{'request_id':'recipe','recipe_id':'1','name':'Rice','yield':1,'calories':200,'protein':4,'ingredients':[{'name':'Rice','quantity':2,'unit':'oz','state':'dry'}]})
  self.run=self.s.dispatch('run_save',{'request_id':'run','run_id':'demo','date':'2026-11-15','meals':[{'recipe_id':'1','servings':2}]})
 def tearDown(self):self.tmp.cleanup()
 def save(self,key='brief'):
  return self.s.dispatch('shopping_handoff',{'request_id':key,'run_id':'demo','expected_revision':self.run['revision']})
 def test_snapshot_retry_unknown_stock_and_no_purchase(self):
  b=self.save();self.assertEqual(b,self.save());self.assertEqual(b,self.save('again'))
  self.assertEqual(b['status'],'needs_details');self.assertIn('on hand unknown',b['message'])
  self.assertIn('4 oz',b['message']);self.assertIn('dry',b['message']);self.assertIn('Wait for my approval',b['message'])
  self.assertEqual(self.s.dispatch('orders',{}),[]);self.assertEqual(self.s.dispatch('nutrition',{}),[])
  self.assertEqual(len(self.s.dispatch('shopping_briefs',{})),1)
 def test_changed_stock_creates_new_snapshot_leaves_old_intact(self):
  first=self.save();item=self.s.dispatch('inventory',{})[0]
  self.s.dispatch('count',{'request_id':'count','item_id':item['item_id'],'quantity':1})
  second=self.save('new');self.assertNotEqual(first['id'],second['id'])
  self.assertIn('shortage 3 oz',second['message'])
  self.assertEqual(self.s.dispatch('shopping_briefs',{'id':first['id']})['snapshot'],first['snapshot'])
 def test_account_isolation_and_stale_run(self):
  self.save();other=Store(Path(self.tmp.name)/'b.sqlite')
  self.assertEqual(other.dispatch('shopping_briefs',{}),[])
  with self.assertRaises(Invalid):other.dispatch('shopping_handoff',{'request_id':'x','run_id':'demo','expected_revision':1})
  self.s.dispatch('run_save',{'request_id':'edit','run_id':'demo','expected_revision':1,'meals':[{'recipe_id':'1','servings':3}]})
  with self.assertRaises(Invalid):self.save('stale')
 def test_chat_cards_are_real_recipes_and_handoff_is_server_generated(self):
  chat=Chat(self.s,'owner')
  with patch.dict('os.environ',{'OPENAI_API_KEY':'test','SUNDAY_CHAT_MODEL':'test'}),patch.object(chat,'model',return_value={'message':'Here it is','meal_cards':['1','missing','1'],'proposal':None,'handoff_request':{'run_id':'demo'}}):
   result=chat.send('test','Give me the Instacart message')
  self.assertEqual(len(result['meal_cards']),1);self.assertEqual(result['meal_cards'][0]['name'],'Rice')
  self.assertEqual(result['handoff']['id'],'GROCERY-0001');self.assertIn('ChatGPT',result['assistant'])
