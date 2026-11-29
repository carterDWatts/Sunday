import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from unittest.mock import patch
from grocery import Store,Invalid
from web import Auth
from google_login import GoogleLogin

class GoogleTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'health.sqlite');self.auth=Auth(self.store)
        self.g=GoogleLogin(self.auth,'https://sunday.test','client','secret')
    def tearDown(self):self.tmp.cleanup()
    def begin(self,**kw):
        url,cookie=self.g.start(**kw);q=parse_qs(urlsplit(url).query)
        self.assertEqual(q['scope'],['openid email profile']);self.assertEqual(q['code_challenge_method'],['S256'])
        return q['state'][0],cookie
    def finish(self,state,cookie,sub='subject'):
        with patch.object(self.g,'exchange',return_value={'sub':sub,'email':'person@example.com'}):return self.g.finish(state,cookie,'code')
    def test_new_user_repeat_login_and_replay(self):
        state,cookie=self.begin();token=self.finish(state,cookie)
        account=self.auth.account(token);self.assertNotEqual(account['id'],'owner')
        self.assertEqual(self.auth.user_store(token).dispatch('recipes',{}),[])
        with self.assertRaises(Invalid):self.finish(state,cookie)
        state,cookie=self.begin();self.assertEqual(self.auth.account(self.finish(state,cookie))['id'],account['id'])
    def test_browser_binding(self):
        state,cookie=self.begin()
        with self.assertRaises(Invalid):self.finish(state,'wrong')
        self.assertTrue(self.auth.valid(self.finish(state,cookie)))
    def test_setup_claim_and_link_conflict(self):
        setup=self.auth.issue('setup');state,cookie=self.begin(setup_token=setup)
        token=self.finish(state,cookie);self.assertEqual(self.auth.account(token)['id'],'owner')
        with self.assertRaises(Invalid):self.begin(setup_token=setup)
        other=self.auth.login({'username':'other','password':'long test password'},'signup')
        state,cookie=self.begin(session=other,link=True)
        with self.assertRaises(Invalid):self.finish(state,cookie)
    def test_link_preserves_existing_data(self):
        token=self.auth.login({'username':'existing','password':'long test password'},'signup')
        store=self.auth.user_store(token);store.dispatch('daily_update',{'request_id':'1','date':'2026-11-14','calories':500})
        state,cookie=self.begin(session=token,link=True);result=self.finish(state,cookie)
        self.assertEqual(self.auth.user_store(result).dispatch('daily',{'date':'2026-11-14'})['calories'],500)
    def test_no_implicit_account_linking_and_disabled(self):
        self.auth.login({'username':'person','password':'long test password'},'signup')
        state,cookie=self.begin();token=self.finish(state,cookie)
        self.assertNotEqual(self.auth.account(token)['username'],'person')
        with self.assertRaises(Invalid):GoogleLogin(self.auth,'https://sunday.test').start()
