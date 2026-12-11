"""Account-scoped BodySpec OAuth and read-only DXA import."""
import base64
from datetime import date
import hashlib
import json
import math
import os
import re
from pathlib import Path
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from grocery import Invalid, require

MCP = 'https://app.bodyspec.com/mcp'
AUTH = 'https://auth.bodyspec.com/realms/bodyspec/protocol/openid-connect'
CALLBACK = '/auth/bodyspec/callback'
PROTOCOL = '2025-03-26'
LOCK = threading.RLock()
KIND = 'bodyspec_private'


class Reconnect(Invalid):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def post(url, body, headers):
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    with urllib.request.build_opener(NoRedirect).open(req, timeout=8) as response:
        raw = response.read(2_000_001)
        require(len(raw) <= 2_000_000, 'BodySpec returned too much data.')
        return response.headers, raw


def client_config():
    default = Path(os.getenv('GROCERY_DB', 'runtime/health.sqlite')).parent / 'bodyspec-client.json'
    path = Path(os.getenv('SUNDAY_BODYSPEC_CONFIG_FILE', str(default)))
    if path.is_file():
        return json.loads(path.read_text())
    return {}


def view(store):
    with store.connection() as db:
        return {'available': bool(client_config()), 'connected': bool(store.get(db, KIND, 'tokens'))}


def challenge(secret):
    return base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).decode().rstrip('=')


def start(store, origin, session, native):
    config = client_config()
    redirect = origin.rstrip('/') + CALLBACK
    require(redirect in config.get('redirect_uris', []), 'BodySpec sign-in is unavailable.')
    state = ('app-' if native else 'web-') + secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    with store.connection() as db:
        db.execute("DELETE FROM documents WHERE kind=? AND id LIKE 'pending:%' AND json_extract(body,'$.expires')<=?",
                   (KIND, time.time()))
        store.put(db, KIND, 'pending:' + challenge(session), {'state': state, 'verifier': verifier,
                                        'redirect': redirect, 'expires': time.time() + 600})
        db.commit()
    return origin.rstrip('/') + '/auth/bodyspec/authorize?' + urllib.parse.urlencode({
        'state': state, 'challenge': challenge(verifier)})


def authorize_url(origin, query):
    state = query.get('state', [''])[0]
    proof = query.get('challenge', [''])[0]
    require(re.fullmatch(r'(app|web)-[A-Za-z0-9_-]{43}', state) and
            re.fullmatch(r'[A-Za-z0-9_-]{43}', proof), 'BodySpec sign-in expired. Connect again.')
    config = client_config()
    redirect = origin.rstrip('/') + CALLBACK
    require(redirect in config.get('redirect_uris', []), 'BodySpec sign-in is unavailable.')
    return AUTH + '/auth?' + urllib.parse.urlencode({
        'client_id': config['client_id'], 'response_type': 'code', 'redirect_uri': redirect,
        'state': state, 'code_challenge': proof, 'code_challenge_method': 'S256',
        'resource': MCP, 'scope': 'openid offline_access',
    })


def exchange(fields, previous=None):
    config = client_config()
    credentials = ':'.join(urllib.parse.quote_plus(config[k]) for k in ('client_id','client_secret'))
    headers = {'Authorization': 'Basic ' + base64.b64encode(credentials.encode()).decode(),
               'Content-Type': 'application/x-www-form-urlencoded'}
    try:
        _, raw = post(AUTH + '/token', urllib.parse.urlencode({**fields, 'resource': MCP}).encode(), headers)
        reply = json.loads(raw)
        token = reply['access_token']
        require(isinstance(token, str) and token, 'BodySpec did not return an access token.')
        return {'access': token, 'refresh': reply.get('refresh_token') or (previous or {}).get('refresh'),
                'expires': time.time() + int(reply['expires_in'])}
    except urllib.error.HTTPError as e:
        if e.code == 400 and b'invalid_grant' in e.read(2048):
            raise Reconnect('Connect BodySpec again to import your scan.') from None
        raise Invalid('BodySpec sign-in is temporarily unavailable. Try again shortly.') from None
    except (OSError, KeyError, ValueError) as e:
        raise Invalid('BodySpec could not complete sign-in. Try again shortly.') from e


def finish(store, session, state, code):
    require(isinstance(code, str) and 0 < len(code) <= 4096, 'BodySpec sign-in was cancelled.')
    with LOCK:
        with store.connection() as db:
            key = 'pending:' + challenge(session)
            pending = store.get(db, KIND, key) or {}
            require(pending.get('expires', 0) > time.time() and pending.get('state') == state,
                    'BodySpec sign-in expired. Connect again.')
            tokens = exchange({'grant_type': 'authorization_code', 'code': code,
                               'redirect_uri': pending['redirect'], 'code_verifier': pending['verifier']})
            db.execute('BEGIN IMMEDIATE')
            require(store.get(db, KIND, key) == pending, 'BodySpec sign-in changed. Connect again.')
            store.put(db, KIND, 'tokens', tokens)
            db.execute('DELETE FROM documents WHERE kind=? AND id=?', (KIND, key))
            db.commit()


def disconnect(store):
    with LOCK, store.connection() as db:
        db.execute('DELETE FROM documents WHERE kind=?', (KIND,))
        db.commit()


