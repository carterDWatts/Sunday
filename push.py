"""Account-bound APNs delivery with generic alerts and session-encrypted chat replies."""
import base64
import hashlib
import hmac
import secrets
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

    @staticmethod
    def payload(device, turn_id, extra=None):
        payload = {'aps': {'alert': {'title': 'Sunday', 'body': 'You have an update from Sunday.' if turn_id.startswith('cardio-coach:') else 'Your reply is ready.'},
                           'sound': 'default', 'thread-id': 'sunday-chat'},
                   'kind': 'chat-reply', 'turn_id': turn_id, 'account_id': device['account'], **(extra or {})}
        if 'reply_ticket' in payload:
            payload['aps']['mutable-content'] = 1
        return json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()

    def send(self, device, turn_id, extra=None):
        import httpx
        host = 'api.sandbox.push.apple.com' if device['environment'] == 'development' else 'api.push.apple.com'
        headers = {'authorization': 'bearer '+self.authorization(), 'apns-topic': self.topic,
                   'content-type': 'application/json', 'apns-push-type': 'alert', 'apns-priority': '10',
                   'apns-expiration': str(int(time.time()+3600)), 'apns-collapse-id': digest(turn_id)}
        with httpx.Client(http2=True, timeout=10) as client:
            response = client.post('https://'+host+'/3/device/'+device['token'], headers=headers,
                                   content=self.payload(device, turn_id, extra))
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
        reply_key = None
        if body.get('reply_delivery') == 1:
            material = hmac.digest(session.encode(), ('sunday/chat-reply/v1/'+device_id).encode(), 'sha256')
            reply_key = base64.b64encode(material).decode()

        with self.root.connection() as db:
            # A token can have only one account/session owner, including after reinstall.
            db.execute("DELETE FROM documents WHERE kind='push_device' AND json_extract(body,'$.token')=? AND id<>?", (token, key))
            old = self.root.get(db, 'push_device', key, {})
            same_subscription = (old.get('session') == digest(session) and old.get('account') == account and
                                 old.get('enabled') and body.get('enabled') is True)
            registered = old['registered_at'] if same_subscription else time.time()
            self.root.put(db, 'push_device', key, {'id': key, 'account': account, 'session': digest(session),
                'token': token, 'environment': body['environment'], 'enabled': body.get('enabled') is True,
                'registered_at': registered, 'reply_key': reply_key})
            db.commit()
        self.wake()
        return {'enabled': self.sender.enabled and body.get('enabled') is True, 'configured': self.sender.enabled}

    def unregister(self, session):
        with self.root.connection() as db:
            db.execute("DELETE FROM documents WHERE kind='push_device' AND json_extract(body,'$.session')=?", (digest(session),))
            db.commit()

    def reply_delivery(self, device, turn):
        if not device.get('reply_key') or not turn or turn.get('status') != 'complete' or not turn.get('assistant'):
            return {}
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        snapshot = {k: turn[k] for k in ('id', 'seq', 'status', 'user', 'assistant', 'source', 'attachment_ids',
                                          'meal_cards', 'workout_cards') if k in turn}
        plaintext = json.dumps({'account': device['account'], 'turn': snapshot},
                               ensure_ascii=False, separators=(',', ':')).encode()
        nonce = os.urandom(12)
        cipher = AESGCM(base64.b64decode(device['reply_key']))
        box = base64.b64encode(nonce + cipher.encrypt(nonce, plaintext, None)).decode()
        if len(APNs.payload(device, turn['id'], {'reply_box': box})) <= 4096:
            return {'reply_box': box}
        # The extension can retrieve only this ciphertext. Decryption requires the signed-in phone.
        ticket = secrets.token_urlsafe(32)
        with self.root.connection() as db:
            self.root.put(db, 'push_reply_box', digest(ticket), {
                'device': device['id'], 'session': device['session'], 'expires': time.time()+3600, 'box': box})
            db.commit()
        return {'reply_ticket': ticket}

    def encrypted_reply(self, ticket):
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}', ticket):
            return None
        with self.root.connection() as db:
            notice = self.root.get(db, 'push_reply_box', digest(ticket))
            if not notice or notice['expires'] <= time.time():
                return None
            device = self.root.get(db, 'push_device', notice['device'])
            if not device or not device['enabled'] or device['session'] != notice['session']:
                return None
            session = db.execute('SELECT 1 FROM web_sessions WHERE digest=? AND user_id=? AND expires>?',
                                 (notice['session'], device['account'], time.time())).fetchone()
            return {'reply_box': notice['box']} if session else None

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
            db.execute("DELETE FROM documents WHERE kind='push_reply_box' AND json_extract(body, '$.expires') <= ?", (now,))
            db.commit()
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
                    turn = store.get(db, 'chat_turn', job['id']) if device.get('reply_key') else None
                try:
                    status, reason = self.sender.send(device, job['id'], self.reply_delivery(device, turn))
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
