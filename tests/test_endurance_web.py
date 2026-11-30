import unittest
from tests.test_strava_web import StravaWebTests

class EnduranceWebTests(unittest.TestCase):
    setUp=StravaWebTests.setUp
    tearDown=StravaWebTests.tearDown
    call=StravaWebTests.call
    def test_goal_preview_is_authenticated_account_local_and_read_only(self):
        payload={'plan':{'kind':'goal','goal_type':'5k','starting_point':{'mode':'new'}}}
        self.assertEqual(self.call('/api/endurance/preview',payload)[0],401)
        self.assertEqual(self.call('/api/endurance/preview',payload,self.owner,origin='https://wrong.test')[0],403)
        self.assertEqual(self.call('/api/endurance/preview',{},self.owner)[0],400)
        before=self.call('/api/endurance',token=self.other)[1]
        self.assertEqual(self.call('/api/endurance/preview',payload,self.other)[0],200)
        self.assertEqual(self.call('/api/endurance',token=self.other)[1],before)
    def test_beginner_initialization_is_explicit_account_bound_and_idempotent(self):
        self.assertTrue(self.call('/api/endurance',token=self.owner)[1]['beginner_available'])
        self.assertIsNone(self.call('/api/state',token=self.owner)[1]['endurance']['active'])
        payload={'account_id':'owner','action':'endurance_beginner','args':{'request_id':'beginner'}}
        self.assertEqual(self.call('/api/endurance/action',payload)[0],401)
        self.assertEqual(self.call('/api/endurance/action',payload,self.owner,origin='https://wrong.test')[0],403)
        self.assertEqual(self.call('/api/endurance/action',payload,self.other)[0],400)
        first=self.call('/api/endurance/action',payload,self.owner)
        self.assertEqual(first,self.call('/api/endurance/action',payload,self.owner))
        self.assertTrue(first[1]['result']['created'])
        self.assertEqual(len(self.call('/api/endurance',token=self.owner)[1]['plans']),1)
        self.assertEqual(self.call('/api/endurance',token=self.other)[1]['plans'],[])

    def test_auth_origin_and_account_binding(self):
        self.assertEqual(self.call('/api/endurance')[0],401)
        payload={'account_id':'owner','action':'endurance_plan_save','args':{'request_id':'one','expected_revision':0}}
        self.assertEqual(self.call('/api/endurance/action',payload,self.owner,origin='https://wrong.test')[0],403)
        self.assertEqual(self.call('/api/endurance/action',payload,self.other)[0],400)
        self.assertEqual(self.call('/api/endurance/action',payload,self.owner)[0],200)
        self.assertEqual(self.call('/api/endurance',token=self.other)[1]['plans'],[])
        self.assertEqual(len(self.call('/api/state',token=self.owner)[1]['endurance']['plans']),1)
    def test_retry_and_stale_revision(self):
        payload={'account_id':'owner','action':'endurance_plan_save','args':{'request_id':'one','expected_revision':0}}
        first=self.call('/api/endurance/action',payload,self.owner)
        self.assertEqual(first,self.call('/api/endurance/action',payload,self.owner))
        payload['args'].update(id=first[1]['result']['id'],request_id='two')
        self.assertEqual(self.call('/api/endurance/action',payload,self.owner)[0],400)
    def test_no_unrelated_actions_through_endpoint(self):
        payload={'account_id':'owner','action':'health_log','args':{'request_id':'bad','weight_lb':150}}
        self.assertEqual(self.call('/api/endurance/action',payload,self.owner)[0],400)
