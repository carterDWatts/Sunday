"""Account-bound APNs delivery. Payloads contain no conversation or health details."""
import base64
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import threading
import time
from grocery import Store, require


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class APNs:
    def __init__(self):
        self.key_path = os.getenv('SUNDAY_APNS_KEY_FILE', '')
        self.key_id = os.getenv('SUNDAY_APNS_KEY_ID', '')
        self.team = os.getenv('SUNDAY_APNS_TEAM_ID', '')
        self.topic = os.getenv('SUNDAY_APNS_TOPIC', 'com.carterwatts.sunday')
        self.token, self.issued = '', 0

    @property
    def enabled(self):
        return bool(self.key_path and self.key_id and self.team and Path(self.key_path).is_file())

    def authorization(self):
        if self.token and time.time()-self.issued < 3000:
            return self.token
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, utils
        encode = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()
        self.issued = int(time.time())
        header = encode(json.dumps({'alg': 'ES256', 'kid': self.key_id}, separators=(',', ':')).encode())
        claims = encode(json.dumps({'iss': self.team, 'iat': self.issued}, separators=(',', ':')).encode())
        content = header+'.'+claims
        key = serialization.load_pem_private_key(Path(self.key_path).read_bytes(), password=None)
        r, s = utils.decode_dss_signature(key.sign(content.encode(), ec.ECDSA(hashes.SHA256())))
        self.token = content+'.'+encode(r.to_bytes(32, 'big')+s.to_bytes(32, 'big'))
        return self.token

    def send(self, device, turn_id):
        import httpx
        host = 'api.sandbox.push.apple.com' if device['environment'] == 'development' else 'api.push.apple.com'
        headers = {'authorization': 'bearer '+self.authorization(), 'apns-topic': self.topic,
                   'apns-push-type': 'alert', 'apns-priority': '10',
                   'apns-expiration': str(int(time.time()+3600)), 'apns-collapse-id': digest(turn_id)}
        payload = {'aps': {'alert': {'title': 'Sunday', 'body': 'You have an update from Sunday.' if turn_id.startswith('cardio-coach:') else 'Your reply is ready.'},
                           'sound': 'default', 'thread-id': 'sunday-chat'},
                   'kind': 'chat-reply', 'turn_id': turn_id, 'account_id': device['account']}
        with httpx.Client(http2=True, timeout=10) as client:
            response = client.post('https://'+host+'/3/device/'+device['token'], headers=headers, json=payload)
        reason = response.json().get('reason', '') if response.content and response.status_code != 200 else ''
        return response.status_code, reason


class PushService:
    def __init__(self, root, sender=None, start=True):
        self.root = root
        self.sender = sender or APNs()
        self.signal = threading.Event()
        self.stopped = threading.Event()
        if start and self.sender.enabled:
            threading.Thread(target=self.work, daemon=True).start()

    def register(self, session, account, body):
        token, device_id = body.get('token'), body.get('device_id')
        require(isinstance(token, str) and re.fullmatch(r'[0-9a-f]{64,256}', token), 'Invalid notification token')
        require(isinstance(device_id, str) and re.fullmatch(r'[A-Za-z0-9-]{16,80}', device_id), 'Invalid device ID')
        require(body.get('environment') in ('development', 'production'), 'Invalid notification environment')
        key = digest(device_id)
        with self.root.connection() as db:
            # A token can have only one account/session owner, including after reinstall.
            db.execute("DELETE FROM documents WHERE kind='push_device' AND json_extract(body,'$.token')=? AND id<>?", (token, key))
            self.root.put(db, 'push_device', key, {'id': key, 'account': account, 'session': digest(session),
                'token': token, 'environment': body['environment'], 'enabled': body.get('enabled') is True,
                'registered_at': time.time()})
            db.commit()
        self.wake()
        return {'enabled': self.sender.enabled and body.get('enabled') is True, 'configured': self.sender.enabled}

    def unregister(self, session):
        with self.root.connection() as db:
            db.execute("DELETE FROM documents WHERE kind='push_device' AND json_extract(body,'$.session')=?", (digest(session),))
            db.commit()

    def read(self, store, body):
        ids = body.get('turn_ids')
        require(isinstance(ids, list) and len(ids) <= 200 and all(isinstance(i, str) and 0<len(i)<=100 for i in ids), 'Invalid reply IDs')
        with store.connection() as db:
            for rid in ids:
                turn = store.get(db, 'chat_turn', rid)
                if turn and turn.get('status') == 'complete':
                    store.put(db, 'chat_read', rid, {'id': rid, 'at': time.time()})
            db.commit()
        return {'ok': True}

    def wake(self):
        self.signal.set()

    def close(self):
        self.stopped.set()
        self.signal.set()

    def work(self):
        while not self.stopped.is_set():
            try:
                self.deliver()
            except Exception as error:
                logging.getLogger(__name__).warning('Reply notification retry (%s)', type(error).__name__)
            self.signal.wait(15)
            self.signal.clear()

    def deliver(self):
        if not self.sender.enabled:
            return
        now = time.time()
        with self.root.connection() as db:
            devices = self.root.all(db, 'push_device')
        for device in devices:
            with self.root.connection() as db:
                session = db.execute('SELECT user_id,expires FROM web_sessions WHERE digest=?', (device['session'],)).fetchone()
            if not device['enabled'] or not session or session['expires'] <= now or session['user_id'] != device['account']:
                continue
            store = self.root if device['account'] == 'owner' else Store(Path(self.root.path).parent/'users'/device['account']/'health.sqlite')
            with store.connection() as db:
                jobs = store.all(db, 'chat_job')
            for job in jobs:
                if job['status'] != 'complete' or not job.get('notify') or job.get('completed_at', 0)/1000 < max(now-3600, device['registered_at']):
                    continue
                notice_id = digest(device['id']+':'+job['id'])
                with store.connection() as db:
                    notice = store.get(db, 'push_notice', notice_id, {})
                    read = store.get(db, 'chat_read', job['id'])
                if read or notice.get('done') or notice.get('retry_at', 0) > now:
                    continue
                try:
                    status, reason = self.sender.send(device, job['id'])
                except Exception:
                    status, reason = 503, 'ConnectionError'
                attempts = notice.get('attempts', 0)+1
                done = status == 200 or status in (400, 410, 413)
                with store.connection() as db:
                    store.put(db, 'push_notice', notice_id, {'id': notice_id, 'done': done, 'status': status,
                        'reason': reason, 'attempts': attempts, 'retry_at': now+min(900, 15*2**min(attempts, 6))})
                    db.commit()
                if status == 410 or reason in ('BadDeviceToken', 'DeviceTokenNotForTopic'):
                    with self.root.connection() as db:
                        current = self.root.get(db, 'push_device', device['id'])
                        if current and current['token'] == device['token']:
                            current['enabled'] = False
                            self.root.put(db, 'push_device', current['id'], current)
                            db.commit()
                    break
