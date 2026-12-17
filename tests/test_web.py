import gzip
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from grocery import Store, ROOT, Invalid
from web import Auth, make_server

class WebTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Store(str(Path(self.tmp.name)/'test.sqlite'))
        self.s.dispatch('catalogue_import',{'request_id':'catalogue','catalogue':json.loads((ROOT/'tests/fixtures/catalogue.json').read_text())})
        self.server=make_server(self.s,'127.0.0.1',0,'https://sunday.test','x'*40,
                                browser_aliases=['https://web.sunday.test'])
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.tmp.cleanup()
    def call(self,path,body=None,cookie=None,origin='https://sunday.test',bearer=None,host=None,extra_headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port)
        headers={'Origin':origin,'Content-Type':'application/json'}
        headers.update(extra_headers or {})
        if host:headers['Host']=host
        if bearer:headers['Authorization']='Bearer '+bearer
        if cookie:headers['Cookie']=cookie
        c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),headers)
        r=c.getresponse();result=(r.status,dict(r.getheaders()),r.read());c.close();return result
    def test_browser_alias_sign_in_save_and_same_origin(self):
        from web import browser_hosts
        site='https://web.sunday.test'
        host='web.sunday.test'
        owner=self.server.auth
        owner.login({'token':owner.issue('setup'),'username':'local-owner',
                     'password':'unrelated owner password'},'setup')
        user={'username':'browser-user','password':'a disposable test password'}
        self.assertEqual(self.call('/auth/signup',user,origin=site,host=host)[0],200)
        status,headers,_=self.call('/auth/login',user,origin=site,host=host)
        self.assertEqual(status,200)
        cookie=headers['Set-Cookie'].split(';')[0]
        self.assertNotIn('Domain=',headers['Set-Cookie'])
        save={'action':'settings','args':{'request_id':'alias-save','theme':'evil-winter'}}
        self.assertEqual(self.call('/api/action',save,cookie,origin=site,host=host)[0],200)
        self.assertEqual(json.loads(self.call('/api/state',cookie=cookie,host=host)[2])['settings']['theme'],'evil-winter')
        self.assertEqual(self.call('/api/action',save,cookie,origin=site,host='sunday.test')[0],403)
        self.assertEqual(self.call('/api/action',save,cookie,host=host)[0],403)
        self.assertEqual(self.call('/api/action',save,cookie,origin=site,host='unknown.test')[0],403)
        self.assertEqual(self.call('/api/action',save,cookie,origin='null',host=host)[0],403)
        self.assertEqual(self.call('/api/state',host=host)[0],401)
        self.assertEqual(self.call('/auth/logout',{},cookie,origin=site,host=host)[0],200)
        self.assertEqual(self.call('/api/state',cookie=cookie,host=host)[0],401)
        for invalid in ('http://web.sunday.test','https://*.sunday.test','https://web.sunday.test/path',
                        'https://user@web.sunday.test','https://web.sunday.test?query'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                browser_hosts('https://sunday.test',[invalid])

    def test_watch_reads_current_totals_and_effective_targets_until_signout(self):
        auth = self.server.auth
        token = auth.login({'token': auth.issue('pair')}, 'pair')
        cookie = '__Host-sunday=' + token
        self.assertEqual(self.call('/api/watch/access', {'account_id': 'other'}, cookie)[0], 400)
        status, _, payload = self.call('/api/watch/access', {'account_id': 'owner'}, cookie)
        self.assertEqual(status, 200)
        key = json.loads(payload)['key']
        def face():
            status, _, data = self.call('/api/watch/nutrition', bearer=key)
            self.assertEqual(status, 200)
            return json.loads(data)
        day = face()['day']
        self.s.dispatch('settings', {'request_id': 'watch-face-0', 'calorie_goal': 2000, 'protein_goal_g': 100})
        self.s.dispatch('nutrition_target_plan', {'request_id': 'watch-face-1', 'days': [{'date': day, 'calorie_goal': 1725}]})
        self.s.dispatch('daily_update', {'request_id': 'watch-face-2', 'date': day, 'calories': 1234, 'protein_g': 83.4})
        current = face()
        self.assertEqual(set(current), {'account','day','timeZone','calories','protein','calorieGoal','proteinGoal','dark'})
        self.assertEqual([current[k] for k in ('calories','protein','calorieGoal','proteinGoal')], [1234,83.4,1725,100])
        self.s.dispatch('daily_update', {'request_id': 'watch-face-3', 'date': day, 'calories': 1320})
        self.assertEqual(face()['calories'], 1320)
        self.assertEqual(self.call('/api/state', bearer=key)[0], 401)
        self.assertEqual(self.call('/api/watch/nutrition', bearer=token)[0], 401)
        self.assertEqual(self.call('/auth/logout', {}, cookie)[0], 200)
        self.assertEqual(self.call('/api/watch/nutrition', bearer=key)[0], 401)

    def test_auth_boundary_and_single_use_setup(self):
        self.assertEqual(self.call('/api/state')[0],401)
        self.assertEqual(self.call('/api/voice/speech',{'turn_id':'private'})[0],401)
        token=self.server.auth.issue('setup')
        body={'token':token,'password':'my-long-test-password'}
        self.assertEqual(self.call('/auth/setup',body,origin='https://evil.test')[0],403)
        status,headers,_=self.call('/auth/setup',body)
        self.assertEqual(status,200);cookie=headers['Set-Cookie']
        self.assertIn('Secure',cookie);self.assertIn('HttpOnly',cookie)
        self.assertEqual(self.call('/auth/setup',body)[0],400)
        self.assertEqual(self.call('/api/state',cookie=cookie)[0],200)
        self.assertEqual(self.call('/runtime/health.sqlite',cookie=cookie)[0],404)
        self.assertEqual(self.call('/api/voice/speech',{'turn_id':'missing'},cookie,origin='https://evil.test')[0],403)
        self.assertEqual(self.call('/api/voice/speech',{'turn_id':'missing'},cookie)[0],400)
        self.assertEqual(self.call('/api/action',{'action':'export'},cookie)[0],400)
        self.assertEqual(self.call('/auth/logout',{},cookie)[0],200)
        self.assertEqual(self.call('/api/state',cookie=cookie)[0],401)
    def test_pair_link_and_password_login(self):
        a=self.server.auth
        token=a.issue('pair');session=a.login({'token':token},'pair');self.assertTrue(a.valid(session))
        with self.assertRaises(Invalid):a.login({'token':token},'pair')
        token=a.issue('setup');a.login({'token':token,'password':'test long password'},'setup')
        self.assertTrue(a.valid(a.login({'password':'test long password'},'login')))
        with self.assertRaises(Invalid):a.login({'password':'wrong'},'login')
    def test_reset_uses_existing_account_and_signs_out_its_other_sessions(self):
        a=self.server.auth
        owner=a.login({'token':a.issue('setup'),'username':'original','password':'original password'},'setup')
        other=a.login({'username':'second','password':'another old password'},'signup')
        cookie='__Host-sunday='+owner
        watch=a.watch_access(owner,'owner')['key']
        old_pair=a.issue('pair')
        def issue(body,session=cookie):
            return self.call('/api/account/reset-code',body,session)
        self.assertEqual(issue({'account_id':'owner'},None)[0],401)
        self.assertEqual(issue({'account_id':a.account(other)['id']})[0],400)
        self.assertEqual(self.call('/api/account/reset-code',{'account_id':'owner'},cookie,origin='https://other.test')[0],403)
        _,_,raw=issue({'account_id':'owner'})
        first=json.loads(raw)['code']
        _,_,raw=issue({'account_id':'owner'})
        current=json.loads(raw)
        self.assertEqual(current['username'],'original')
        self.assertNotEqual(first,current['code'])
        params={'username':'original','password':'new private password','code':current['code'].lower().replace('-',' ')}
        for bad in [{'password':'too short'},{'code':first},{'username':'second'},{'username':'missing'}]:
            self.assertEqual(self.call('/auth/reset',{**params,**bad})[0],400)
        self.assertTrue(a.valid(owner))
        status,headers,_=self.call('/auth/reset',params)
        self.assertEqual(status,200)
        fresh=headers['Set-Cookie'].split(';')[0]
        status,_,raw=self.call('/api/state',cookie=fresh)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)['account']['id'],'owner')
        self.assertTrue(json.loads(raw)['recipes'])
        self.assertFalse(a.valid(owner))
        self.assertIsNone(a.watch_account(watch))
        self.assertTrue(a.valid(other))
        self.assertEqual(self.call('/auth/pair',{'token':old_pair})[0],400)
        self.assertEqual(self.call('/auth/reset',params)[0],400)
        self.assertEqual(self.call('/auth/login',{'username':'original','password':'original password'})[0],400)
        self.assertEqual(self.call('/auth/login',params)[0],200)

    def test_admin_reset_code_expires_and_can_recover_non_owner(self):
        a=self.server.auth
        session=a.login({'username':'traveler','password':'previous trusted password'},'signup')
        account=a.account(session)['id']
        recovery=a.reset_code(username='TRAVELER')
        with self.s.connection() as db:
            db.execute("UPDATE web_links SET expires=0 WHERE scope='reset' AND user_id=?",(account,))
            db.commit()
        params={'username':'traveler','password':'replacement password','code':recovery['code']}
        self.assertEqual(self.call('/auth/reset',params)[0],400)
        self.assertTrue(a.valid(session))
        params['code']=a.reset_code(username='traveler')['code']
        status,headers,_=self.call('/auth/reset',params)
        self.assertEqual(status,200)
        self.assertEqual(a.account(headers['Set-Cookie'].split(';')[0].split('=',1)[1])['id'],account)

    def test_plan_approval_and_revision(self):
        def write(act,**args):return self.s.dispatch(act,{'request_id':str(args)+act,**args})
        r=write('run_save',run_id='test',meals=[{'recipe_id':'1','servings':2}])
        r=write('run_approve',run_id='test',expected_revision=r['revision'])
        self.assertEqual(r['status'],'planning');self.assertTrue(r['plan_approved'])
        with self.assertRaises(Invalid):write('run_save',run_id='test',expected_revision=1,step=1)
        r=write('run_save',run_id='test',expected_revision=r['revision'],meals=[{'recipe_id':'7','servings':1}])
        self.assertNotIn('plan_approved',r)
    def test_static_assets(self):
        for path in ['/','/app.js','/style.css','/sw.js','/manifest.webmanifest','/apple-touch-icon.png']:
            self.assertEqual(self.call(path)[0],200,path)

    def test_chat_connection_and_private_history_revalidation(self):
        from unittest.mock import patch
        from chat import Chat
        auth=self.server.auth
        owner='__Host-sunday='+auth.login({'token':auth.issue('pair')},'pair')
        other='__Host-sunday='+auth.login({'username':'second-user','password':'another-long-password'},'signup')
        turn={'id':'a','seq':1,'user':'Question','assistant':'Text. '*500,'status':'complete'}
        with self.s.connection() as db:
            self.s.put(db,'chat_turn','a',turn)
            db.commit()
        with patch.object(Chat,'connection',lambda chat: {'name':'Test'} if chat.account_id=='owner' else None):
            self.assertTrue(json.loads(self.call('/api/state',cookie=owner)[2])['chat_enabled'])
            self.assertFalse(json.loads(self.call('/api/state',cookie=other)[2])['chat_enabled'])
            _,headers,plain=self.call('/api/chat',cookie=owner,extra_headers={'Accept-Encoding':'gzip;q=0'})
            self.assertNotIn('Content-Encoding',headers)
            _,compressed,body=self.call('/api/chat',cookie=owner,extra_headers={'Accept-Encoding':'br, gzip'})
            self.assertEqual(compressed['Content-Encoding'],'gzip')
            self.assertEqual(compressed['Vary'],'Accept-Encoding')
            self.assertEqual(gzip.decompress(body),plain)
            self.assertLess(len(body),len(plain))
            check={'If-None-Match':compressed['ETag']}
            status,headers,body=self.call('/api/chat',cookie=owner,extra_headers=check)
            self.assertEqual((status,body),(304,b''))
            self.assertEqual(headers['Cache-Control'],'no-store')
            self.assertEqual(self.call('/api/chat',extra_headers=check)[0],401)
            status,_,body=self.call('/api/chat',cookie=other,extra_headers=check)
            self.assertEqual(status,200)
            self.assertEqual(json.loads(body)['turns'],[])
            with self.s.connection() as db:
                self.s.put(db,'chat_turn','a',{**turn,'assistant':'Updated answer'})
                db.commit()
            status,headers,body=self.call('/api/chat',cookie=owner,extra_headers=check)
            self.assertEqual(status,200)
            self.assertNotEqual(headers['ETag'],compressed['ETag'])
            self.assertEqual(json.loads(body)['turns'][0]['assistant'],'Updated answer')
            self.assertEqual(self.call('/api/chat/cancel',{'account_id':'owner','request_id':'a'},other)[0],400)

    def test_accounts_are_isolated_even_when_ids_collide(self):
        a=self.server.auth
        owner=a.login({'token':a.issue('pair')},'pair')
        new=a.login({'username':'second-user','password':'another-long-password'},'signup')
        cookie='__Host-sunday='+new
        status,_,raw=self.call('/api/state',cookie=cookie)
        self.assertEqual(status,200);state=json.loads(raw)
        for name in ('recipes','inventory','daily','nutrition','workouts','scans','runs','events'):
            self.assertEqual(state[name],[],name)
        code,_,history=self.call('/api/chat',cookie=cookie)
        self.assertEqual(code,200)
        self.assertEqual(json.loads(history)['account_id'],state['account']['id'])
        self.assertEqual(self.call('/api/chat')[0],401)
        status,_,raw=self.call('/api/chat/send',{'account_id':a.account(owner)['id'],'request_id':'watch-food','message':'an apple','chat_context':{'kind':'food_log'}},cookie)
        self.assertEqual(status,400)
        self.assertIn('Account changed',json.loads(raw)['error'])
        other=a.user_store(new)
        other.dispatch('daily_update',{'request_id':'same','date':'2026-11-14','calories':42})
        self.s.dispatch('daily_update',{'request_id':'same','date':'2026-11-14','calories':950})
        self.assertEqual(other.dispatch('daily',{'date':'2026-11-14'})['calories'],42)
        self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-14'})['calories'],950)
        self.assertEqual(other.dispatch('status',{})['books'],{})
        key=a.issue_agent_key(new)
        self.assertEqual(a.agent_store(key).path,other.path)
        self.assertNotEqual(a.agent_store(key).path,a.user_store(owner).path)
        a.issue_agent_key(new);self.assertIsNone(a.agent_store(key))
        self.assertEqual(self.call('/api/action',{'action':'daily','args':{'date':'2026-11-14','user_id':'owner'}},cookie)[0],200)
        _,_,raw=self.call('/api/action',{'action':'daily','args':{'date':'2026-11-14','user_id':'owner'}},cookie)
        self.assertEqual(json.loads(raw)['result']['calories'],42)

    def test_new_account_can_create_own_recipe(self):
        a=self.server.auth
        token=a.login({'username':'cook','password':'test long password'},'signup')
        s=a.user_store(token)
        recipe=s.dispatch('recipe_save',{'request_id':'recipe1','recipe_id':'1','name':'Eggs','calories':140,'protein':12,'ingredients':[{'name':'Egg','quantity':2,'unit':'each','state':'raw'}]})
        self.assertEqual(recipe['name'],'Eggs')
        self.assertNotEqual(self.s.dispatch('recipes',{'recipe_id':'1'})['name'],'Eggs')
        s.dispatch('meal',{'request_id':'meal1','event_id':'1','recipe_id':'1'})
        self.assertEqual(s.dispatch('daily',{})[-1]['calories'],140)
        self.assertEqual(len(self.s.dispatch('nutrition',{})),0)

    def test_private_photo_upload_and_retrieval(self):
        import base64
        a=self.server.auth
        owner='__Host-sunday='+a.login({'token':a.issue('pair')},'pair')
        other='__Host-sunday='+a.login({'username':'photo-user','password':'another-long-password'},'signup')
        raw=b'\x89PNG\r\n\x1a\nexample'
        value={'mime':'image/png','data':base64.b64encode(raw).decode()}
        self.assertEqual(self.call('/api/chat/upload',value)[0],401)
        self.assertEqual(self.call('/api/chat/upload',value,owner,origin='https://evil.test')[0],403)
        status,_,body=self.call('/api/chat/upload',value,owner);self.assertEqual(status,200)
        url='/api/chat/attachment?id='+json.loads(body)['id']
        self.assertEqual(self.call(url,cookie=owner)[2],raw)
        self.assertEqual(self.call(url,cookie=other)[0],404)
        self.assertEqual(self.call(url)[0],401)
