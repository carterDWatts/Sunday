import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from grocery import Store, Invalid
from chat import Chat

class ChatEnduranceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Store(Path(self.temp.name)/'health.sqlite');self.c=Chat(self.s,'test')
        self.s.dispatch('settings',{'request_id':'settings','chat_auto_save':True})
    def tearDown(self):self.temp.cleanup()
    def send(self,changes):
        reply={'message':'Updated the running plan.','proposal':{'action':'batch_update','args':{'changes':copy.deepcopy(changes)}}}
        with patch.object(self.c,'connection',return_value={'name':'test'}),patch.object(self.c,'model',return_value=reply) as model:
            result=self.c.send(str(uuid4()),'Set up this running plan.')
        self.context=json.loads(model.call_args.args[0][1]['content'].split(': ',1)[1]);return result
    def test_create_and_activate_in_same_proposal(self):
        result=self.send([{'action':'endurance_plan_save','args':{'ref':'running','name':'Foundation','kind':'foundation','weekdays':[0,2,4]}},
            {'action':'endurance_activate','args':{'plan_id':'$running'}}])
        self.assertTrue(result['saved']);self.assertEqual(result['result']['saved_count'],2)
        self.assertEqual(self.s.dispatch('endurance')['active']['plan']['name'],'Foundation')
        self.assertNotIn('activities',self.context['endurance'])
    def test_agent_edits_upcoming_custom_prescriptions_without_rewriting_baseline(self):
        p=self.s.dispatch('endurance_start',{'request_id':'start','expected_state_revision':0,'plan':{'expected_revision':0}})
        before=self.s.dispatch('endurance')['active']['original_schedule']
        workouts=copy.deepcopy(p['workouts']);workouts[0]['steps'][1]['seconds']=45
        result=self.send([{'action':'endurance_plan_save','args':{'id':p['id'],'workouts':workouts}}])
        self.assertTrue(result['saved']);a=self.s.dispatch('endurance')['active']
        self.assertEqual(a['plan']['workouts'][0]['steps'][1]['seconds'],45)
        self.assertEqual(a['original_schedule'],before)
    def test_invalid_plan_rolls_back_group_and_never_logs_actuals(self):
        with self.assertRaises(Invalid):self.send([{'action':'endurance_plan_save','args':{'name':'One'}},{'action':'endurance_plan_save','args':{'weekdays':[0,1]}}])
        self.assertEqual(self.s.dispatch('endurance')['plans'],[])
        self.assertEqual(self.s.dispatch('endurance')['activities'],[])
