"""Authorize a personal Strava importer; keep all credentials in a private file."""
import argparse
import getpass
import http.server
import json
from pathlib import Path
import secrets
import sys
import time
import urllib.parse
import webbrowser
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grocery import require
from strava_sync import request_json, save_private


def connection(previous, client_id, client_secret, tokens, account_id):
    athlete = tokens.get('athlete', {}).get('id')
    require(isinstance(athlete, int) and athlete > 0, 'Missing Strava athlete')
    require(not previous or (previous.get('account_id') == account_id and
            previous.get('athlete_id') == athlete), 'Existing connection belongs to another account')
    require(tokens.get('access_token') and tokens.get('refresh_token') and
            isinstance(tokens.get('expires_at'), (int, float)), 'Invalid Strava authorization')
    return {**previous, 'account_id':account_id, 'athlete_id':athlete,
            'client_id':client_id, 'client_secret':client_secret,
            **{key:tokens[key] for key in ('access_token','refresh_token','expires_at')},
            'webhook_key':previous.get('webhook_key') or secrets.token_urlsafe(40),
            'verify_token':previous.get('verify_token') or secrets.token_urlsafe(40)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--account', default='owner')
    parser.add_argument('--client-id')
    parser.add_argument('--port', type=int, default=18798)
    args = parser.parse_args()
    previous = json.loads(args.config.read_text()) if args.config.exists() else {}
    client_id = args.client_id or previous.get('client_id') or input('Strava client ID: ').strip()
    secret = previous.get('client_secret') or getpass.getpass('Strava client secret: ')
    state = secrets.token_urlsafe(40)
    callback = f'http://localhost:{args.port}/callback'
    done = False
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass  # OAuth codes must not appear in logs.
        def do_GET(self):
            nonlocal done
            parsed = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            try:
                require(self.headers.get('Host') == f'localhost:{args.port}' and
                        parsed.path == '/callback' and not done, 'Invalid callback')
                require(secrets.compare_digest(query.get('state',[''])[0], state), 'Invalid authorization state')
                require('activity:read_all' in query.get('scope',[''])[0].split(','), 'Activity access was not granted')
                require(query.get('code') and not query.get('error'), 'Authorization cancelled')
                tokens = request_json('https://www.strava.com/oauth/token', form={
                    'client_id':client_id, 'client_secret':secret,
                    'grant_type':'authorization_code', 'code':query['code'][0]})
                save_private(args.config, connection(previous, client_id, secret, tokens, args.account))
                done = True
                status, message = 200, 'Strava connected. You can close this window.'
            except Exception:
                status, message = 400, 'Connection failed. Check the account and granted activity access, then retry setup.'
            self.send_response(status)
            for key,value in [('Content-Type','text/plain; charset=utf-8'),('Cache-Control','no-store'),
                              ('Referrer-Policy','no-referrer'),('X-Content-Type-Options','nosniff')]:
                self.send_header(key, value)
            self.end_headers(); self.wfile.write(message.encode())
    with http.server.HTTPServer(('127.0.0.1',args.port), Handler) as server:
        server.timeout = 1
        url = 'https://www.strava.com/oauth/authorize?' + urllib.parse.urlencode({
            'client_id':client_id,'redirect_uri':callback,'response_type':'code',
            'approval_prompt':'force','scope':'read,activity:read_all','state':state})
        webbrowser.open(url)
        print('Authorize Sunday in the browser. Waiting up to ten minutes.', flush=True)
        deadline = time.monotonic() + 600
        while not done and time.monotonic() < deadline: server.handle_request()
    if not done: raise SystemExit('Authorization timed out; no connection was saved.')
    print('Private connection saved. Install it on the server and subscribe the webhook.')


if __name__ == '__main__': main()
