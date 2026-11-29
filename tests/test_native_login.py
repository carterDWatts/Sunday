import json
import tempfile
import threading
import http.client
import unittest
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from grocery import Store, Invalid
from native_login import NativeLogin, challenge_for, digest
from web import Auth, make_server


class NativeLoginTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name)/'health.sqlite')
        self.auth = Auth(self.store)
        self.native = NativeLogin(self.auth)
        self.session = self.auth.login({'token':self.auth.issue('pair')}, 'pair')
        self.verifier = 'v'*43
        self.state = 's'*43
    def tearDown(self):
        self.tmp.cleanup()
    def flow(self):
        return self.native.start(challenge_for(self.verifier), self.state)
    def code(self, flow=None, session=None):
        url = self.native.finish(flow or self.flow(), session or self.session)
        self.assertEqual(urlsplit(url).scheme, 'com.carterwatts.sunday')
        q = parse_qs(urlsplit(url).query)
        self.assertEqual(q['state'], [self.state])
        self.assertNotIn(self.session, url)
        return q['code'][0]
    def test_one_use_pkce_and_same_account(self):
        flow = self.flow()
        self.assertTrue(self.native.pending(flow))
        code = self.code(flow)
        self.assertFalse(self.native.pending(flow))
        with self.assertRaises(Invalid): self.native.finish(flow, self.session)
        with self.assertRaises(Invalid): self.native.exchange(code, 'x'*43)
        new = self.native.exchange(code, self.verifier)
        self.assertNotEqual(new, self.session)
        self.assertEqual(self.auth.account(new)['id'], 'owner')
        with self.assertRaises(Invalid): self.native.exchange(code, self.verifier)
    def test_not_signed_in_and_expiry(self):
        flow = self.flow()
        with self.assertRaises(Invalid): self.native.finish(flow, '')
        with self.store.connection() as db:
            db.execute('UPDATE native_login_flows SET expires=0');db.commit()
        self.assertFalse(self.native.pending(flow))
        with self.assertRaises(Invalid): self.native.finish(flow, self.session)
        code = self.code()
        with self.store.connection() as db:
            db.execute('UPDATE native_login_codes SET expires=0');db.commit()
        with self.assertRaises(Invalid): self.native.exchange(code, self.verifier)
    def test_logout_invalidates_unredeemed_code(self):
        code = self.code()
        self.auth.logout(self.session)
        with self.assertRaises(Invalid): self.native.exchange(code, self.verifier)
    def test_other_account_stays_isolated(self):
        other = self.auth.login({'username':'other','password':'a long password'}, 'signup')
        code = self.code(session=other)
        new = self.native.exchange(code, self.verifier)
        self.assertEqual(self.auth.account(new), self.auth.account(other))
        self.assertNotEqual(self.auth.user_store(new).path, self.store.path)
    def test_bad_inputs(self):
        for challenge in ['', None, 'a'*44, 'https://evil.test']:
            with self.assertRaises(Invalid): self.native.start(challenge, self.state)
        for state in ['', 'bad&redirect=evil', None]:
            with self.assertRaises(Invalid): self.native.start(challenge_for(self.verifier), state)
        for verifier in ['', None, 'a'*129, 'a'*42]:
            with self.assertRaises(Invalid): self.native.exchange('c'*43, verifier)
    def test_http_handoff_and_origin_boundary(self):
        server=make_server(self.store,'127.0.0.1',0,'https://sunday.test','x'*40)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def call(path,body=None,cookie='',origin='https://sunday.test'):
            connection=http.client.HTTPConnection('127.0.0.1',server.server_port)
            connection.request('GET' if body is None else 'POST',path,body=None if body is None else json.dumps(body),headers={'Cookie':cookie,'Origin':origin,'Content-Type':'application/json'})
            response=connection.getresponse();result=response.status,dict(response.getheaders()),response.read();connection.close();return result
        try:
            status,headers,_=call('/auth/native/start?challenge='+challenge_for(self.verifier)+'&state='+self.state)
            self.assertEqual(status,303)
            cookie=headers['Set-Cookie'].split(';')[0]
            self.assertIn('HttpOnly',headers['Set-Cookie'])
            self.assertTrue(json.loads(call('/auth/options',cookie=cookie)[2])['native_login'])
            status,headers,_=call('/auth/native/finish',cookie=cookie+'; __Host-sunday='+self.session)
            self.assertEqual(status,303)
            code=parse_qs(urlsplit(headers['Location']).query)['code'][0]
            body={'code':code,'verifier':self.verifier}
            self.assertEqual(call('/auth/native/exchange',body,origin='https://evil.test')[0],403)
            status,headers,_=call('/auth/native/exchange',body)
            self.assertEqual(status,200)
            self.assertIn('__Host-sunday=',headers['Set-Cookie'])
            self.assertIn('HttpOnly',headers['Set-Cookie'])
            self.assertEqual(call('/auth/native/exchange',body)[0],400)
        finally: server.shutdown();server.server_close()
