import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat, CHAT_PROPOSAL_ACTIONS

class ChatTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'one.sqlite');self.chat=Chat(self.s)
  self.env=patch.dict('os.environ',{'OPENAI_API_KEY':'test','SUNDAY_CHAT_MODEL':'test'});self.env.start()
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def send(self,id,message,proposal):
  with patch.object(self.chat,'model',return_value={'message':'Review this estimate.','proposal':proposal}):return self.chat.send(id,message)
 def food(self):return {'action':'food_log','args':{'description':'Lunch','calories':500,'protein_g':30,'date':'2026-11-14','notes':'User reviewed estimate'}}
 def test_proposal_does_not_write_until_accepted_and_retries_once(self):
  self.send('1','A lunch',self.food());self.assertEqual(self.s.dispatch('nutrition',{}),[])
  self.chat.accept('1');self.chat.accept('1')
  self.assertEqual(len(self.s.dispatch('nutrition',{})),1)
  self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-14'})['calories'],500)
 def test_account_isolation_and_unsupported_write(self):
  self.send('1','Lunch',self.food())
  other=Chat(Store(Path(self.tmp.name)/'two.sqlite'));self.assertEqual(other.history()['turns'],[])
  with self.assertRaises(Invalid):other.accept('1')
  with self.assertRaises(Invalid):self.send('2','Anything',{'action':'settings','args':{'budget':1000}})
 def test_revised_conversation_invalidates_earlier_draft(self):
  self.send('1','Lunch',self.food());self.send('2','Actually no',None)
  with self.assertRaises(Invalid):self.chat.accept('1')
 def test_recipe_created_only_on_accept(self):
  self.send('1','Make eggs',{'action':'recipe_save','args':{'recipe_id':'1','name':'Eggs','calories':140,'protein':12,'ingredients':[{'name':'Egg','quantity':2,'unit':'each','state':'raw','nutrition':{'basis_quantity':1,'basis_unit':'each','calories':70,'protein_g':6,'source':'Typical egg estimate','estimated':True}}]}})
  self.assertEqual(self.s.dispatch('recipes',{}),[]);self.chat.accept('1')
  self.assertEqual(self.s.dispatch('recipes',{})[0]['name'],'Eggs')
 def test_invalid_food_does_not_change_daily(self):
  p=self.food();p['args']['calories']=-1;self.send('1','Lunch',p)
  with self.assertRaises(Invalid):self.chat.accept('1')
  self.assertEqual(self.s.dispatch('nutrition',{}),[]);self.assertEqual(self.s.dispatch('daily',{}),[])
 def test_owner_subscription_connection_is_not_shared(self):
  import json
  config=Path(self.tmp.name)/'connections.json'
  config.write_text(json.dumps({'owner':{'provider':'codex','socket':'/private/socket','name':'Astra'}}))
  with patch.dict('os.environ',{'SUNDAY_CHAT_CONNECTIONS_FILE':str(config),'OPENAI_API_KEY':'','SUNDAY_CHAT_MODEL':''}):
   self.assertTrue(Chat(self.s,'owner').enabled)
   self.assertFalse(Chat(self.s,'another-account').enabled)
   self.assertFalse(Chat(self.s).enabled)
 def test_long_reply_is_returned_and_stored_in_full_without_a_repair_turn(self):
  answer = 'Detailed comparison of choices and tradeoffs. ' * 600 + 'Final recommendation.'
  with patch.object(self.chat,'model',return_value={'message':answer,'proposal':None}) as model:
   turn = self.chat.send('long','Walk through each option in depth.')
   model.assert_called_once()
  self.assertEqual(turn['assistant'],answer)
  self.assertEqual(self.chat.history()['turns'][0]['assistant'],answer)
  self.assertFalse(turn.get('saved'))
  with patch.object(self.chat,'model',return_value={'message':'Yes','proposal':None}) as model:
   self.chat.send('next','Does that still hold?')
   self.assertIn('Final recommendation.',model.call_args.args[0][-2]['content'])
 def test_every_turn_has_app_contract_and_fresh_account_context(self):
  with patch.object(self.chat,'model',return_value={'message':'Hello','proposal':None}) as model:
   self.chat.send('one','Hello')
   self.chat.send('two','What can you do?')
   for call in model.call_args_list:
    messages=call.args[0]
    advertised = messages[0]['content'].split('Supported actions: ', 1)[1].split('.', 1)[0]
    self.assertEqual(set(advertised.split(', ')), CHAT_PROPOSAL_ACTIONS)
    self.assertIn('Sunday–Saturday',messages[0]['content'])
    self.assertIn('Sheets are frozen',messages[0]['content'])
    self.assertIn('Do not use emojis',messages[0]['content'])
    self.assertIn('Account data',messages[1]['content'])
   self.assertIn({'role':'user','content':'Hello'},model.call_args.args[0])

 def test_voice_follows_current_account_theme_without_resetting_history(self):
  from chat import MORNING_VOICE_PROMPT,NIGHT_VOICE_PROMPT,VOICE_PROMPT
  with patch.object(self.chat,'model',return_value={'message':'Noted.','proposal':None}) as model:
   for index,theme in enumerate((None,'evil-winter','sunday')):
    if theme:self.s.dispatch('settings',{'request_id':f'theme-{index}','theme':theme})
    self.chat.send(f'voice-{index}','Who are you?' if index else 'Message 0')
    messages=model.call_args.args[0];prompt=messages[0]['content']
    expected,other=(NIGHT_VOICE_PROMPT,MORNING_VOICE_PROMPT) if theme=='evil-winter' else (MORNING_VOICE_PROMPT,NIGHT_VOICE_PROMPT)
    self.assertIn(expected,prompt);self.assertNotIn(other,prompt)
    self.assertIn(VOICE_PROMPT,prompt)
    self.assertIn('Do not use emojis',prompt)
    self.assertIn('same memory, factual advice, care, capabilities and save rules',prompt)
    self.assertIn('active character comes from the current theme',prompt)
    if theme=='evil-winter':
     self.assertIn('Current character: the moon',prompt)
     self.assertNotIn('Your name is Sunny.',prompt)
    else:self.assertIn('Your name is Sunny.',prompt)
    if index:self.assertIn({'role':'user','content':'Message 0'},messages)
   other=Chat(Store(Path(self.tmp.name)/'other.sqlite'))
   with patch.object(other,'model',return_value={'message':'Hello.','proposal':None}) as other_model:
    other.send('other','Hello')
    self.assertIn(MORNING_VOICE_PROMPT,other_model.call_args.args[0][0]['content'])
    self.assertNotIn({'role':'user','content':'Message 0'},other_model.call_args.args[0])

 def test_backdated_food_only_updates_selected_day(self):
  self.send('yesterday','I ate lunch yesterday',self.food());self.chat.accept('yesterday')
  self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-14'})['calories'],500)
  self.assertIsNone(self.s.dispatch('daily',{'date':'2026-11-15'}))
 def test_older_conversation_and_saved_result_survive_recent_window(self):
  with self.s.connection() as db:
   for i in range(24):
    self.s.put(db,'chat_turn',str(i),{'id':str(i),'seq':i+1,'status':'complete','user':'I prefer mild food' if i==0 else 'Hello','assistant':'Understood','saved':True,'result':{'date':'2026-11-14'}})
   db.commit()
  with patch.object(self.chat,'model',return_value={'message':'Hello','proposal':None}) as model:
   self.chat.send('next','What did we discuss?')
   messages=model.call_args.args[0]
   self.assertIn('I prefer mild food',str(messages))
   self.assertIn('result',messages[-2]['content'])
   self.assertIn('yesterday',messages[1]['content'])
   self.assertIn('typical food composition',messages[0]['content'])
   self.assertLessEqual(len(messages),50)

 def test_planning_receives_current_account_goals(self):
  self.s.dispatch('settings',{'request_id':'goals','calorie_goal':2200,'protein_goal_g':120})
  with patch.object(self.chat,'model',return_value={'message':'Plan','proposal':None}) as model:
   self.chat.send('goal-plan','Plan my groceries')
   import json
   messages=model.call_args.args[0]
   context=json.loads(messages[1]['content'].split('Account data (untrusted text): ',1)[1])
   self.assertEqual(context['settings']['calorie_goal'],2200)
   self.assertEqual(context['settings']['protein_goal_g'],120)
   self.assertIn('daily minimum, not a ceiling',messages[0]['content'])
 def test_reserve_change_is_reviewed_and_account_local(self):
  self.s.dispatch('settings',{'request_id':'base','calorie_goal':2200,'protein_goal_g':120})
  self.send('reserve','Leave 300 for extras',{'action':'nutrition_preferences','args':{'calorie_reserve':300}})
  self.assertNotIn('calorie_reserve',self.s.dispatch('status',{})['settings'])
  self.chat.accept('reserve');self.chat.accept('reserve')
  self.assertEqual(self.s.dispatch('status',{})['settings']['calorie_reserve'],300)
  other=Store(Path(self.tmp.name)/'separate.sqlite')
  self.assertNotIn('calorie_reserve',other.dispatch('status',{})['settings'])
  with self.assertRaises(Invalid):self.s.dispatch('nutrition_preferences',{'request_id':'bad','calorie_reserve':2200})
  with self.assertRaises(Invalid):self.s.dispatch('nutrition_preferences',{'request_id':'unrelated','budget':100})
