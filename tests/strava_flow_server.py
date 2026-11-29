"""Disposable Strava fixture shared by browser and iOS WebView checks."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grocery import Store
import strava_sync
from tests.test_strava_sync import activity
from web import make_server


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18801
    temp = tempfile.TemporaryDirectory(prefix='sunday-strava-flows-')
    root = Path(temp.name)
    config = root/'strava.local.json'
    strava_sync.save_private(config, {'account_id':'owner','athlete_id':42,
        'client_id':'fixture','client_secret':'fixture-secret','access_token':'fixture-access',
        'refresh_token':'fixture-refresh','expires_at':time.time()+3600,
        'webhook_key':'w'*40,'verify_token':'v'*40,'subscription_id':99})
    os.environ['SUNDAY_STRAVA_CONFIG_FILE'] = str(config)
    state = {'name':'Morning run'}
    def fetch(url, **kwargs):
        time.sleep(.15)
        rows = [activity(123, name=state['name']), activity(124, name='Trail run', distance=8046.72)]
        return rows if '/athlete/activities?' in url else rows[0]
    strava_sync.request_json = fetch  # Never contacts Strava or production.
    server = make_server(Store(root/'health.sqlite'), '127.0.0.1', port, f'http://127.0.0.1:{port}', '', dev=True)
    base = server.RequestHandlerClass
    class Handler(base):
        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if parsed.path == '/__test/start':
                token = server.auth.login({'token':server.auth.issue('pair')}, 'pair')
                server.auth.user_store(token).dispatch('settings', {'request_id':str(time.time()),
                    'theme':query.get('theme',['sunday'])[0]})
                return self.redirect('/', [self.cookie(token)])
            if parsed.path == '/__test/rename':
                state['name'] = 'Updated run'
                return self.send(200, {'ok':True})
            return super().do_GET()
    server.RequestHandlerClass = Handler
    print(f'Synthetic Strava fixture on {port}', flush=True)
    try: server.serve_forever()
    finally: server.server_close(); temp.cleanup()


if __name__ == '__main__': main()
