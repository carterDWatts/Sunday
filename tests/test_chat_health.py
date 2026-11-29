import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat
class ChatHealthTest(unittest.TestCase):
 def test_health_chat_save_retry_and_isolation(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');c=Chat(s,'a')
   s.dispatch('daily_update',{'request_id':'existing','date':'2026-11-16','calories':800,'protein_g':70})
   reply={'message':'Right on your sleep goal.','proposal':{'action':'health_log','args':{'date':'2026-11-16','weight_lb':151.1,'sleep_hours':8}}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply):c.send('health','151.1 lbs today, slept 8 hrs')
   self.assertIsNone(s.dispatch('daily',{'date':'2026-11-16'})['weight_lb'])
   c.accept('health');c.accept('health');row=s.dispatch('daily',{'date':'2026-11-16'})
   self.assertEqual((row['weight_lb'],row['sleep_hours'],row['calories'],row['protein_g']),(151.1,8,800,70))
   self.assertFalse(Store(Path(d)/'b.sqlite').dispatch('daily',{}))
 def test_scans_profile_and_invalid_sleep(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'a.sqlite');c=Chat(s,'a')
   changes=[{'action':'profile_update','args':{'sleep_goal_hours':8}},{'action':'scan_save','args':{'day':'2026-11-16','body_fat_fraction':.2,'total_mass_lb':151.1}}]
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Review','proposal':{'action':'batch_update','args':{'changes':changes}}}):c.send('combined','Save my scan and set sleep goal to eight hours')
   c.accept('combined');c.accept('combined');self.assertEqual(len(s.dispatch('scans',{})),1)
   self.assertEqual(s.dispatch('status',{})['settings']['sleep_goal_hours'],8)
   with self.assertRaises(Invalid):s.dispatch('health_log',{'request_id':'bad','sleep_hours':25})
