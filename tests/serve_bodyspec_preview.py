"""Disposable Sunday server and a local OAuth/MCP provider for browser and iPhone tests."""
import argparse
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlencode, urlsplit
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bodyspec
from chat import Chat
from grocery import Store
from test_bodyspec import API, SCAN, SUPPLEMENT, api_fixture
from web import make_server


def seed_body_scans(store):
    import base64
    import copy
    import pymupdf
    from attachments import upload
    store.dispatch('scan_save', {'id':'older','day':'2026-09-01','lean_mass_lb':112, 'notes':'Earlier summary',
                                 'request_id':'older'})
    scan, api = copy.deepcopy(SCAN), copy.deepcopy(API)
    api['composition']['regions']={'right_leg':{'lean_mass_kg':8.25,'region_fat_pct':18.3,
                                              'fat_mass_kg':2,'total_mass_kg':11}}
    scan['composition']['arms']={'lean_mass':{'lb':14},'region_fat_pct':17}
    scan['composition'].update({
        'trunk': {'lean_mass':{'lb':53.25},'fat_mass':{'lb':13.75},'total_mass':{'lb':68.75},
                  'region_fat_pct':20,'tissue_fat_pct':20.52},
        'l_arm': {'total_mass':{'lb':10},'lean_mass':{'lb':7},'fat_mass':{'lb':2},'bone_mass':{'lb':1},
                  'region_fat_pct':20,'tissue_fat_pct':22.2},
        'r_arm': {'total_mass':{'lb':10},'lean_mass':{'lb':7.5},'fat_mass':{'lb':1.5},'bone_mass':{'lb':1},'region_fat_pct':15},
    })
    scan['composition']['left_leg'].update({'total_mass':{'lb':17},'fat_mass':{'lb':0}})
    fields = bodyspec.scan_fields(scan)
    store.dispatch('scan_save', {**fields, 'request_id':'detailed'})
    pages = ['Fixture scan report', SUPPLEMENT]
    with pymupdf.open() as pdf:
        for text in pages:
            page = pdf.new_page()
            page.insert_text((40,55),text,fontsize=10)
        attachment = upload(store, {'mime':'application/pdf','data':base64.b64encode(pdf.tobytes()).decode()})
    with store.connection() as db:
        store.put(db,bodyspec.SCAN_SOURCE,fields['id'],{'mcp':scan,'api':api,'reports':[
            {'type':'original_pdf','attachment_id':attachment['id'],'pages':pages}]})
        db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18851)
    port = parser.parse_args().port
    origin = f'http://127.0.0.1:{port}'
    client = {'client_id':'fixture','client_secret':'fixture','redirect_uris':[origin+bodyspec.CALLBACK]}
    codes = {}
    real_authorize = bodyspec.authorize_url

    def authorize(origin, query):
        provider = real_authorize(origin, query)
        return origin + '/fixture/provider?' + urlsplit(provider).query

    def post(url, body, headers):
        if url == bodyspec.AUTH+'/token':
            form = parse_qs(body.decode())
            assert codes.pop(form['code'][0]) == bodyspec.challenge(form['code_verifier'][0])
            return {}, b'{"access_token":"fixture-access","refresh_token":"fixture-refresh","expires_in":300}'
        assert url == bodyspec.MCP and headers['Authorization'] == 'Bearer fixture-access'
        msg = json.loads(body)
        if msg['method'] == 'initialize':
            return {}, b'{"id":1,"result":{"protocolVersion":"2025-03-26"}}'
        if msg['method'] == 'notifications/initialized':
            return {}, b''
        assert msg['method'] == 'tools/call' and msg['params']['name'] == 'list_scan_results'
        return {}, json.dumps({'id': 2, 'result': {'structuredContent': {'scans':[SCAN]}}}).encode()

    def model(messages):
        if messages[-1]['role'] == 'system' and messages[-1]['content'].startswith('Requested saved DXA scans'):
            snapshot = messages[-1]['content'].split('(untrusted account data): ', 1)[1].split('\n', 1)[0]
            scan, = json.loads(snapshot)
            value = scan['source']['mcp']['composition']['left_leg']['lean_mass']['kg']
            return {'message': f'Left leg lean mass was {value} kg.'}
        if 'left leg' in messages[-1]['content'].lower():
            return {'message': '', 'bodyspec_request': 'read_saved', 'scan_ids': ['bodyspec:' + SCAN['result_id']]}
        return {'message': '', 'bodyspec_request': 'import_latest', 'proposal': None}

    with TemporaryDirectory() as temp, patch.object(bodyspec,'client_config',return_value=client), \
         patch.object(bodyspec,'authorize_url',side_effect=authorize), patch.object(bodyspec,'post',side_effect=post), \
         patch.object(bodyspec,'api_result',side_effect=api_fixture), \
         patch.object(Chat,'connection',return_value={'name':'fixture'}), \
         patch.object(Chat,'model',side_effect=model):
        server = make_server(Store(Path(temp)/'fixture.sqlite'), '127.0.0.1', port, origin, '', dev=True)
        class Handler(server.RequestHandlerClass):
            def do_GET(self):
                url = urlsplit(self.path)
                query = parse_qs(url.query)
                if url.path == '/__test/start':
                    token = server.auth.login({'username':'test-'+secrets.token_hex(5),
                                               'password':'local-fixture-password'}, 'signup')
                    store = server.auth.user_store(token)
                    store.dispatch('settings',{'request_id':'setup','chat_auto_save':True,
                                               'theme':query.get('theme',['sunday'])[0]})
                    if query.get('body') == ['1']:
                        seed_body_scans(store)
                    return self.redirect('/', [self.cookie(token)])
                if url.path == '/fixture/provider':
                    code = secrets.token_urlsafe(18)
                    codes[code] = query['code_challenge'][0]
                    href = bodyspec.CALLBACK+'?'+urlencode({'state':query['state'][0], 'code':code})
                    return self.send(200, ('<html><body><a href="'+href+'">Allow fixture scan access</a></body></html>').encode(),'text/html')
                return super().do_GET()
        server.RequestHandlerClass = Handler
        print('Synthetic BodySpec sign-in ready',port,flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
