import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import bodyspec
from chat import Chat
from grocery import Invalid, Store


ORIGIN = 'https://sunday.test'
CLIENT = {'client_id': 'fixture-client', 'client_secret': 'fixture-secret',
          'redirect_uris': [ORIGIN + bodyspec.CALLBACK]}
SCAN = {'result_id': 'fixture-scan', 'scan_date': '2026-11-14', 'location': 'Fixture',
        'composition': {'total': {'region_fat_pct': 25, 'tissue_fat_pct': 26,
                                  'total_mass': {'lb': 160}, 'fat_mass': {'lb': 40},
                                  'lean_mass': {'lb': 114}, 'bone_mass': {'lb': 6}}},
        'visceral_fat': {'vat_volume': {'cm3': 420}},
        'bone_density': {'total': {'bmd_g_cm2': 1.18}}}


class BodySpecTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name) / 'account.sqlite')
        self.other = Store(Path(temp.name) / 'other.sqlite')
        self.chat = Chat(self.store, 'fixture')
        self.addCleanup(patch.stopall)
        patch.object(bodyspec, 'client_config', return_value=CLIENT).start()
        patch.object(self.chat, 'connection', return_value={'name':'test'}).start()
        self.model = patch.object(self.chat, 'model', return_value={
            'message':'', 'proposal':None, 'bodyspec_request':'import_latest'}).start()

    def tokens(self, **values):
        with self.store.connection() as db:
            self.store.put(db, bodyspec.KIND, 'tokens', {'access':'fixture-access', 'refresh':'fixture-refresh',
                           'expires':time.time()+3600, **values})
            db.commit()

    def test_callback_is_bound_to_session_and_pkce_and_consumed_once(self):
        for native in (False, True):
            start = bodyspec.start(self.store, ORIGIN, 'session-one', native)
            authorize = bodyspec.authorize_url(ORIGIN, parse_qs(urlsplit(start).query))
            query = {k:v[0] for k,v in parse_qs(urlsplit(authorize).query).items()}
            state = query['state']
            target = bodyspec.callback_target({'code':['fixture-code'], 'state':[state]})
            self.assertEqual(urlsplit(target).scheme, 'com.carterwatts.sunday' if native else '')
            self.assertEqual(parse_qs(urlsplit(target).fragment)['bodyspec'], [state])
            with patch.object(bodyspec,'post') as post:
                with self.assertRaises(Invalid):
                    bodyspec.finish(self.other, 'session-one', state, 'fixture-code')
                with self.assertRaises(Invalid):
                    bodyspec.finish(self.store, 'session-two', state, 'fixture-code')
                post.assert_not_called()
                post.return_value = ({}, b'{"access_token":"fixture-access","refresh_token":"fixture-refresh","expires_in":300}')
                bodyspec.finish(self.store, 'session-one', state, 'fixture-code')
                url, body, headers = post.call_args.args
                self.assertEqual(url, bodyspec.AUTH+'/token')
                form = parse_qs(body.decode())
                self.assertEqual(bodyspec.challenge(form['code_verifier'][0]), query['code_challenge'])
                self.assertEqual(form['redirect_uri'], [query['redirect_uri']])
                self.assertEqual(form['resource'], [bodyspec.MCP])
                self.assertTrue(headers['Authorization'].startswith('Basic '))
                with self.assertRaises(Invalid):
                    bodyspec.finish(self.store, 'session-one', state, 'fixture-code')
                self.assertEqual(post.call_count, 1)
            self.assertTrue(bodyspec.view(self.store)['connected'])
            self.assertFalse(bodyspec.view(self.other)['connected'])
            bodyspec.disconnect(self.store)
            self.assertFalse(bodyspec.view(self.store)['connected'])

    def test_mcp_session_protocol_and_json_or_event_stream_results(self):
        def reply(url, body, headers):
            self.assertEqual(url, bodyspec.MCP)
            self.assertEqual(headers['Authorization'], 'Bearer fixture')
            message = json.loads(body)
            if message['method'] == 'initialize':
                return {'Mcp-Session-Id':'abc'}, b'{"id":1,"result":{"protocolVersion":"2025-03-26"}}'
            self.assertEqual(headers['Mcp-Session-Id'], 'abc')
            self.assertEqual(headers['MCP-Protocol-Version'], bodyspec.PROTOCOL)
            if message['method'] == 'notifications/initialized':
                return {}, b''
            self.assertEqual(message['params']['name'], 'list_scan_results')
            self.assertEqual(message['params']['arguments']['page_size'], 1)
            return self.wire
        payload = {'scans':[SCAN]}
        self.wire = ({}, json.dumps({'id':2, 'result':{'structuredContent':payload}}).encode())
        with patch.object(bodyspec,'post',side_effect=reply):
            self.assertEqual(bodyspec.list_latest('fixture'), SCAN)
            item = {'id':2,'result':{'content':[{'type':'text','text':json.dumps(payload)}]}}
            self.wire = ({'Content-Type':'text/event-stream'}, ('event: message\r\ndata: '+json.dumps(item)+'\r\n\r\n').encode())
            self.assertEqual(bodyspec.list_latest('fixture'), SCAN)

    def test_import_respects_review_and_dupes_and_daily_measurements(self):
        self.tokens()
        self.store.dispatch('health_log', {'request_id':'scale','date':SCAN['scan_date'],'weight_lb':162})
        with patch.object(bodyspec,'list_latest',return_value=SCAN):
            turn = self.chat.send('review','Import my latest scan')
            self.assertFalse(self.store.dispatch('scans',{}))
            self.assertEqual(turn['proposal']['args']['body_fat_fraction'], .25)
            first = self.chat.accept('review')
            self.chat.accept('review')
            self.assertTrue(first['saved'])
            self.assertIn('Imported',first['assistant'])
            again = self.chat.send('again','Import my latest scan again')
            self.assertIsNone(again['proposal'])
            self.assertIn('already',again['assistant'])
        saved, = self.store.dispatch('scans',{})
        self.assertEqual(saved['id'],'bodyspec:fixture-scan')
        self.assertEqual(saved['visceral_volume_cm3'], 420)
        self.assertEqual(saved['bmd_g_cm2'], 1.18)
        self.assertEqual(self.store.dispatch('daily',{'date':SCAN['scan_date']})['weight_lb'],162)
        self.assertFalse(self.other.dispatch('scans',{}))
        self.assertNotIn('fixture-refresh',str(self.model.call_args))

    def test_disconnected_empty_outage_and_expired_authorization(self):
        first = self.chat.send('unlinked', 'Can you import my new body scan?')
        self.assertTrue(first['connect_bodyspec'])
        self.tokens()
        with patch.object(bodyspec, 'list_latest', return_value=None):
            self.assertIn('no scan results', self.chat.send('empty','Import latest scan')['assistant'])
        with patch.object(bodyspec, 'list_latest', side_effect=TimeoutError()):
            self.assertIn('Try', self.chat.send('timeout','Import latest scan')['assistant'])
        self.tokens(expires=0)
        error = HTTPError('https://fixture.test',400,'Bad request',{},io.BytesIO(b'{"error":"invalid_grant"}'))
        with patch.object(bodyspec, 'post', side_effect=error):
            self.assertTrue(self.chat.send('expired','Import latest scan')['connect_bodyspec'])
        self.assertFalse(self.store.dispatch('scans',{}))
        self.assertFalse(bodyspec.view(self.store)['connected'])

    def test_auto_save_and_retry_with_rotated_token(self):
        self.store.dispatch('settings',{'request_id':'settings','chat_auto_save':True})
        self.tokens()
        unauthorized = HTTPError('https://fixture.test',401,'Unauthorized',{},None)
        with patch.object(bodyspec,'list_latest',side_effect=[unauthorized,SCAN]) as fetch, \
             patch.object(bodyspec,'post',return_value=({},b'{"access_token":"rotated","refresh_token":"new-refresh","expires_in":300}')):
            turn = self.chat.send('auto','Import my latest DXA')
            self.assertTrue(turn['saved'])
            self.assertEqual([c.args[0] for c in fetch.call_args_list],['fixture-access','rotated'])
            self.assertEqual(bodyspec.access_token(self.store),'rotated')
