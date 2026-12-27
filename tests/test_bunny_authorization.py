"""Hosted connection contract, using only isolated Sunday test accounts."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

import bunny_authorization as bunny
from grocery import Store
from native_login import challenge_for, digest
from web import make_server

SITE = 'https://sunday.test'
CALLBACK = 'https://client.example.test:10443/functions/v1/assistant/sunday/callback'
FORM = 'application/x-www-form-urlencoded'


class BunnyAuthorizationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/'health.sqlite')
        with patch.dict(os.environ, SUNDAY_BUNNY_REDIRECT_URI=CALLBACK,
                        GOOGLE_CLIENT_ID='', GOOGLE_CLIENT_SECRET=''):
            self.server = make_server(self.store, '127.0.0.1', 0, SITE, 'synthetic', dev=True)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .03}, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.auth = self.server.auth
        self.session = self.auth.login({'username': 'sample', 'password': secrets.token_urlsafe(24)}, 'signup')
        self.uid = self.auth.account(self.session)['id']
        self.verifier = secrets.token_urlsafe(48)
        self.params = dict(client_id='bunny-man', redirect_uri=CALLBACK, response_type='code',
                           code_challenge=challenge_for(self.verifier), code_challenge_method='S256',
                           scope='sunday.read', state=secrets.token_urlsafe(32))

    def request(self, path, payload=None, *, session='', origin=None, expected=200, content=FORM):
        headers = {'Content-Type': content}
        if session:
            headers['Cookie'] = 'sunday-dev=' + session
        if origin:
            headers['Origin'] = origin
        if isinstance(payload, dict):
            payload = urlencode(payload)
        conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request('GET' if payload is None else 'POST', path, payload, headers)
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(response.status, expected)
            self.assertEqual(response.getheader('Cache-Control'), 'no-store')
            self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
            if expected == 303:
                location = response.getheader('Location')
                self.assertEqual(location.partition('?')[0], CALLBACK)
                self.assertEqual(response.getheader('Referrer-Policy'), 'no-referrer')
                self.assertFalse(body)
                return parse_qs(urlsplit(location).query)
            self.assertIsNone(response.getheader('Location'))
            if response.getheader('Content-Type').startswith('application/json'):
                return json.loads(body)
            return body
        finally:
            conn.close()

    def prepare(self):
        result = self.request(bunny.AUTHORIZE, dict(self.params, decision='prepare'),
                              session=self.session, origin=SITE)
        self.assertEqual(result['username'], 'sample')
        return dict(self.params, decision='approve', consent=result['consent'])

    def authorize(self):
        approval = self.prepare()
        response = self.request(bunny.AUTHORIZE, approval, session=self.session, origin=SITE, expected=303)
        self.assertEqual(set(response), {'code', 'state'})
        self.assertEqual(response['state'], [self.params['state']])
        return dict(grant_type='authorization_code', client_id='bunny-man', redirect_uri=CALLBACK,
                    code=response['code'][0], code_verifier=self.verifier)

    def manage(self, mode):
        return self.auth.bunny_access(self.session, {'account_id': self.uid, 'mode': mode})

    def test_entry_rejects_unregistered_targets_duplicates_and_downgrade(self):
        url = bunny.AUTHORIZE + '?'
        page = self.request(url + urlencode(self.params))
        self.assertIn(b'Allow read-only access', page)
        self.assertNotIn(self.params['state'].encode(), page)
        self.assertNotIn(b'sun_read_v1_', page)
        for change in [dict(redirect_uri=CALLBACK + '/'), dict(redirect_uri=CALLBACK + '?x=1'),
                       dict(redirect_uri=CALLBACK.replace(':10443', '')), dict(client_id='different'),
                       dict(response_type='token'), dict(scope='sunday.read write'), dict(code_challenge_method='plain'),
                       dict(code_challenge=''), dict(state=''), dict(client_secret='unexpected')]:
            with self.subTest(change=change):
                self.request(url + urlencode(self.params | change), expected=400)
        self.request(url + urlencode(self.params) + '&client_id=bunny-man', expected=400)
        self.assertEqual(bunny.registered_redirect(''), '')
        for bad in ['http://client.test/path', 'https://user@client.test/path',
                    'https://client.test/redirect?to=other', 'https://client.test/*']:
            with self.assertRaises(ValueError):
                bunny.registered_redirect(bad)

    def test_consent_requires_same_browser_same_account_same_request_and_explicit_post(self):
        body = dict(self.params, decision='prepare')
        self.assertEqual(self.request(bunny.AUTHORIZE, body, origin=SITE), {'signed_in': False, 'google': False})
        self.request(bunny.AUTHORIZE, body, session=self.session, expected=403)
        self.request(bunny.AUTHORIZE, body, session=self.session, origin='https://other.test', expected=403)
        approval = self.prepare()
        self.assertFalse(self.manage('status')['enabled'])
        other = self.auth.login({'username': 'second', 'password': secrets.token_urlsafe(24)}, 'signup')
        for session, change in [('', {}), (other, {}), (self.session, dict(consent='')),
                                (self.session, dict(state='other')), (self.session, dict(code_challenge='x'*43))]:
            self.request(bunny.AUTHORIZE, approval | change, session=session, origin=SITE, expected=400)
        self.request(bunny.AUTHORIZE, approval, session=self.session, origin=SITE, expected=303)
        self.request(bunny.AUTHORIZE, approval, session=self.session, origin=SITE, expected=400)
        self.assertFalse(self.manage('status')['enabled'])

    def test_deny_consumes_consent_and_does_not_revoke(self):
        key = self.manage('issue')['key']
        approval = self.prepare()
        denied = self.request(bunny.AUTHORIZE, dict(approval, decision='deny'),
                              session=self.session, origin=SITE, expected=303)
        self.assertEqual(denied, {'error': ['access_denied'], 'state': [self.params['state']]})
        self.request(bunny.AUTHORIZE, approval, session=self.session, origin=SITE, expected=400)
        self.assertIsNotNone(self.auth.bunny_store('Bearer ' + key))

    def test_exchange_rotation_pkce_and_revocation(self):
        old = self.manage('issue')['key']
        form = self.authorize()
        with self.store.connection() as db:
            row = db.execute('SELECT * FROM web_bunny_grants').fetchone()
            self.assertEqual(row['digest'], digest(form['code']))
            self.assertNotIn(self.verifier, tuple(row))
        for change in [dict(code_verifier='y'*43), dict(code_verifier=''), dict(client_id='other'),
                       dict(redirect_uri=CALLBACK+'/'), dict(code='x'*43), dict(grant_type='refresh_token'),
                       dict(account_id='owner'), dict(scope='sunday.read')]:
            self.request(bunny.TOKEN, form | change, expected=400)
        self.request(bunny.TOKEN, urlencode(form) + '&code=wrong', expected=400)
        self.request(bunny.TOKEN + '?code=bad', form, expected=400)
        self.request(bunny.TOKEN, form, content='application/json', expected=415)
        self.assertIsNotNone(self.auth.bunny_store('Bearer ' + old))
        result = self.request(bunny.TOKEN, form)
        self.assertEqual(set(result), {'access_token', 'token_type', 'scope'})
        self.assertEqual((result['scope'], result['token_type']), ('sunday.read', 'Bearer'))
        key = result['access_token']
        self.assertIsNone(self.auth.bunny_store('Bearer ' + old))
        reader = self.auth.bunny_store('Bearer ' + key)
        self.assertEqual(reader.path, self.auth.account_store(self.uid).path)
        self.assertIsNone(self.auth.agent_store(key))
        self.assertFalse(self.auth.valid(key))
        self.assertEqual(self.request(bunny.TOKEN, form, expected=400), {'error': 'invalid_grant'})
        self.assertIsNotNone(self.auth.bunny_store('Bearer ' + key))
        self.manage('revoke')
        self.assertIsNone(self.auth.bunny_store('Bearer ' + key))

    def test_expiry_revoke_rotation_and_logout_invalidate_pending_grants(self):
        def expire():
            with self.store.connection() as db:
                db.execute('UPDATE web_bunny_grants SET expires=0')
                db.commit()
        approval = self.prepare()
        expire()
        self.request(bunny.AUTHORIZE, approval, session=self.session, origin=SITE, expected=400)
        for invalidate in (expire, lambda: self.manage('revoke'), lambda: self.manage('issue'),
                           lambda: self.auth.logout(self.session)):
            form = self.authorize()
            invalidate()
            self.request(bunny.TOKEN, form, expected=400)

    def test_simultaneous_exchange_has_one_winner(self):
        form = self.authorize()
        barrier = threading.Barrier(2)
        def redeem(_):
            barrier.wait(timeout=5)
            try:
                return bunny.exchange(self.store, form, CALLBACK)['access_token']
            except ValueError:
                return None
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(redeem, range(2)))
        self.assertEqual(results.count(None), 1)
        self.assertIsNotNone(self.auth.bunny_store('Bearer ' + next(filter(bool, results))))

    def test_google_only_account_returns_to_approval_without_issuing_access(self):
        google = self.server.google
        google.client_id, google.client_secret = 'fixture', 'synthetic'
        first = self.request(bunny.AUTHORIZE, dict(self.params, decision='prepare'), origin=SITE)
        self.assertEqual(first, {'google': True, 'signed_in': False})
        def begin():
            conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
            conn.request('POST', bunny.AUTHORIZE, urlencode(dict(self.params, decision='google')),
                         {'Content-Type': FORM, 'Origin': SITE})
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            browser = response.getheader('Set-Cookie').split(';')[0]
            url = urlsplit(json.loads(response.read())['url'])
            self.assertEqual(url.hostname, 'accounts.google.com')
            conn.close()
            return parse_qs(url.query)['state'][0], browser
        def finish(state, cookie, result='code=synthetic'):
            conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
            conn.request('GET', '/auth/google/callback?state='+state+'&'+result, headers={'Cookie': cookie})
            response = conn.getresponse()
            self.assertEqual(response.status, 303)
            headers = response.headers
            response.read()
            conn.close()
            return headers
        state, browser = begin()
        self.assertEqual(finish(state, 'sunday-oauth-dev=wrong')['Location'], '/#google_error=1')
        with patch.object(google, 'exchange', return_value={'sub': 'demo', 'email': 'fixture@example.test'}):
            headers = finish(state, browser)
        self.assertEqual(headers['Location'], bunny.AUTHORIZE + '?' + urlencode(self.params))
        session = headers.get_all('Set-Cookie')[0].split(';')[0].split('=', 1)[1]
        info = self.request(bunny.AUTHORIZE, dict(self.params, decision='prepare'), origin=SITE, session=session)
        self.assertEqual(info['username'], 'fixture@example.test')
        self.assertFalse(self.auth.account(session)['has_password'])
        self.assertFalse(self.auth.bunny_access(session, {
            'mode': 'status', 'account_id': self.auth.account(session)['id']})['enabled'])
        state, browser = begin()
        self.assertEqual(finish(state, browser, 'error=access_denied')['Location'],
                         bunny.AUTHORIZE + '?' + urlencode(self.params) + '#google_error=1')
        # Normal Sunday Google sign-ins must still land on Sunday.
        url, browser = google.start()
        with patch.object(google, 'exchange', return_value={'sub': 'demo', 'email': 'fixture@example.test'}):
            ordinary = finish(parse_qs(urlsplit(url).query)['state'][0], 'sunday-oauth-dev='+browser)
        self.assertEqual(ordinary['Location'], '/')
