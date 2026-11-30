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
    @patch.object(Store,'current_day',lambda *args:'2026-11-02')
    def test_agent_personalizes_default_and_keeps_prior_runs_and_snapshots(self):
        from chat_endurance import context, PROMPT
        self.s.dispatch('endurance_beginner',{'request_id':'beginner'})
        original=self.s.dispatch('endurance')['active']
        self.s.dispatch('endurance_run_save',{'request_id':'record','date':original['schedule'][0]['date'],
            'distance_m':2000,'moving_seconds':1800})
        attempt=self.s.dispatch('endurance')['active']['attempts'][0]
        self.s.dispatch('endurance_feedback',{'request_id':'review','id':attempt['id'],
            'expected_revision':attempt['revision'],'completion':'completed'})
        history=self.s.dispatch('endurance')['activities']
        self.assertTrue(context(self.s)['setup']['using_beginner_default'])
        self.assertIn('RUNNING SETUP HAPPENS IN THIS CONVERSATION',PROMPT)
        result=self.send([{'action':'endurance_start','args':{'plan':{'kind':'goal','goal_type':'10k',
            'distance_units':'imperial','starting_point':{'mode':'distance','distance_m':3218.688},'weekdays':[1,3,5]}}}])
        self.assertTrue(result['saved'])
        view=self.s.dispatch('endurance')
        self.assertEqual(view['active']['plan']['name'],'10K')
        self.assertEqual(view['active']['plan']['weekdays'],[1,3,5])
        self.assertEqual(len(view['plans']),2)
        self.assertEqual(view['activities'],history)
        self.assertFalse(context(self.s)['setup']['using_beginner_default'])
        with self.s.connection() as db:
            previous=self.s.get(db,'endurance_enrollment',original['id'])
        self.assertEqual(previous['original_schedule'],original['original_schedule'])
        # Further schedule edits stay on the new enrollment, preserving its baseline.
        active=view['active']
        self.send([{'action':'endurance_plan_save','args':{'id':active['plan_id'],'weekdays':[0,2,4]}}])
        changed=self.s.dispatch('endurance')['active']
        self.assertEqual(changed['id'],active['id'])
        self.assertEqual(changed['original_schedule'],active['original_schedule'])
        self.assertEqual(changed['plan']['weekdays'],[0,2,4])

    def test_agent_selects_requested_start_paused_and_receives_planning_knowledge(self):
        from chat_endurance import context, PROMPT
        self.s.dispatch('endurance_beginner',{'request_id':'default'})
        original=context(self.s)['active']
        result=self.send([{'action':'endurance_start','args':{'paused':True,'plan':{
            'kind':'goal','name':'One-mile foundation','goal_type':'5k','weekdays':[0,2,4],
            'starting_point':{'mode':'practice','distance_m':1609.344}}}}])
        self.assertTrue(result['saved'])
        view=context(self.s);a=view['active']
        self.assertTrue(a['paused']);self.assertNotEqual(a['id'],original['id'])
        self.assertEqual(a['schedule'],[])
        self.assertEqual([w['steps'][1]['distance_m'] for w in a['plan']['workouts'][:3]],[1609.344]*3)
        self.assertEqual(view['planning_summary']['status'],'paused')
        self.assertEqual(view['planning_summary']['selected_plan_id'],a['plan_id'])
        self.assertEqual(view['planning_summary']['saved_only'][0]['id'],original['plan_id'])
        self.assertEqual(view['planning_summary']['progression']['required_runs'],3)
        self.assertIn('endurance_plan_save only saves a library program',PROMPT)
        self.assertIn('NHS Couch to 5K',PROMPT)
        self.assertIn('not proof that they can already run it',PROMPT)

    def test_agent_receives_learned_pace_and_can_correct_run_feedback(self):
        from chat_endurance import context
        run=self.s.dispatch('endurance_run_save',{'request_id':'pace-run','distance_m':3218.688,'moving_seconds':1200,'continuous':True,'intensity':'easy'})
        snapshot=context(self.s)
        self.assertAlmostEqual(snapshot['pace_profiles']['easy']['seconds_per_m']*1609.344,600)
        result=self.send([{'action':'endurance_run_review','args':{'id':run['id'],'continuous':False,'intensity':'easy'}}])
        self.assertTrue(result['saved'])
        self.assertEqual(self.s.dispatch('endurance')['pace_profiles'],{})
    def test_agent_can_create_personal_goal_and_access_starting_evidence(self):
        from chat_endurance import context
        self.s.dispatch('endurance_run_save',{'request_id':'start-evidence','distance_m':3218.688,'moving_seconds':1200,'continuous':True,'intensity':'easy'})
        self.assertTrue(context(self.s)['starting_suggestion']['confirmed_run_only'])
        result=self.send([{'action':'endurance_start','args':{'plan':{'kind':'goal','goal_type':'10k','distance_units':'imperial','starting_point':{'mode':'distance','distance_m':3218.688}}}}])
        self.assertTrue(result['saved'])
        active=context(self.s)['active']
        self.assertEqual(active['plan']['target_distance_m'],10000)
        self.assertEqual(active['plan']['training_stage'],'distance')
        self.assertFalse(active['needs_distance'])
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
        self.assertEqual(self.context['endurance']['activities'],[])
    def test_agent_edits_upcoming_custom_prescriptions_without_rewriting_baseline(self):
        p=self.s.dispatch('endurance_start',{'request_id':'start','expected_state_revision':0,'plan':{'expected_revision':0}})
        before=self.s.dispatch('endurance')['active']['original_schedule']
        workouts=copy.deepcopy(p['workouts']);workouts[0]['steps'][1]['seconds']=45
        result=self.send([{'action':'endurance_plan_save','args':{'id':p['id'],'workouts':workouts}}])
        self.assertTrue(result['saved']);a=self.s.dispatch('endurance')['active']
        self.assertEqual(a['plan']['workouts'][0]['steps'][1]['seconds'],45)
        self.assertEqual(a['original_schedule'],before)
    def test_chat_can_access_imported_run_and_pending_review_without_private_credentials(self):
        import time
        from datetime import date
        with self.s.connection() as db:today=self.s.current_day(db)
        weekday=date.fromisoformat(today).weekday()
        self.s.dispatch('endurance_start',{'request_id':'start','expected_state_revision':0,'plan':{'expected_revision':0,'weekdays':sorted([weekday,(weekday+2)%7,(weekday+4)%7])}})
        from endurance import reconcile
        with self.s.connection() as db:
            self.s.put(db,'endurance_activity','strava:7',{'id':'strava:7','source':'strava','name':'Run','date':today,'distance_m':2500,'moving_seconds':1800,'fetched_at':time.time(),'access_token':'must-never-enter-context','map':'private route'})
            reconcile(self.s,db);db.commit()
        row=self.s.dispatch('endurance')['active']['attempts'][0]
        result=self.send([{'action':'endurance_feedback','args':{'id':row['id'],'completion':'completed','difficulty':3}}])
        self.assertTrue(result['saved'])
        self.assertEqual(self.context['endurance']['activities'][0]['distance_m'],2500)
        self.assertIsNone(self.context['endurance']['active']['attempts'][0]['completion'])
        self.assertNotIn('access_token',json.dumps(self.context['endurance']))
        self.assertNotIn('private route',json.dumps(self.context['endurance']))
        self.assertEqual(self.s.dispatch('endurance')['active']['cursor'],1)
    def test_invalid_plan_rolls_back_group_and_never_logs_actuals(self):
        with self.assertRaises(Invalid):self.send([{'action':'endurance_plan_save','args':{'name':'One'}},{'action':'endurance_plan_save','args':{'weekdays':[0,1]}}])
        self.assertEqual(self.s.dispatch('endurance')['plans'],[])
        self.assertEqual(self.s.dispatch('endurance')['activities'],[])
