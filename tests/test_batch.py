import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat
class BatchTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'db.sqlite')
  for rid in ('1','2'):
   self.s.dispatch('recipe_save',{'request_id':'r'+rid,'recipe_id':rid,'name':'Meal '+rid,'calories':500,'protein':30,'ingredients':[{'name':'Rice','quantity':1,'unit':'cup','state':'dry','nutrition':{'basis_quantity':1,'basis_unit':'cup','calories':500,'protein_g':30,'source':'Test fixture','estimated':True}}]})
  self.s.dispatch('run_save',{'request_id':'run','run_id':'week','date':'2026-11-15','meals':[{'recipe_id':'1','servings':1}]})
 def tearDown(self):self.tmp.cleanup()
 def changes(self):
  return [{'action':'recipe_save','args':{**r,'expected_revision':r['revision'],'name':'Updated '+r['name']}} for r in self.s.dispatch('recipes',{})]
 def test_atomic_batch_retry_and_conflict(self):
  changes=self.changes();changes[-1]['args']['expected_revision']=99
  with self.assertRaises(Invalid):self.s.dispatch('batch_update',{'request_id':'fail','changes':changes})
  self.assertEqual(self.s.dispatch('recipes',{})[0]['name'],'Meal 1')
  changes=self.changes();a={'request_id':'pass','changes':changes}
  first=self.s.dispatch('batch_update',a);self.assertEqual(first,self.s.dispatch('batch_update',a))
  self.assertEqual(first['saved_count'],2)
  self.assertEqual(self.s.dispatch('recipes',{})[0]['revision'],2)
 def test_order_report_keeps_stock_and_unknowns(self):
  before=self.s.dispatch('inventory',{})
  a={'request_id':'order','run_id':'week','expected_revision':1,'user_reported_ordered':True}
  o=self.s.dispatch('report_order',a);self.assertEqual(o,self.s.dispatch('report_order',a))
  self.assertEqual(o['status'],'ordered');self.assertIsNone(o['total'])
  self.assertTrue(o['stock_applied'])
  self.assertIsNone(self.s.dispatch('inventory',{})[0]['quantity'])
  self.assertTrue(self.s.dispatch('inventory',{})[0]['pantry_available'])
  self.s.dispatch('report_order',dict(a,request_id='repeat-order'))
  self.assertIsNone(self.s.dispatch('inventory',{})[0]['quantity'])
  self.assertTrue(self.s.dispatch('inventory',{})[0]['pantry_available'])
  self.assertEqual(self.s.dispatch('runs',{'run_id':'week'})['status'],'ordered')
  self.assertEqual(len(self.s.dispatch('orders',{})),1)
 def test_order_and_recipes_roll_back_together(self):
  changes=[{'action':'report_order','args':{'run_id':'week','expected_revision':1,'user_reported_ordered':True}}]+self.changes()
  changes[-1]['args']['expected_revision']=99
  with self.assertRaises(Invalid):self.s.dispatch('batch_update',{'request_id':'bad-all','changes':changes})
  self.assertEqual(self.s.dispatch('orders',{}),[]);self.assertEqual(self.s.dispatch('runs',{'run_id':'week'})['status'],'planning')
 def test_chat_preview_no_writes_and_single_approval(self):
  c=Chat(self.s,'one');proposal={'action':'batch_update','args':{'changes':self.changes()}}
  with patch.dict('os.environ',{'OPENAI_API_KEY':'test','SUNDAY_CHAT_MODEL':'test'}),patch.object(c,'model',return_value={'message':'Review all changes','proposal':proposal}):
   c.send('batch','Update both recipes')
  self.assertEqual(self.s.dispatch('recipes',{})[0]['revision'],1)
  c.accept('batch');c.accept('batch')
  self.assertTrue(all(r['revision']==2 for r in self.s.dispatch('recipes',{})))
  other=Store(Path(self.tmp.name)/'other.sqlite');self.assertEqual(other.dispatch('recipes',{}),[])
 def test_assessment_exposes_shortfalls_and_pending_labels(self):
  self.s.dispatch('settings',{'request_id':'goals','calorie_goal':2200,'calorie_reserve':300,'protein_goal_g':120})
  self.s.dispatch('plan',{'request_id':'p','week':'2026-11-15','meals':[{'date':'2026-11-15','slot':'lunch','recipe_id':'1','servings':1}]})
  d=self.s.dispatch('plan_assessments',{})[0]['days'][0]
  self.assertEqual(d['protein_shortfall'],90);self.assertEqual(d['meal_calorie_budget'],1900);self.assertEqual(d['open_slots'],['dinner'])

 def test_repeat_order_report_does_not_restart_order(self):
  a={'run_id':'week','expected_revision':1,'user_reported_ordered':True}
  one=self.s.dispatch('report_order',dict(a,request_id='first'))
  two=self.s.dispatch('report_order',dict(a,request_id='repeat'))
  self.assertEqual(one,two);self.assertEqual(len(self.s.dispatch('orders',{})),1)
 def test_chat_pantry_count_preview_and_stale_save(self):
  c=Chat(self.s,'one');i=self.s.dispatch('inventory',{})[0]
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Review pantry count','proposal':{'action':'count','args':{'item_id':i['item_id'],'quantity':2,'unit':'cup','location':'Pantry'}}}):c.send('count','I have two cups of rice')
  self.assertIsNone(self.s.dispatch('inventory',{})[0]['quantity']);c.accept('count');c.accept('count');self.assertEqual(self.s.dispatch('inventory',{})[0]['quantity'],2)
  with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Review pantry count','proposal':{'action':'count','args':{'item_id':i['item_id'],'quantity':3}}}):c.send('count2','Actually three cups')
  self.s.dispatch('count',{'request_id':'changed','item_id':i['item_id'],'quantity':4})
  with self.assertRaises(Invalid):c.accept('count2')
 def test_chat_receipt_after_order(self):
  self.s.dispatch('report_order',{'request_id':'order','run_id':'week','expected_revision':1,'user_reported_ordered':True})
  i=self.s.dispatch('inventory',{})[0];self.s.dispatch('count',{'request_id':'empty','item_id':i['item_id'],'quantity':0})
  c=Chat(self.s,'one');args={'run_id':'week','lines':[{'item_id':i['item_id'],'total_received_quantity':2,'unit':'cup'}],'label_checked':True,'dietary_suitable':True,'finished':True}
  with self.assertRaises(Invalid),patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Review delivery','proposal':{'action':'run_receive','args':args}}):c.send('receipt','It arrived; labels checked and suitable')
  self.assertEqual(self.s.dispatch('inventory',{})[0]['quantity'],0)

 def test_receipt_metadata_update_preserves_stock(self):
  self.s.dispatch('report_order',{'request_id':'ordered','run_id':'week','expected_revision':1,'user_reported_ordered':True})
  before=self.s.dispatch('inventory',{})
  with self.s.connection() as db:
   self.s.put(db,'chat_attachment','receipt',{'id':'receipt'});db.commit()
  revision=self.s.dispatch('runs',{'run_id':'week'})['revision']
  args={'request_id':'receipt','run_id':'week','expected_revision':revision,'user_reported_ordered':True,'retailer':'Amazon','total':111.88,'confirmation':'one; two','receipt_attachment_ids':['receipt']}
  order=self.s.dispatch('report_order',args)
  self.assertEqual(order['total'],111.88);self.assertEqual(order['receipt_attachment_ids'],['receipt'])
  self.assertEqual(before,self.s.dispatch('inventory',{}))
  self.assertEqual(order,self.s.dispatch('report_order',dict(args,request_id='repeat-receipt')))
  with self.assertRaises(Invalid):self.s.dispatch('report_order',dict(args,request_id='stale',total=112))
  with self.assertRaises(Invalid):self.s.dispatch('report_order',dict(args,request_id='foreign',receipt_attachment_ids=['other-account']))

 def test_package_size_without_invented_conversion(self):
  item=self.s.dispatch('inventory',{})[0]
  result=self.s.dispatch('count',{'request_id':'package','item_id':item['item_id'],'purchased_package':{'quantity':16,'unit':'oz','date':'2026-11-15'}})
  self.assertIsNone(result['quantity'])
  self.assertEqual(result['purchased_package']['quantity'],16)
  self.assertTrue(result['pantry_available'])
