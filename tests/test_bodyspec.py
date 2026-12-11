import base64
import copy
import os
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
from bodyspec import api_result as real_api_result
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


# Artificial scan, including an unknown field and values that are easy to lose when normalizing.
SCAN['composition']['left_leg'] = {'lean_mass': {'kg': 7.12345, 'lb': 15.7045}, 'region_fat_pct': 0}
SCAN['percentiles'] = {'comparison_note': None}
API = {name: {'result_id': SCAN['result_id'], 'section_name': name}
       for name in ('result', *bodyspec.SECTIONS)}
API['result']['sections'] = list(bodyspec.SECTIONS)
API['rmr']['estimates'] = [{'formula': 'fixture A', 'kcal_per_day': 1420}, {'formula': 'fixture B', 'kcal_per_day': 1490}]
API['bone-density']['regions'] = {'left_leg': {'age_sex_z_percentile': 61, 'peak_sex_t_percentile': 47}}
API['percentiles']['metrics'] = {'lean': {'percentile': 51, 'bands': [{'min_value': 2.12345}]}}
API['scan-info']['patient_intake'] = {'height_cm': 170, 'future_field': [0, None, False]}


def api_fixture(token, result_id, section):
    assert result_id == SCAN['result_id']
    return copy.deepcopy(API[section])


