import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat,EATING_OUT_PROMPT

class DiningAreaTest(unittest.TestCase):
 def test_chat_remembers_area_and_other_accounts_do_not_receive_it(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'one.sqlite');s.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
   c=Chat(s,'one');reply={'message':'I will look nearby.','proposal':{'action':'profile_update','args':{'office_area':'Capitol Hill, Seattle'}}}
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value=reply):
    self.assertTrue(c.send('area','My office is in Capitol Hill, Seattle')['saved']);c.accept('area')
   with patch.object(c,'connection',return_value={'name':'test'}),patch.object(c,'model',return_value={'message':'Looking nearby.','proposal':None}) as model:
    c.send('next','Where should I get lunch?')
    messages=model.call_args.args[0];self.assertIn(EATING_OUT_PROMPT,messages[0]['content']);context=json.loads(messages[1]['content'].split(': ',1)[1]);self.assertEqual(context['settings']['office_area'],'Capitol Hill, Seattle')
   self.assertNotIn('office_area',Store(Path(d)/'two.sqlite').dispatch('status',{})['settings'])
   s.dispatch('profile_update',{'request_id':'clear','office_area':''});self.assertEqual(s.dispatch('status',{})['settings']['office_area'],'')
 def test_area_validation_and_preserving_other_preferences(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'one.sqlite');s.dispatch('settings',{'request_id':'pref','protein_goal_g':120})
   s.dispatch('profile_update',{'request_id':'area','home_area':'  Queen Anne, Seattle  '});settings=s.dispatch('status',{})['settings'];self.assertEqual(settings['home_area'],'Queen Anne, Seattle');self.assertEqual(settings['protein_goal_g'],120)
   for i,value in enumerate([{},123,'a'*301]):
    with self.assertRaises(Invalid):s.dispatch('profile_update',{'request_id':str(i),'office_area':value})
