"""Personal, read-only Strava imports. Credentials never enter account documents.

The server receives webhooks even when the phone is closed. A durable queue
re-fetches authoritative activities; duplicate and reordered events are harmless.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hmac
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from grocery import Store, Invalid, require, canonical

API = 'https://www.strava.com/api/v3'
RUN_TYPES = {'Run', 'TrailRun', 'VirtualRun'}
HISTORY_DAYS = 90
CACHE_SECONDS = 7 * 86400


class StravaError(Exception):
    def __init__(self, status, retry_after=0):
        super().__init__('Strava request failed')
        self.status = status
        self.retry_after = retry_after


def request_json(url, *, token=None, form=None):
    # Fixed Strava endpoints only; never follow redirects with credentials.
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme == 'https' and parsed.netloc == 'www.strava.com', 'Invalid Strava endpoint')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args): return None
    headers = {'Accept': 'application/json'}
    if token: headers['Authorization'] = 'Bearer ' + token
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    if data is not None: headers['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as response:
            raw = response.read(4_000_001)
            if len(raw) > 4_000_000: raise StravaError(502)
            return json.loads(raw)
    except urllib.error.HTTPError as error:
        delay = error.headers.get('Retry-After', '')
        wait = int(delay) if delay.isdigit() else 0
        if error.code == 429:
            wait = max(wait, 900)
            for prefix in ('X-ReadRateLimit-', 'X-RateLimit-'):
                try:
                    limit = [int(x) for x in error.headers[prefix+'Limit'].split(',')]
                    used = [int(x) for x in error.headers[prefix+'Usage'].split(',')]
                    if used[1] >= limit[1]: wait = max(wait, int(86400 - time.time() % 86400) + 1)
                except (TypeError, ValueError, IndexError): pass
        raise StravaError(error.code, wait) from None
    except (OSError, ValueError):
        raise StravaError(502) from None


def save_private(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            output.write(canonical(value) + '\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp, path)
        path.chmod(0o600)
    finally:
        Path(temp).unlink(missing_ok=True)


def normalize(activity, athlete_id):
    require(isinstance(activity, dict), 'Invalid Strava activity')
    require(str(activity.get('athlete', {}).get('id')) == str(athlete_id), 'Strava athlete did not match')
    require(isinstance(activity.get('id'), int) and activity['id'] > 0, 'Invalid Strava activity ID')
    if activity.get('sport_type', activity.get('type')) not in RUN_TYPES: return None
    stamp = datetime.fromisoformat(activity['start_date'].replace('Z', '+00:00'))
    require(stamp.tzinfo is not None, 'Invalid activity date')
    local_day = datetime.fromisoformat(activity.get('start_date_local', activity['start_date']).replace('Z', '+00:00')).date().isoformat()
    def number(key, optional=False):
        value = activity.get(key)
        if value is None and optional: return None
        require(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0, 'Invalid activity measurement')
        return value
    return {'id': 'strava:' + str(activity['id']), 'source': 'strava', 'source_id': str(activity['id']),
            'name': str(activity.get('name') or 'Run')[:300], 'sport_type': activity.get('sport_type', activity.get('type')),
            'started_at': stamp.astimezone(timezone.utc).isoformat(), 'date': local_day,
            'distance_m': number('distance'), 'moving_seconds': number('moving_time'),
            'elapsed_seconds': number('elapsed_time'), 'elevation_m': number('total_elevation_gain', True),
            'average_heartrate': number('average_heartrate', True), 'max_heartrate': number('max_heartrate', True),
            'manual': activity.get('manual') is True, 'fetched_at': time.time()}


class StravaSync:
    def __init__(self, root, config_file=None):
        self.root = root
        self.config_file = Path(config_file) if config_file else None
        self.queue_path = Path(root.path).parent / 'strava-sync.sqlite'
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread = None
        if self.config_file:
            with self.queue() as db:
                db.executescript('''CREATE TABLE IF NOT EXISTS jobs(
                    key TEXT PRIMARY KEY, version INTEGER NOT NULL, attempts INTEGER NOT NULL,
                    available REAL NOT NULL, created REAL NOT NULL);
                    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);''')
                db.commit()
            self.queue_path.chmod(0o600)

    @contextmanager
    def queue(self):
        db = sqlite3.connect(self.queue_path, timeout=2)
        db.row_factory = sqlite3.Row
        try: yield db
        finally: db.close()

    @contextmanager
    def operation(self):
        # The operator CLI and server must not race rotating refresh tokens.
        with self.lock:
            path = self.queue_path.with_suffix('.lock')
            fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)

    def config(self):
        if not self.config_file or not self.config_file.is_file(): return {}
        try:
            value = json.loads(self.config_file.read_text())
            require(isinstance(value, dict), 'Invalid Strava configuration')
            account = value.get('account_id')
            require(account == 'owner' or (isinstance(account, str) and len(account) == 36 and all(c in '0123456789abcdef-' for c in account)), 'Invalid Strava account')
            require(str(value.get('athlete_id', '')).isdigit(), 'Invalid Strava athlete')
            return value
        except (ValueError, OSError, Invalid): return {}

    def store(self, config):
        if config['account_id'] == 'owner': return self.root
        path = Path(self.root.path).parent / 'users' / config['account_id'] / 'health.sqlite'
        require(path.is_file(), 'Strava account unavailable')
        return Store(path)

    def meta(self, **updates):
        with self.queue() as db:
            for key, value in updates.items():
                db.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, canonical(value)))
            db.commit()

    def metadata(self):
        if not self.config_file: return {}
        with self.queue() as db: return {row['key']: json.loads(row['value']) for row in db.execute('SELECT * FROM meta')}

    def view(self, account):
        config = self.config()
        if not config or account != config.get('account_id'): return {'available': False}
        store = self.store(config)
        with store.connection() as db:
            rows = [row for row in store.all(db, 'endurance_activity') if row.get('source') == 'strava' and row.get('fetched_at', 0) > time.time() - CACHE_SECONDS]
        rows.sort(key=lambda row: row['started_at'], reverse=True)
        meta = self.metadata()
        with self.queue() as db: pending = db.execute('SELECT count(*) FROM jobs').fetchone()[0]
        return {'available': True, 'connected': bool(config.get('refresh_token')), 'automatic': bool(config.get('subscription_id')),
                'syncing': bool(pending), 'last_sync': meta.get('last_sync'), 'error': meta.get('error'),
                'history_days': HISTORY_DAYS, 'count': len(rows), 'activities': rows[:100]}

    def enqueue(self, key):
        require(key == 'refresh' or key == 'access' or (key.startswith('activity:') and key[9:].isdigit()), 'Invalid Strava event')
        with self.queue() as db:
            if db.execute('SELECT count(*) FROM jobs').fetchone()[0] >= 1000:
                key = 'refresh'  # A reconciliation replaces a flood of individual changes.
            db.execute('INSERT INTO jobs VALUES(?,1,0,?,?) ON CONFLICT(key) DO UPDATE SET version=version+1,available=min(available,excluded.available)', (key, time.time(), time.time()))
            db.commit()
        self.wake.set()

    def schedule(self, account):
        config = self.config()
        require(config and config.get('account_id') == account, 'Strava is not connected to this account')
        require(config.get('refresh_token'), 'Reconnect Strava')
        self.enqueue('refresh')
        return {'queued': True}

    def webhook_path(self):
        key = self.config().get('webhook_key', '')
        return '/integrations/strava/webhook/' + key if len(key) >= 32 else None

    def challenge(self, query):
        config = self.config()
        expected = config.get('verify_token', '')
        require(len(expected) >= 32 and query.get('hub.mode') == ['subscribe'] and
                hmac.compare_digest(query.get('hub.verify_token', [''])[0], expected), 'Invalid Strava verification')
        challenge = query.get('hub.challenge', [''])[0]
        require(isinstance(challenge, str) and 0 < len(challenge) <= 256, 'Invalid Strava challenge')
        return {'hub.challenge': challenge}

    def webhook(self, event):
        config = self.config()
        require(isinstance(event, dict) and isinstance(config.get('subscription_id'), int) and
                event.get('subscription_id') == config['subscription_id'], 'Invalid Strava subscription')
        if str(event.get('owner_id')) != str(config.get('athlete_id')): return {'received': True}
        require(event.get('object_type') in ('activity', 'athlete') and event.get('aspect_type') in ('create', 'update', 'delete'), 'Invalid Strava event')
        oid = event.get('object_id')
        require(isinstance(oid, int) and not isinstance(oid, bool) and oid > 0, 'Invalid Strava event ID')
        if not config.get('refresh_token'): return {'received': True}
        if event['object_type'] == 'activity': self.enqueue('activity:' + str(oid))
        elif str(oid) == str(config['athlete_id']): self.enqueue('access')
        return {'received': True}

    def refresh_token(self, config):
        try:
            result = request_json('https://www.strava.com/oauth/token', form={
                'client_id': config['client_id'], 'client_secret': config['client_secret'],
                'grant_type': 'refresh_token', 'refresh_token': config['refresh_token']})
        except StravaError as error:
            if error.status in (400, 401): self.revoked(config)
            raise
        require(isinstance(result.get('access_token'), str) and result['access_token'] and
                isinstance(result.get('refresh_token'), str) and result['refresh_token'] and
                isinstance(result.get('expires_at'), (int, float)), 'Invalid Strava token response')
        config.update({key: result[key] for key in ('access_token', 'refresh_token', 'expires_at')})
        save_private(self.config_file, config)

    def api(self, config, path):
        require(path.startswith('/') and not path.startswith('//'), 'Invalid Strava path')
        if not config.get('access_token') or config.get('expires_at', 0) <= time.time() + 60: self.refresh_token(config)
        try: return request_json(API + path, token=config['access_token'])
        except StravaError as error:
            if error.status != 401: raise
            self.refresh_token(config)
            try: return request_json(API + path, token=config['access_token'])
            except StravaError as retry:
                if retry.status in (401, 403): self.revoked(config)
                raise

    def revoked(self, config):
        for key in ('access_token', 'refresh_token', 'expires_at'): config.pop(key, None)
        save_private(self.config_file, config)
        store = self.store(config)
        with store.connection() as db:
            db.execute("DELETE FROM documents WHERE kind='endurance_activity' AND json_extract(body,'$.source')='strava'")
            db.commit()
        with self.queue() as db: db.execute('DELETE FROM jobs'); db.commit()
        self.meta(error='Reconnect Strava')

    def save_activity(self, config, activity):
        row = normalize(activity, config['athlete_id'])
        key = 'strava:' + str(activity['id'])
        store = self.store(config)
        with store.connection() as db:
            if row: store.put(db, 'endurance_activity', key, row)
            else: db.execute("DELETE FROM documents WHERE kind='endurance_activity' AND id=?", (key,))
            db.commit()
        return key if row else None

    def delete_activity(self, config, oid):
        store = self.store(config)
        with store.connection() as db:
            db.execute("DELETE FROM documents WHERE kind='endurance_activity' AND id=?", ('strava:' + str(oid),))
            db.commit()

    def reconcile(self, config):
        cutoff = int(time.time() - HISTORY_DAYS * 86400)
        seen = set()
        for page in range(1, 101):
            rows = self.api(config, '/athlete/activities?' + urllib.parse.urlencode({'after': cutoff, 'per_page': 100, 'page': page}))
            require(isinstance(rows, list), 'Invalid Strava activities response')
            for activity in rows:
                key = self.save_activity(config, activity)
                if key: seen.add(key)
            if len(rows) < 100: break
        else: raise StravaError(502)
        # Reconcile deletion only after every page succeeds; partial imports are retryable.
        store = self.store(config)
        with store.connection() as db:
            for row in store.all(db, 'endurance_activity'):
                if row.get('source') != 'strava': continue
                if row['id'] not in seen or row.get('fetched_at', 0) <= time.time() - CACHE_SECONDS:
                    db.execute("DELETE FROM documents WHERE kind='endurance_activity' AND id=?", (row['id'],))
            db.commit()
        self.meta(last_sync=time.time(), error=None)

    def drain_one(self):
        with self.operation():
            config = self.config()
            if not config.get('refresh_token'): return False
            if self.metadata().get('retry_at', 0) > time.time(): return False
            with self.queue() as db:
                row = db.execute('SELECT * FROM jobs WHERE available<=? ORDER BY created LIMIT 1', (time.time(),)).fetchone()
            if not row: return False
            try:
                if row['key'] == 'refresh': self.reconcile(config)
                elif row['key'] == 'access':
                    athlete = self.api(config, '/athlete')
                    require(str(athlete.get('id')) == str(config['athlete_id']), 'Strava athlete did not match')
                else:
                    oid = row['key'].split(':')[1]
                    try: self.save_activity(config, self.api(config, '/activities/' + oid))
                    except StravaError as error:
                        if error.status != 404: raise
                        self.delete_activity(config, oid)
                from endurance import reconcile
                target=self.store(config)
                with target.connection() as plan_db:
                    from cardio_coach import enqueue
                    plan_db.execute('BEGIN IMMEDIATE');reconcile(target,plan_db);enqueue(target,plan_db);plan_db.commit()
                with self.queue() as db:
                    db.execute('DELETE FROM jobs WHERE key=? AND version=?', (row['key'], row['version']))
                    db.commit()
                self.meta(last_sync=time.time(), error=None, retry_at=0)
            except Exception as error:
                if not self.config().get('refresh_token'): return True
                attempts = row['attempts'] + 1
                delay = min(3600, 30 * 2 ** min(attempts, 7))
                if isinstance(error, StravaError) and error.status == 429:
                    delay = max(delay, error.retry_after, 900)
                    self.meta(retry_at=time.time()+delay)
                with self.queue() as db:
                    db.execute('UPDATE jobs SET attempts=?,available=? WHERE key=?', (attempts, time.time() + delay, row['key']))
                    db.commit()
                self.meta(error='Strava sync delayed. Retrying automatically.')
            return True

    def start(self):
        if self.thread or not self.config().get('refresh_token'): return
        self.enqueue('refresh')
        def work():
            next_refresh = time.monotonic() + 900
            while not self.stop.is_set():
                if time.monotonic() >= next_refresh:
                    if self.config().get('refresh_token'): self.enqueue('refresh')
                    next_refresh = time.monotonic() + 900
                if self.drain_one(): continue
                self.wake.wait(30)
                self.wake.clear()
        self.thread = threading.Thread(target=work, name='strava-imports', daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set(); self.wake.set()
        if self.thread: self.thread.join(timeout=2)

    def subscribe(self, origin):
        with self.operation():
            config = self.config()
            require(config and self.webhook_path(), 'Configure Strava first')
            require(origin.startswith('https://') and not urllib.parse.urlsplit(origin).query, 'HTTPS origin required')
            callback = origin.rstrip('/') + self.webhook_path()
            form = {'client_id': config['client_id'], 'client_secret': config['client_secret']}
            # Strava requires these credentials in the management GET query; never log it.
            existing = request_json(API + '/push_subscriptions?' + urllib.parse.urlencode(form))
            require(isinstance(existing, list), 'Invalid Strava subscription response')
            require(not existing or existing[0].get('callback_url') == callback, 'This Strava app already has a different webhook')
            result = existing[0] if existing else request_json(API + '/push_subscriptions', form={**form, 'callback_url': callback, 'verify_token': config['verify_token']})
            require(isinstance(result.get('id'), int), 'Invalid Strava subscription')
            config['subscription_id'] = result['id']
            save_private(self.config_file, config)
            return {'subscribed': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['subscribe', 'sync', 'status'])
    parser.add_argument('--db', default=os.environ.get('GROCERY_DB', 'runtime/health.sqlite'))
    parser.add_argument('--config', default=os.environ.get('SUNDAY_STRAVA_CONFIG_FILE'))
    parser.add_argument('--origin', default=os.environ.get('PUBLIC_ORIGIN'))
    args = parser.parse_args()
    sync = StravaSync(Store(args.db), args.config)
    require(sync.config(), 'Strava is not configured')
    if args.command == 'subscribe': print(canonical(sync.subscribe(args.origin)))
    elif args.command == 'sync':
        sync.schedule(sync.config()['account_id'])
        while sync.drain_one(): pass
        print(canonical({k: v for k, v in sync.view(sync.config()['account_id']).items() if k != 'activities'}))
    else: print(canonical({k: v for k, v in sync.view(sync.config()['account_id']).items() if k != 'activities'}))
