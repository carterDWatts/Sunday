"""Sunday's single registered, read-only Bunny Man authorization-code client."""
import re
import secrets
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

from grocery import Invalid, require
from native_login import challenge_for, digest

AUTHORIZE = '/api/bunny/v1/authorize'
TOKEN = '/api/bunny/v1/token'
CLIENT = 'bunny-man'
SCOPE = 'sunday.read'
SCHEMA = '''
CREATE TABLE IF NOT EXISTS web_bunny_grants(
    digest TEXT PRIMARY KEY, stage TEXT NOT NULL, expires REAL NOT NULL,
    user_id TEXT NOT NULL, session_digest TEXT NOT NULL,
    client_id TEXT NOT NULL, redirect_uri TEXT NOT NULL, scope TEXT NOT NULL,
    challenge TEXT NOT NULL, state TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS web_bunny_user ON web_bunny_grants(user_id);
CREATE TABLE IF NOT EXISTS web_bunny_google(
    browser_digest TEXT PRIMARY KEY, state_digest TEXT NOT NULL, site TEXT NOT NULL,
    params TEXT NOT NULL, expires REAL NOT NULL);
'''


def registered_redirect(value):
    # The operator registers exactly one literal URL. Never derive it from a request.
    if not value:
        return ''
    url = urlsplit(value)
    if (url.scheme != 'https' or not url.hostname or url.username is not None or
            url.query or url.fragment or not url.path.startswith('/') or
            not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?/[a-zA-Z0-9/_-]+', value)):
        raise ValueError('Invalid Bunny Man HTTPS callback configuration')
    return value


def fields(encoded):
    try:
        pairs = parse_qsl(encoded, keep_blank_values=True, strict_parsing=True,
                          errors='strict', max_num_fields=10)
    except ValueError:
        raise Invalid('Invalid connection request.') from None
    require(len(pairs) == len(dict(pairs)), 'Duplicate connection parameter.')
    return dict(pairs)


def validate(params, redirect):
    require(redirect and set(params) == {'client_id', 'redirect_uri', 'scope', 'response_type',
            'code_challenge', 'code_challenge_method', 'state'} and
            params['client_id'] == CLIENT and params['redirect_uri'] == redirect and
            params['scope'] == SCOPE and params['response_type'] == 'code' and
            params['code_challenge_method'] == 'S256' and
            re.fullmatch(r'[A-Za-z0-9_-]{43}', params['code_challenge']) and
            re.fullmatch(r'[!-~]{1,512}', params['state']), 'Invalid Bunny Man connection request.')


def start_google(store, google, params, redirect):
    """Only public authorization parameters survive the Google round trip."""
    validate(params, redirect)
    url, browser = google.start()
    state = fields(urlsplit(url).query)['state']
    with store.connection() as db:
        db.execute('DELETE FROM web_bunny_google WHERE expires<=?', (time.time(),))
        db.execute('INSERT INTO web_bunny_google VALUES (?,?,?,?,?)',
                   (digest(browser), digest(state), google.origin, urlencode(params), time.time()+600))
        db.commit()
    return url, browser


def google_return(store, google, state, browser, redirect):
    if not (browser and state and redirect):
        return None
    with store.connection() as db:
        row = db.execute("""DELETE FROM web_bunny_google
            WHERE browser_digest=? AND state_digest=? AND site=? AND expires>? RETURNING params""",
            (digest(browser), digest(state), google.origin, time.time())).fetchone()
        db.commit()
    if row:
        params = fields(row['params'])
        validate(params, redirect)
        return AUTHORIZE + '?' + urlencode(params)


def revoke(db, user):
    db.execute('DELETE FROM web_bunny_grants WHERE user_id=?', (user,))
    db.execute('DELETE FROM web_bunny_keys WHERE user_id=?', (user,))


def issue(db, user):
    # Exchange and manual key creation share the same one-key-per-account boundary.
    key = 'sun_read_v1_' + secrets.token_urlsafe(32)
    revoke(db, user)
    db.execute('INSERT INTO web_bunny_keys VALUES (?,?)', (user, digest(key)))
    return key


def prepare(store, session, params, redirect):
    """Bind consent to the session that actually saw the displayed account."""
    validate(params, redirect)
    if not session:
        return {'signed_in': False}
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        now = time.time()
        sid = digest(session)
        user = db.execute("""SELECT s.user_id, CASE WHEN u.password_hash='' THEN g.email
            ELSE u.username END AS username FROM web_sessions s
            LEFT JOIN account_users u ON u.id=s.user_id
            LEFT JOIN google_identities g ON g.user_id=s.user_id
            WHERE s.digest=? AND s.expires>?""", (sid, now)).fetchone()
        if not user:
            return {'signed_in': False}
        consent = secrets.token_urlsafe(32)
        db.execute("DELETE FROM web_bunny_grants WHERE expires<=? OR (session_digest=? AND stage='consent')",
                   (now, sid))
        db.execute("INSERT INTO web_bunny_grants VALUES (?, 'consent', ?, ?, ?, ?, ?, ?, ?, ?)",
                   (digest(consent), now + 600, user['user_id'], sid, CLIENT, redirect, SCOPE,
                    params['code_challenge'], params['state']))
        db.commit()
        return {'signed_in': True, 'username': user['username'] or 'Sunday account', 'consent': consent}


def decide(store, session, params, redirect):
    """A native form submission returns a 303 to the registered client, never a bearer."""
    decision = params.pop('decision', '')
    consent = params.pop('consent', '')
    validate(params, redirect)
    require(decision in ('approve', 'deny'), 'Choose a connection action.')
    if decision == 'deny':
        if consent:
            with store.connection() as db:
                db.execute("DELETE FROM web_bunny_grants WHERE digest=? AND stage='consent' AND session_digest=?",
                           (digest(consent), digest(session)))
                db.commit()
        return redirect + '?' + urlencode({'error': 'access_denied', 'state': params['state']})
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        now = time.time()
        code = secrets.token_urlsafe(32)
        updated = db.execute("""UPDATE web_bunny_grants SET stage='code', digest=?, expires=?
            WHERE digest=? AND stage='consent' AND session_digest=? AND expires>?
            AND client_id=? AND redirect_uri=? AND scope=? AND challenge=? AND state=?
            AND EXISTS (SELECT 1 FROM web_sessions s WHERE s.digest=web_bunny_grants.session_digest
                        AND s.user_id=web_bunny_grants.user_id AND s.expires>?)""",
            (digest(code), now + 90, digest(consent), digest(session), now, CLIENT, redirect,
             SCOPE, params['code_challenge'], params['state'], now))
        require(updated.rowcount == 1, 'Approval expired. Reconnect from Bunny Man.')
        db.commit()
    return redirect + '?' + urlencode({'code': code, 'state': params['state']})


def exchange(store, params, redirect):
    require(set(params) == {'grant_type', 'code', 'code_verifier', 'client_id', 'redirect_uri'},
            'invalid_request')
    require(params['grant_type'] == 'authorization_code', 'unsupported_grant_type')
    require(redirect and params['client_id'] == CLIENT and params['redirect_uri'] == redirect and
            re.fullmatch(r'[A-Za-z0-9_-]{43}', params['code']) and
            re.fullmatch(r'[A-Za-z0-9._~-]{43,128}', params['code_verifier']), 'invalid_grant')
    with store.connection() as db:
        # One transaction prevents parallel redemptions and leaves the previous key
        # intact on any validation or storage failure.
        db.execute('BEGIN IMMEDIATE')
        now = time.time()
        row = db.execute("""SELECT g.user_id, g.challenge FROM web_bunny_grants g
            JOIN web_sessions s ON s.digest=g.session_digest AND s.user_id=g.user_id
            WHERE g.digest=? AND g.stage='code' AND g.client_id=? AND g.redirect_uri=?
            AND g.scope=? AND g.expires>? AND s.expires>?""",
            (digest(params['code']), CLIENT, redirect, SCOPE, now, now)).fetchone()
        require(row and secrets.compare_digest(row['challenge'], challenge_for(params['code_verifier'])),
                'invalid_grant')
        key = issue(db, row['user_id'])
        db.commit()
    return {'access_token': key, 'token_type': 'Bearer', 'scope': SCOPE}
