import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store
from chat import Chat
class AutoSaveTest(unittest.TestCase):
 def test_explicit_logging_saves_once_and_questions_do_not(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');s.dispatch('settings',{'request_id':'enable','chat_auto_save':True});c=Chat(s,'one')
   proposal={'action':'food_log','args':{'date':'2026-11-16','description':'Coffee','quantity_text':'one cup','calories':40,'protein_g':2,'notes':'Estimated'}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Logged coffee: estimated 40 calories and 2 g protein.','proposal':proposal}) as model:
    row=c.send('coffee','I had a coffee with milk');self.assertTrue(row['saved']);self.assertTrue(c.send('coffee','I had a coffee with milk')['saved']);self.assertEqual(model.call_count,1)
   self.assertEqual(s.dispatch('daily',{'date':'2026-11-16'})['calories'],40)
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Which portion did you eat?','proposal':None}):
    row=c.send('question','How much is in this meal?');self.assertFalse(row.get('saved',False))
   self.assertEqual(len(s.dispatch('nutrition',{})),1)
   self.assertFalse(Store(Path(d)/'other.sqlite').dispatch('status',{})['settings'].get('chat_auto_save',False))
 def test_receipt_counts_auto_save_together(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');s.dispatch('settings',{'request_id':'enable','chat_auto_save':True})
   s.dispatch('count',{'request_id':'initial','item_id':'mustard','name':'Mustard','state':'jar','unit':'tsp','quantity':0})
   c=Chat(s,'one')
   proposal={'action':'batch_update','args':{'changes':[{'action':'count','args':{'item_id':'mustard','purchased_package':{'quantity':12,'unit':'oz','date':'2026-11-15'}}},{'action':'count','args':{'item_id':'chicken','name':'Chicken','state':'raw','unit':'oz','quantity':36,'purchased_package':{'quantity':2.25,'unit':'lb','date':'2026-11-15'}}}]}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Recorded both groceries.','proposal':proposal}) as model:
    row=c.send('receipt','These groceries arrived');self.assertTrue(row['saved'])
    self.assertEqual(row['result']['saved_count'],2)
    self.assertIn('recent_meal_events',model.call_args.args[0][1]['content'])
   inventory={i['item_id']:i for i in s.dispatch('inventory',{})}
   self.assertEqual(inventory['chicken']['quantity'],36)
   self.assertEqual(inventory['mustard']['purchased_package']['quantity'],12)
 def test_failed_save_retry_restores_confirmation_without_duplicate(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');s.dispatch('settings',{'request_id':'enable','chat_auto_save':True});c=Chat(s,'one')
   reply={'message':'Logged your bowl: about 900 cal and 45g protein.','proposal':{'action':'food_log','args':{'date':'2026-11-18','description':'Sweetgreen bowl','quantity_text':'1 bowl','calories':900,'protein_g':45,'notes':'Estimated'}}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply) as model:
    with patch.object(c,'accept',side_effect=OSError('Temporary failure')):
     with self.assertRaises(OSError):c.send('bowl','Log the whole bowl')
    t=c.history()['turns'][-1];self.assertTrue(t['save_error']);self.assertFalse(t.get('saved'));self.assertEqual(s.dispatch('nutrition',{}),[])
    t=c.send('bowl','Log the whole bowl');self.assertTrue(t['saved']);self.assertNotIn('save_error',t);self.assertEqual(t['assistant'],reply['message'])
    c.send('bowl','Log the whole bowl');self.assertEqual(model.call_count,1);self.assertEqual(len(s.dispatch('nutrition',{})),1)