def access_token(store, rejected=None):
    with LOCK, store.connection() as db:
        old = store.get(db, KIND, 'tokens')
        if not old:
            raise Reconnect('Connect BodySpec to import your latest scan.')
        if old['expires'] > time.time() + 30 and old['access'] != rejected:
            return old['access']
        try:
            if not old.get('refresh'):
                raise Reconnect('Connect BodySpec again to import your scan.')
            new = exchange({'grant_type': 'refresh_token', 'refresh_token': old['refresh']}, old)
        except Reconnect:
            db.execute('DELETE FROM documents WHERE kind=? AND id=?', (KIND, 'tokens'))
            db.commit()
            raise
        store.put(db, KIND, 'tokens', new)
        db.commit()
        return new['access']


def list_latest(token):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
               'Authorization': 'Bearer ' + token}

    def rpc(method, params, request_id=None):
        message = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if request_id is not None:
            message['id'] = request_id
        meta, raw = post(MCP, json.dumps(message).encode(), headers)
        if meta.get('Mcp-Session-Id'):
            headers['Mcp-Session-Id'] = meta['Mcp-Session-Id']
        if request_id is None:
            return
        if 'text/event-stream' in meta.get('Content-Type', ''):
            events = raw.decode().replace('\r\n', '\n').split('\n\n')
            replies = [json.loads('\n'.join(line[5:].lstrip() for line in event.splitlines() if line.startswith('data:')))
                       for event in events if any(line.startswith('data:') for line in event.splitlines())]
        else:
            replies = [json.loads(raw)]
        for reply in replies:
            if reply.get('id') == request_id and 'result' in reply:
                return reply['result']
        raise Invalid('BodySpec could not return scan results. Try again shortly.')

    init = rpc('initialize', {'protocolVersion': PROTOCOL, 'capabilities': {},
                              'clientInfo': {'name': 'Sunday', 'version': '1'}}, 1)
    headers['MCP-Protocol-Version'] = init['protocolVersion']
    rpc('notifications/initialized', {})
    result = rpc('tools/call', {'name': 'list_scan_results', 'arguments': {
        'page': 1, 'page_size': 1, 'details': 'composition,bone_density,visceral_fat'}}, 2)
    require(not result.get('isError'), 'BodySpec could not read your scans. Try again shortly.')
    payload = result.get('structuredContent')
    if payload is None:
        payload = json.loads(next(item['text'] for item in result['content'] if item.get('type') == 'text'))
    scans = payload['scans']
    require(isinstance(scans, list), 'BodySpec returned an unreadable scan list.')
    return scans[0] if scans else None


def scan_fields(scan):
    result_id = scan['result_id']
    require(isinstance(result_id, str) and 0 < len(result_id) <= 160, 'BodySpec returned an unreadable scan ID.')
    total = (scan.get('composition') or {}).get('total') or {}
    vat = scan.get('visceral_fat') or {}
    source = {'total_mass_lb': (total.get('total_mass') or {}).get('lb'),
              'fat_mass_lb': (total.get('fat_mass') or {}).get('lb'),
              'lean_mass_lb': (total.get('lean_mass') or {}).get('lb'),
              'bone_mass_lb': (total.get('bone_mass') or {}).get('lb'),
              'body_fat_fraction': total.get('region_fat_pct'),
              'visceral_fat_lb': (vat.get('vat_mass') or {}).get('lb'),
              'visceral_volume_cm3': (vat.get('vat_volume') or {}).get('cm3'),
              'bmd_g_cm2': ((scan.get('bone_density') or {}).get('total') or {}).get('bmd_g_cm2')}
    values = {k: v for k, v in source.items() if v is not None}
    require(values and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in values.values()),
            'BodySpec returned incomplete scan measurements.')
    if 'body_fat_fraction' in values:
        require(values['body_fat_fraction'] <= 100, 'BodySpec returned an invalid body fat percentage.')
        values['body_fat_fraction'] /= 100
    if scan.get('location'):
        values['location'] = scan['location']
    return {**values, 'day': date.fromisoformat(scan['scan_date']).isoformat(),
            'id': 'bodyspec:' + result_id, 'report_reference': 'BodySpec ' + result_id}


def import_latest(store):
    if not client_config():
        return {'message': 'BodySpec sign-in is unavailable on this server.'}, None
    try:
        token = access_token(store)
        try:
            scan = list_latest(token)
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise
            scan = list_latest(access_token(store, rejected=token))
        if scan is None:
            return {'message': 'BodySpec has no scan results for your account yet.'}, None
        args = scan_fields(scan)
    except Reconnect as e:
        return {'message': str(e), 'connect_bodyspec': True}, None
    except (Invalid, ValueError, OSError, KeyError, TypeError, StopIteration, AttributeError):
        return {'message': 'I couldn’t read your latest BodySpec scan. Try the import again shortly.'}, None
    day = date.fromisoformat(args['day']).strftime('%B %d, %Y').replace(' 0',' ')
    with store.connection() as db:
        if db.execute('SELECT 1 FROM body_scans WHERE id=?', (args['id'],)).fetchone():
            return {'message': f'Your {day} BodySpec scan is already in Sunday.'}, None
    return {'message': f'Your BodySpec scan from {day} is ready to save.'}, {'action': 'scan_save', 'args': args}


def callback_target(query):
    state = query.get('state', [''])[0]
    require(isinstance(state, str) and len(state) <= 100 and state.startswith(('app-', 'web-')),
            'BodySpec sign-in expired. Connect again.')
    params = {'bodyspec': state}
    if query.get('code') and not query.get('error'):
        params['code'] = query['code'][0]
    target = 'com.carterwatts.sunday://bodyspec' if state.startswith('app-') else '/'
    return target + '#' + urllib.parse.urlencode(params)