SUPPLEMENT = """Intake Height    Intake Weight    Measured Date
65.0 in.         160.0 lbs.       11/14/2026

SUPPLEMENTAL RESULTS
Resting Metabolic Rate     Android (A)     Gynoid (G)     A/G Ratio
  1,523 cal/day              12.4%            16.0%          0.78
VAT                               BONE REPORT
              Region        BMD    T-Score     Z-Score
              Head          2.010   -           -
              Total         1.180   -0.8        0.0
MUSCLE BALANCE REPORT
"""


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
        self.api = patch.object(bodyspec, 'api_result', side_effect=api_fixture).start()
        self.model = patch.object(self.chat, 'model', return_value={
            'message':'', 'proposal':None, 'bodyspec_request':'import_latest'}).start()

    def tokens(self, **values):
        with self.store.connection() as db:
            self.store.put(db, bodyspec.KIND, 'tokens', {'access':'fixture-access', 'refresh':'fixture-refresh',
                           'expires':time.time()+3600, **values})
            db.commit()

    def test_web_registration_preserves_original_and_legacy_refresh_tokens(self):
        alias='https://web.sunday.test'
        callback=alias+bodyspec.CALLBACK
        alt={'client_id':'web-client','client_secret':'web-secret','redirect_uris':[callback]}
        path=Path(self.store.path).with_name('web-client.json')
        path.write_text(json.dumps(alt))
        def credentials(headers):
            return base64.b64decode(headers['Authorization'].split()[1]).decode().split(':')[0]
        with patch.dict(os.environ,{'SUNDAY_BODYSPEC_WEB_CONFIG_FILE':str(path)}), patch.object(bodyspec,'post') as post:
            post.return_value=({},b'{"access_token":"fixture","refresh_token":"refresh","expires_in":300}')
            start=bodyspec.start(self.store,alias,'session',False)
            authorize=bodyspec.authorize_url(alias,parse_qs(urlsplit(start).query))
            query=parse_qs(urlsplit(authorize).query)
            self.assertEqual(query['redirect_uri'],[callback])
            self.assertEqual(query['client_id'],['web-client'])
            bodyspec.finish(self.store,'session',query['state'][0],'example-code')
            self.assertEqual(credentials(post.call_args.args[2]),'web-client')
            with self.store.connection() as db:
                tokens=self.store.get(db,bodyspec.KIND,'tokens')
            for old,expected in ((tokens,'web-client'),({},CLIENT['client_id'])):
                updated=bodyspec.exchange({'grant_type':'refresh_token','refresh_token':'fixture'},old)
                self.assertEqual(credentials(post.call_args.args[2]),expected)
                self.assertEqual(updated.get('client_redirect'),old.get('client_redirect'))
            with self.assertRaises(Invalid):
                bodyspec.start(self.store,'https://unknown.test','session',False)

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
            self.assertEqual(message['params']['arguments']['details'], 'all')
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

    def test_full_source_round_trip_and_conversational_lookup(self):
        self.tokens()
        with patch.object(bodyspec, 'list_latest', return_value=SCAN):
            turn = self.chat.send('review-all', 'Import my latest DXA')
            self.assertNotIn('future_field', json.dumps(turn))
            self.assertFalse(self.store.dispatch('scans', {'include_source': True}))
            self.chat.accept(turn['id'])
        saved, = self.store.dispatch('scans', {'include_source': True})
        self.assertEqual(saved['source'], {'mcp': SCAN, 'api': API, 'unavailable': []})
        self.assertFalse(self.other.dispatch('scans', {'include_source': True}))
        self.assertEqual(self.store.dispatch('export', {})['body_scans'], [saved])
        self.assertNotIn('source', self.store.dispatch('scans', {})[0])
        self.model.side_effect = [
            {'message': '', 'bodyspec_request': 'read_saved', 'scan_ids': [saved['id']]},
            {'message': 'Your left leg had 7.12345 kg of lean mass.'}]
        self.chat.send('detail', 'What was my left leg lean mass?')
        calls = self.model.call_args_list
        self.assertNotIn('7.12345', str(calls[-2]))
        retrieved = calls[-1].args[0][-1]['content']
        self.assertIn('7.12345', retrieved)
        self.assertIn('peak_sex_t_percentile', retrieved)
        self.assertNotIn('fixture-access', retrieved)

    def test_legacy_scan_enrichment_and_refresh_preserve_corrections(self):
        self.tokens()
        fields = bodyspec.scan_fields(SCAN)
        self.store.dispatch('scan_save', {**fields, 'request_id': 'legacy', 'notes': 'User note',
                                         'total_mass_lb': 161, 'bmd_g_cm2': None})
        with patch.object(bodyspec, 'list_latest', return_value=SCAN):
            self.chat.send('upgrade', 'Import my scan')
            self.chat.accept('upgrade')
        updated = copy.deepcopy(SCAN)
        updated['composition']['total']['lean_mass']['lb'] += 1
        updated['composition']['total']['total_mass']['lb'] += 2
        with patch.object(bodyspec, 'list_latest', return_value=updated):
            self.chat.send('refresh', 'Refresh the import')
            self.chat.accept('refresh')
        only, = self.store.dispatch('scans', {'include_source': True})
        self.assertEqual(only['source']['mcp'], updated)
        self.assertEqual((only['total_mass_lb'], only['lean_mass_lb'], only['bmd_g_cm2'], only['notes']),
                         (161, 115, 1.18, 'User note'))

    def test_named_report_reference_keeps_legacy_id_and_attached_report(self):
        self.tokens()
        old_id = 'original-import'
        fields = {'id': old_id, 'day': SCAN['scan_date'], 'report_reference': SCAN['result_id'], 'notes':'legacy note'}
        self.store.dispatch('scan_save', {**fields, 'request_id':'legacy'})
        self.store.dispatch('scan_save', {'id':'other-scan','day':fields['day'],'request_id':'other'})
        reports = [{'attachment_id':'pdf-fixture', 'pages':['Original report text']}]
        with self.store.connection() as db:
            self.store.put(db, bodyspec.SCAN_SOURCE, old_id, {'mcp':SCAN,'api':{},'unavailable':['result'],'reports':reports})
            db.commit()
        with patch.object(bodyspec,'list_latest',return_value=SCAN):
            self.chat.send('enrich', 'Import the full scan')
            self.chat.accept('enrich')
            self.assertIsNone(self.chat.send('again', 'Import the scan again')['proposal'])
        rows = {row['id']:row for row in self.store.dispatch('scans',{'include_source':True})}
        self.assertEqual(set(rows), {old_id, 'other-scan'})
        self.assertIsNone(rows['other-scan']['source'])
        self.assertEqual(rows[old_id]['source']['reports'], reports)
        self.assertEqual(rows[old_id]['source']['api'], API)
        self.assertEqual(rows[old_id]['notes'], fields['notes'])
        self.assertEqual(rows[old_id]['report_reference'], fields['report_reference'])

    def test_ambiguous_report_reference_never_merges_two_saved_scans(self):
        for sid in ('one', 'two'):
            self.store.dispatch('scan_save', {'id':sid, 'day':SCAN['scan_date'],
                                'report_reference':SCAN['result_id'], 'request_id':sid})
        with self.store.connection() as db, self.assertRaisesRegex(Invalid, 'Multiple saved scans'):
            bodyspec.matched_scan_id(db, SCAN['result_id'])

    def test_missing_sections_keep_prior_data_and_retry(self):
        self.tokens()
        self.store.dispatch('settings', {'request_id': 'auto', 'chat_auto_save': True})
        with patch.object(bodyspec, 'list_latest', return_value=SCAN):
            self.chat.send('first', 'Save scan')
            def partial(token, result_id, name):
                if name == 'rmr':
                    raise TimeoutError()
                return api_fixture(token, result_id, name)
            self.api.side_effect = partial
            partial_turn = self.chat.send('partial', 'Import again')
            self.assertIn('rmr', partial_turn['assistant'])
            only, = self.store.dispatch('scans', {'include_source': True})
            self.assertEqual(only['source']['api']['rmr'], API['rmr'])
            self.assertEqual(only['source']['unavailable'], ['rmr'])
            self.api.side_effect = api_fixture
            self.assertTrue(self.chat.send('retry', 'Import again')['saved'])
            self.assertIsNone(self.chat.send('duplicate', 'Import again')['proposal'])

    def test_rest_transport_requires_matching_scan_and_keeps_response(self):
        result = API['scan-info']
        reader = patch.object(bodyspec, 'read_response', return_value=({}, json.dumps(result).encode()))
        with reader as request:
            self.assertEqual(real_api_result('fixture-token', SCAN['result_id'], 'scan-info'), result)
            req = request.call_args.args[0]
            self.assertEqual(req.full_url, bodyspec.RESULTS + SCAN['result_id'] + '/dexa/scan-info')
            self.assertEqual(req.get_method(), 'GET')
            self.assertEqual(req.headers['Authorization'], 'Bearer fixture-token')
            with self.assertRaises(Invalid):
                real_api_result('fixture-token', 'different-result', 'scan-info')

    def test_advertised_extra_section_and_unavailable_optional_section(self):
        def custom(token, result_id, section):
            if section == 'result':
                return {**API['result'], 'sections': ['composition', 'new-region']}
            if section == 'new-region':
                return {'result_id': result_id, 'values': [None, 0, 2.345678]}
            if section == 'rmr':
                raise HTTPError('https://fixture.test', 404, 'absent', {}, None)
            return api_fixture(token, result_id, section)
        self.api.side_effect = custom
        details = bodyspec.scan_source(self.store, 'fixture', SCAN)
        self.assertEqual(details['api']['new-region']['values'], [None, 0, 2.345678])
        self.assertNotIn('rmr', details['api'])
        self.assertEqual(details['unavailable'], [])

    def test_stale_pending_import_cannot_replace_a_newer_snapshot(self):
        self.tokens()
        with patch.object(bodyspec, 'list_latest', return_value=SCAN):
            reply, proposal = bodyspec.import_latest(self.store)
        changed = copy.deepcopy(SCAN)
        changed['display_precision'] = 4
        with patch.object(bodyspec, 'list_latest', return_value=changed):
            self.chat.send('newer', 'Import latest')
            self.chat.accept('newer')
        with self.store.connection() as db:
            self.store.put(db, bodyspec.PENDING_SCAN, 'old', reply['snapshot'])
            db.commit()
        with self.assertRaisesRegex(Invalid, 'newer scan'):
            self.store.dispatch('scan_save', {**proposal['args'], 'bodyspec_import_id': 'old', 'request_id': 'stale'})
        latest, = self.store.dispatch('scans', {'include_source': True})
        self.assertEqual(latest['source']['mcp'], changed)

    def test_display_projection_reads_only_this_scans_labelled_pdf_values(self):
        result = bodyspec.report_measurements([{'type':'original_pdf','pages':[SUPPLEMENT]}], SCAN['scan_date'])
        self.assertEqual(result, {'rmr_kcal_day':1523, 'android_gynoid_ratio':.78,
                                 'bone_density':{'head':{'bmd_g_cm2':2.01},
                                     'total':{'bmd_g_cm2':1.18,'t_score':-.8,'z_score':0}}})
        self.assertEqual(bodyspec.report_measurements([{'type':'original_pdf','pages':[SUPPLEMENT]}], '2026-11-15'), {})
        self.assertEqual(bodyspec.report_measurements([{'type':'original_pdf','pages':['An unlabelled 1523 cal/day']}], SCAN['scan_date']), {})
        fields = bodyspec.scan_fields(SCAN)
        self.store.dispatch('scan_save', {**fields, 'request_id':'fixture'})
        with self.store.connection() as db:
            self.store.put(db,bodyspec.SCAN_SOURCE,fields['id'],{'mcp':SCAN,'api':API,'reports':[
                {'type':'original_pdf','attachment_id':'pdf-fixture','pages':[SUPPLEMENT]}]})
            db.commit()
        row, = self.store.dispatch('scans',{'for_display':True})
        self.assertEqual(row['dxa']['report_measurements'], result)
        self.assertEqual(row['dxa']['reports'], [{'attachment_id':'pdf-fixture','page_count':1}])
        self.assertNotIn('SUPPLEMENTAL RESULTS', json.dumps(row))
        self.assertFalse(self.other.dispatch('scans',{'for_display':True}))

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
