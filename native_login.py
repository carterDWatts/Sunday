"""Short-lived, PKCE-bound handoff from system browser login to the iOS app.

Only an opaque one-use code travels in a callback URL. The app redeems it with
its private verifier for a new HttpOnly session; no account data leaves Sunday.
"""
import base64
import hashlib
import re
import secrets
import time
from urllib.parse import urlencode
from grocery import require

SCHEMA = '''
CREATE TABLE IF NOT EXISTS native_login_flows(
 digest TEXT PRIMARY KEY, challenge TEXT NOT NULL, state TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS native_login_codes(
 digest TEXT PRIMARY KEY, challenge TEXT NOT NULL, session_digest TEXT NOT NULL, expires REAL NOT NULL);
'''


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def challenge_for(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')


class NativeLogin:
    def __init__(self, auth):
        self.auth = auth
        with auth.store.connection() as db:
            db.executescript(SCHEMA)

    def start(self, challenge, state):
        require(isinstance(challenge, str) and re.fullmatch(r'[A-Za-z0-9_-]{43}', challenge), 'Invalid login challenge')
        require(isinstance(state, str) and re.fullmatch(r'[A-Za-z0-9_-]{32,128}', state), 'Invalid login state')
        token = secrets.token_urlsafe(32)
        with self.auth.store.connection() as db:
            db.execute('DELETE FROM native_login_flows WHERE expires<?', (time.time(),))
            db.execute('DELETE FROM native_login_codes WHERE expires<?', (time.time(),))
            db.execute('INSERT INTO native_login_flows VALUES(?,?,?,?)', (digest(token), challenge, state, time.time()+600))
            db.commit()
        return token

    def pending(self, token):
        with self.auth.store.connection() as db:
            return bool(db.execute('SELECT 1 FROM native_login_flows WHERE digest=? AND expires>?', (digest(token), time.time())).fetchone())

    def finish(self, token, session):
        require(self.auth.valid(session), 'Sign in to continue')
        code = secrets.token_urlsafe(32)
        with self.auth.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM native_login_flows WHERE digest=? AND expires>?', (digest(token), time.time())).fetchone()
            require(row, 'App sign-in expired. Return to Sunday and try again.')
            db.execute('DELETE FROM native_login_flows WHERE digest=?', (digest(token),))
            db.execute('INSERT INTO native_login_codes VALUES(?,?,?,?)', (digest(code), row['challenge'], digest(session), time.time()+60))
            db.commit()
        return 'com.carterwatts.sunday://auth?' + urlencode({'code':code, 'state':row['state']})

    def exchange(self, code, verifier):
        require(isinstance(code, str) and 20 <= len(code) <= 128, 'Invalid app login code')
        require(isinstance(verifier, str) and re.fullmatch(r'[A-Za-z0-9._~-]{43,128}', verifier), 'Invalid app login verifier')
        session = secrets.token_urlsafe(32)
        with self.auth.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM native_login_codes WHERE digest=? AND expires>?', (digest(code), time.time())).fetchone()
            require(row and secrets.compare_digest(row['challenge'], challenge_for(verifier)), 'App sign-in expired or did not match. Try again.')
            parent = db.execute('SELECT user_id FROM web_sessions WHERE digest=? AND expires>?', (row['session_digest'], time.time())).fetchone()
            require(parent, 'Sign in again to continue')
            db.execute('DELETE FROM native_login_codes WHERE digest=?', (digest(code),))
            db.execute('INSERT INTO web_sessions(digest,expires,user_id) VALUES(?,?,?)', (digest(session), time.time()+30*86400, parent['user_id']))
            db.commit()
        return session
