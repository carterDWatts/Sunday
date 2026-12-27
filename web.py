"""Authenticated website/PWA for the independent database; no Google connection."""
import argparse
import gzip
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import threading
import time
import re
import uuid
from zoneinfo import ZoneInfo
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import bodyspec
import bunny_authorization as bunny
from google_login import GoogleLogin
from native_login import NativeLogin
from chat import Chat
from grocery import Store, Invalid, require, canonical, ROOT, today, ACTIONS

STATIC=ROOT/'web'
SCHEMA='''
CREATE TABLE IF NOT EXISTS share_keys(digest TEXT PRIMARY KEY,user_id TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS agent_keys(digest TEXT PRIMARY KEY,user_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS web_bunny_keys(user_id TEXT PRIMARY KEY,digest TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS account_users(id TEXT PRIMARY KEY,username TEXT UNIQUE NOT NULL,salt TEXT NOT NULL,password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS web_owner(id INTEGER PRIMARY KEY CHECK(id=1),salt TEXT NOT NULL,password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS web_sessions(digest TEXT PRIMARY KEY,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS web_links(digest TEXT PRIMARY KEY,scope TEXT NOT NULL,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS web_attempts(bucket TEXT PRIMARY KEY,attempts INTEGER NOT NULL,reset_at REAL NOT NULL);
'''


def hash_token(value): return hashlib.sha256(value.encode()).hexdigest()
def password_hash(value,salt):
    return hashlib.scrypt(value.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,maxmem=64*1024*1024).hex()


def new_password_credentials(password):
    require(len(password)>=12,'Choose a password with at least 12 characters')
    salt=secrets.token_hex(16)
    return salt,password_hash(password,salt)


class Auth:
    def __init__(self,store):
        self.store=store
        with store.connection() as db:
            db.executescript(SCHEMA)
            db.executescript(bunny.SCHEMA)
            for table in ('web_sessions','web_links'):
                if 'user_id' not in [r[1] for r in db.execute('PRAGMA table_info('+table+')')]:
                    db.execute('ALTER TABLE '+table+" ADD COLUMN user_id TEXT NOT NULL DEFAULT 'owner'")
            if 'watch_digest' not in [r[1] for r in db.execute('PRAGMA table_info(web_sessions)')]:
                db.execute('ALTER TABLE web_sessions ADD COLUMN watch_digest TEXT')
            db.execute('CREATE UNIQUE INDEX IF NOT EXISTS web_sessions_watch ON web_sessions(watch_digest)')
            db.commit()

    def watch_access(self, session, account):
        # A paired watch gets one read-only capability tied to this login's lifetime.
        key = hmac.new(session.encode(), b'sunday/watch/nutrition/v1', hashlib.sha256).hexdigest()
        with self.store.connection() as db:
            updated = db.execute('UPDATE web_sessions SET watch_digest=? WHERE digest=? AND user_id=? AND expires>?',
                                 (hash_token(key), hash_token(session), account, time.time()))
            require(updated.rowcount == 1, 'Sign in to sync your Watch')
            db.commit()
        return {'account': account, 'key': key}

    def watch_account(self, key):
        with self.store.connection() as db:
            row = db.execute('SELECT user_id FROM web_sessions WHERE watch_digest=? AND expires>?',
                             (hash_token(key), time.time())).fetchone()
        return row[0] if row else None

    def issue(self,scope='setup',seconds=86400):
        require(scope in ('setup','pair'),'Invalid link scope')
        token=secrets.token_urlsafe(32)
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if scope=='setup':
                require(not db.execute("SELECT 1 FROM account_users WHERE id='owner'").fetchone(),'Password already configured')
                db.execute('DELETE FROM web_links WHERE scope=?',('setup',))
            db.execute('INSERT INTO web_links(digest,scope,expires) VALUES(?,?,?)',(hash_token(token),scope,time.time()+seconds))
            db.commit()
        return token

    def reset_code(self, *, session=None, account_id=None, username=None):
        # Only the local administrator supplies a username. The HTTP path always
        # derives the account from its signed-in session inside this transaction.
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if session is None:
                user=db.execute("SELECT id,username FROM account_users WHERE username=? AND password_hash<>''",
                                (username.strip().lower(),)).fetchone()
            else:
                user=db.execute("""SELECT u.id,u.username FROM web_sessions s JOIN account_users u ON u.id=s.user_id
                                   WHERE s.digest=? AND s.expires>? AND u.id=? AND u.password_hash<>''""",
                                (hash_token(session),time.time(),account_id)).fetchone()
            require(user,'Sign in to the password account you want to recover')
            code='-'.join(''.join(secrets.choice('23456789ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(4)) for _ in range(3))
            expires=time.time()+600
            db.execute("DELETE FROM web_links WHERE scope='reset' AND (user_id=? OR expires<=?)",(user['id'],time.time()))
            db.execute("INSERT INTO web_links(digest,scope,expires,user_id) VALUES(?,'reset',?,?)",
                       (hash_token(code.replace('-','')),expires,user['id']))
            db.commit()
        return {'username':user['username'],'code':code,'expires':expires}

    def rate_limit(self,bucket):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT attempts,reset_at FROM web_attempts WHERE bucket=?',(bucket,)).fetchone()
            if row and row[1]>time.time():
                require(row[0]<10,'Too many attempts. Try again in 15 minutes.')
                db.execute('UPDATE web_attempts SET attempts=attempts+1 WHERE bucket=?',(bucket,))
            else:
                db.execute('INSERT INTO web_attempts VALUES(?,?,?) ON CONFLICT(bucket) DO UPDATE SET attempts=excluded.attempts,reset_at=excluded.reset_at',(bucket,1,time.time()+900))
            db.commit()

    def login(self,body,scope):
        password=body.get('password','')
        username=body.get('username','owner').strip().lower()
        require(isinstance(password,str) and len(password)<=1024,'Invalid password')
        require(re.fullmatch(r'[a-z0-9_.-]{3,64}',username),'Use 3–64 letters, numbers, dots, underscores or hyphens for your username')
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            user=db.execute('SELECT * FROM account_users WHERE username=?',(username,)).fetchone()
            user_id=user['id'] if user else None
            if scope in ('setup','pair'):
                link=body.get('token','')
                require(isinstance(link,str) and len(link)<=200,'Invalid access link')
                row=db.execute('SELECT scope,expires,user_id FROM web_links WHERE digest=?',(hash_token(link),)).fetchone()
                require(row and row[0]==scope and row[1]>time.time(),'Access link expired or already used')
                user_id=row['user_id']
                if scope=='setup':
                    require(not db.execute('SELECT 1 FROM account_users WHERE id=?',(user_id,)).fetchone(),'Account already set up; sign in instead')
                    require(not user,'Username unavailable')
                    salt,hashed=new_password_credentials(password)
                    db.execute('INSERT INTO account_users VALUES(?,?,?,?)',(user_id,username,salt,hashed))
                db.execute('DELETE FROM web_links WHERE digest=?',(hash_token(link),))
            elif scope=='reset':
                code=body.get('code')
                require(isinstance(code,str) and len(code)<=64,'Invalid or expired reset code')
                normalized=re.sub(r'[-\s]','',code).upper()
                row=db.execute("SELECT user_id FROM web_links WHERE scope='reset' AND digest=? AND expires>?",
                               (hash_token(normalized),time.time())).fetchone()
                require(row and user and user_id==row['user_id'] and user['password_hash'],'Invalid or expired reset code')
                salt,hashed=new_password_credentials(password)
                db.execute('UPDATE account_users SET salt=?,password_hash=? WHERE id=?',(salt,hashed,user_id))
                db.execute('DELETE FROM web_links WHERE user_id=?',(user_id,))
                db.execute('DELETE FROM web_sessions WHERE user_id=?',(user_id,))
                bunny.revoke(db, user_id)
            elif scope=='signup':
                require(not user,'Username unavailable')
                salt,hashed=new_password_credentials(password)
                user_id=str(uuid.uuid4())
                # Each account gets a fresh database, never a copy of the imported owner data.
                Store(Path(self.store.path).parent/'users'/user_id/'health.sqlite')
                db.execute('INSERT INTO account_users VALUES(?,?,?,?)',(user_id,username,salt,hashed))
            else:
                hashed=password_hash(password,user['salt'] if user else '0'*32)
                require(user and hmac.compare_digest(hashed,user['password_hash']),'Incorrect username or password')
            session=secrets.token_urlsafe(32)
            db.execute('DELETE FROM web_sessions WHERE expires<?',(time.time(),))
            db.execute('INSERT INTO web_sessions(digest,expires,user_id) VALUES(?,?,?)',(hash_token(session),time.time()+30*86400,user_id))
            db.commit()
            return session

    def account(self,token):
        with self.store.connection() as db:
            row=db.execute('SELECT user_id FROM web_sessions WHERE digest=? AND expires>?',(hash_token(token),time.time())).fetchone()
            if not row:return None
            user=db.execute("SELECT username,password_hash<>'' AS has_password FROM account_users WHERE id=?",(row['user_id'],)).fetchone()
            return {'id':row['user_id'],'username':user[0] if user else 'Account setup','has_password':bool(user and user['has_password'])}

    def user_store(self,token):
        account=self.account(token)
        require(account,'Sign in to continue')
        return self.account_store(account['id'])

    def account_store(self,user_id,*,read_only=False):
        if user_id=='owner':
            return Store(self.store.path,read_only=True) if read_only else self.store
        return Store(Path(self.store.path).parent/'users'/user_id/'health.sqlite',read_only=read_only)

    def bunny_access(self, session, body):
        require(set(body) == {'account_id', 'mode'} and body['mode'] in ('status', 'issue', 'revoke'),
                'Choose a Bunny Man connection action.')
        account = body['account_id']
        with self.store.connection() as db:
            db.execute('BEGIN' if body['mode'] == 'status' else 'BEGIN IMMEDIATE')
            require(isinstance(account, str) and db.execute(
                'SELECT 1 FROM web_sessions WHERE digest=? AND user_id=? AND expires>?',
                (hash_token(session), account, time.time())).fetchone(), 'Reopen your account settings.')
            if body['mode'] == 'issue':
                key = bunny.issue(db, account)
                db.commit()
                return {'enabled': True, 'key': key}
            if body['mode'] == 'revoke':
                bunny.revoke(db, account)
                db.commit()
                return {'enabled': False}
            return {'enabled': bool(db.execute('SELECT 1 FROM web_bunny_keys WHERE user_id=?',
                                               (account,)).fetchone())}

    def bunny_store(self, authorization):
        if not re.fullmatch(r'Bearer sun_read_v1_[A-Za-z0-9_-]{43}', authorization):
            return None
        with self.store.connection() as db:
            row = db.execute('SELECT user_id FROM web_bunny_keys WHERE digest=?',
                             (hash_token(authorization[7:]),)).fetchone()
        return self.account_store(row[0], read_only=True) if row else None

    def issue_agent_key(self,token):
        account=self.account(token);require(account,'Sign in first')
        key=secrets.token_urlsafe(40)
        with self.store.connection() as db:
            db.execute('DELETE FROM agent_keys WHERE user_id=?',(account['id'],))
            db.execute('INSERT INTO agent_keys VALUES(?,?)',(hash_token(key),account['id']));db.commit()
        return key

    def agent_store(self,key):
        with self.store.connection() as db:
            row=db.execute('SELECT user_id FROM agent_keys WHERE digest=?',(hash_token(key),)).fetchone()
            if not row:return None
        return self.store if row[0]=='owner' else Store(Path(self.store.path).parent/'users'/row[0]/'health.sqlite')

    def share_key(self,token,revoke=False):
        account=self.account(token);require(account,'Sign in first')
        key=secrets.token_urlsafe(40)
        with self.store.connection() as db:
            db.execute('DELETE FROM share_keys WHERE user_id=?',(account['id'],))
            if not revoke:db.execute('INSERT INTO share_keys VALUES(?,?)',(hash_token(key),account['id']))
            db.commit()
        return {'revoked':True} if revoke else {'key':key}

    def share_account(self,key):
        if not key or len(key)>200:return None
        with self.store.connection() as db:
            row=db.execute('SELECT user_id FROM share_keys WHERE digest=?',(hash_token(key),)).fetchone()
        if not row:return None
        account=row['user_id']
        return account,(self.store if account=='owner' else Store(Path(self.store.path).parent/'users'/account/'health.sqlite'))

    def valid(self,token):
        with self.store.connection() as db:
            row=db.execute('SELECT expires FROM web_sessions WHERE digest=?',(hash_token(token),)).fetchone()
            return bool(row and row[0]>time.time())

    def logout(self,token):
        with self.store.connection() as db:
            db.execute('DELETE FROM web_sessions WHERE digest=?',(hash_token(token),));db.commit()


def browser_hosts(primary, aliases):
    hosts = {urlsplit(primary).netloc.lower(): primary}
    for value in aliases:
        parsed = urlsplit(value)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None or
                parsed.netloc != parsed.hostname or value != 'https://' + parsed.hostname or
                not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]*[a-z0-9])?', parsed.hostname)):
            raise ValueError('Browser aliases must be exact HTTPS hostnames')
        hosts[parsed.netloc] = value
    return hosts


def make_server(store,host,port,origin,admin_token,dev=False,*,browser_aliases=()):
    bunny_slots = threading.BoundedSemaphore(2)
    bunny_redirect = bunny.registered_redirect(os.getenv('SUNDAY_BUNNY_REDIRECT_URI', ''))
    hosts=browser_hosts(origin,browser_aliases)
    revision=os.getenv('SUNDAY_SOURCE_REVISION')
    if revision and not re.fullmatch(r'[0-9a-f]{40}',revision):
        raise ValueError('Invalid release revision')
    auth=Auth(store)
    from chat_jobs import ChatJobs
    from push import PushService
    push=PushService(store)
    chat_jobs=ChatJobs(store,notifier=push)
    google_by_origin={site:GoogleLogin(auth,site,os.getenv('GOOGLE_CLIENT_ID',''),os.getenv('GOOGLE_CLIENT_SECRET',''))
                      for site in hosts.values()}
    native=NativeLogin(auth)
    from strava_sync import StravaSync
    strava=StravaSync(store,os.getenv('SUNDAY_STRAVA_CONFIG_FILE'))
    from cardio_coach import CardioCoach
    coach=CardioCoach(store,notifier=push)
    cookie_name='sunday-dev' if dev else '__Host-sunday'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send(self,code,data,ctype='application/json; charset=utf-8',cookie=None,*,consent_page=False):
            if self.path=='/api/share/incoming' and isinstance(data,dict) and data.get('error'):
                data={**data,'message':'Could not send to Sunday: '+data['error']}
            if not isinstance(data,bytes): data=canonical(data).encode()
            # History is authenticated and account-specific. Revalidate only after building
            # the current view, including job transitions, edits and saved actions.
            history=code==200 and self.path=='/api/chat'
            compressible=history or (code==200 and self.path=='/api/state')
            if history:
                etag='W/"'+hashlib.sha256(data).hexdigest()+'"'
                if self.headers.get('If-None-Match')==etag:
                    code,data=304,b''
            encodings={value.strip().lower() for value in self.headers.get('Accept-Encoding','').split(',')}
            compressed=compressible and len(data)>1024 and 'gzip' in encodings
            if compressed:data=gzip.compress(data,compresslevel=4)
            self.send_response(code)
            if history:self.send_header('ETag',etag)
            if compressible:self.send_header('Vary','Accept-Encoding')
            if compressed:self.send_header('Content-Encoding','gzip')
            self.send_header('Content-Type',ctype)
            if self.path=='/share-with-sunday.shortcut':self.send_header('Content-Disposition','attachment; filename="Share with Sunday.shortcut"')
            if code!=304:self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store' if self.path.startswith(('/api','/auth','/action')) else 'no-cache')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            # A native form POST needs its Origin header. The callback gets no referrer.
            self.send_header('Referrer-Policy','same-origin' if consent_page else 'no-referrer')
            forms = "'self'" + (' ' + bunny_redirect if consent_page else '')
            self.send_header('Content-Security-Policy',f"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action {forms}; frame-ancestors 'none'")
            self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
            if not dev:self.send_header('Strict-Transport-Security','max-age=31536000')
            if cookie:self.send_header('Set-Cookie',cookie)
            self.end_headers();self.wfile.write(data)
        def browser_origin(self):
            # Only a configured public Host selects another origin. Local callers keep the primary one.
            return hosts.get(self.headers.get('Host','').lower(),origin)
        def session(self):
            c=SimpleCookie()
            try:c.load(self.headers.get('Cookie',''))
            except Exception:return ''
            return c[cookie_name].value if cookie_name in c else ''
        def cookie(self,value,age=30*86400):
            return f'{cookie_name}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'+('' if dev else '; Secure')
        def google_cookie(self,value,age=600):
            name='sunday-oauth-dev' if dev else '__Host-sunday-oauth'
            return f'{name}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}'+('' if dev else '; Secure')
        def native_token(self):
            cookies=SimpleCookie()
            try:cookies.load(self.headers.get('Cookie',''))
            except Exception:return ''
            name='sunday-native-dev' if dev else '__Host-sunday-native'
            return cookies[name].value if name in cookies else ''
        def native_cookie(self,value,age=600):
            name='sunday-native-dev' if dev else '__Host-sunday-native'
            return f'{name}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}'+('' if dev else '; Secure')
        def redirect(self,url,cookies=()):
            self.send_response(303);self.send_header('Location',url)
            self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
            for cookie in cookies:self.send_header('Set-Cookie',cookie)
            self.send_header('Content-Length','0');self.end_headers()
        def do_GET(self):
            google=google_by_origin[self.browser_origin()]
            path=urlsplit(self.path).path
            if path == bunny.AUTHORIZE:
                if not bunny_redirect:
                    return self.send(503, {'error': 'Connection unavailable.'})
                try:
                    bunny.validate(bunny.fields(urlsplit(self.path).query), bunny_redirect)
                except Invalid:
                    return self.send(400, b'Invalid connection link. Reconnect from Bunny Man.', 'text/plain; charset=utf-8')
                return self.send(200, (ROOT/'bunny_connect/index.html').read_bytes(),
                                 'text/html; charset=utf-8', consent_page=True)
            if path in (bunny.AUTHORIZE+'.js', bunny.AUTHORIZE+'.css'):
                name = path.rsplit('/', 1)[1]
                return self.send(200, (ROOT/'bunny_connect'/name).read_bytes(), mimetypes.guess_type(name)[0])
            if path == '/auth/bodyspec/authorize':
                try:
                    return self.redirect(bodyspec.authorize_url(self.browser_origin(), parse_qs(urlsplit(self.path).query)))
                except Invalid as error:
                    return self.send(400, {'error': str(error)})
            if path == bodyspec.CALLBACK:
                try:
                    return self.redirect(bodyspec.callback_target(parse_qs(urlsplit(self.path).query)))
                except Invalid as error:
                    return self.send(400, {'error': str(error)})
            if path==strava.webhook_path():
                try:return self.send(200,strava.challenge(parse_qs(urlsplit(self.path).query)))
                except Invalid:return self.send(403,{'error':'Invalid Strava verification'})
            if path=='/auth/options':return self.send(200,{'google':google.enabled,'native_login':native.pending(self.native_token())})
            if path=='/auth/native/start':
                try:
                    auth.rate_limit('native-start')
                    q=parse_qs(urlsplit(self.path).query)
                    token=native.start(q.get('challenge',[''])[0],q.get('state',[''])[0])
                    return self.redirect('/',[self.native_cookie(token)])
                except (Invalid,ValueError,TypeError) as e:return self.send(400,{'error':str(e)})
            if path=='/auth/native/finish':
                try:return self.redirect(native.finish(self.native_token(),self.session()),[self.native_cookie('',0)])
                except Invalid:return self.redirect('/#native_error=1',[self.native_cookie('',0)])
            if path=='/auth/google/callback':
                approval = None
                try:
                    require(google.enabled,'Google sign-in is not configured')
                    q=parse_qs(urlsplit(self.path).query);cookies=SimpleCookie();cookies.load(self.headers.get('Cookie',''))
                    name='sunday-oauth-dev' if dev else '__Host-sunday-oauth'
                    browser=cookies[name].value if name in cookies else ''
                    state=q.get('state',[''])[0]
                    approval=bunny.google_return(auth.store,google,state,browser,bunny_redirect)
                    token=google.finish(state,browser,q.get('code',[''])[0])
                    return self.redirect(approval or '/', [self.cookie(token),self.google_cookie('',0)])
                except Exception:
                    return self.redirect((approval or '/')+'#google_error=1',[self.google_cookie('',0)])
            if path=='/health':return self.send(200,{'ok':True,'revision':revision})
            if path == '/api/watch/nutrition':
                scheme, _, key = self.headers.get('Authorization', '').partition(' ')
                account = auth.watch_account(key) if scheme == 'Bearer' and key else None
                if not account: return self.send(401, {'error': 'Reconnect your Watch'})
                personal = auth.account_store(account)
                with personal.connection() as db:
                    db.execute('BEGIN')
                    day = personal.current_day(db)
                    daily = personal.do_daily(db, {'date': day}) or {}
                    settings = personal.get(db, 'meta', 'settings', {})
                    goals = {**settings, **personal.do_nutrition_targets(db, {})['days'].get(day, {})}
                    summary = {'account': account, 'day': day, 'timeZone': settings.get('timezone', 'UTC'),
                               'dark': settings.get('theme') == 'evil-winter',
                               'calories': daily.get('calories') or 0, 'protein': daily.get('protein_g') or 0,
                               'calorieGoal': goals.get('calorie_goal'), 'proteinGoal': goals.get('protein_goal_g')}
                return self.send(200, summary)
            if path == '/api/chat/notification-reply':
                scheme, _, ticket = self.headers.get('Authorization', '').partition(' ')
                envelope = push.encrypted_reply(ticket) if scheme == 'Bearer' else None
                return self.send(200, envelope) if envelope else self.send(404, {'error': 'Reply unavailable'})
            if path=='/api/chat/attachment':
                if not auth.valid(self.session()):return self.send(401,{'error':'Sign in to continue'})
                from attachments import get,decode
                try:
                    query = parse_qs(urlsplit(self.path).query)
                    store = auth.user_store(self.session())
                    aid = query.get('id',[''])[0]
                    if 'page' in query:
                        page = int(query['page'][0])
                        require(aid.startswith('pdf-') and 1 <= page <= 12, 'Invalid PDF page')
                        with store.connection() as db:
                            result = db.execute("SELECT json_extract(body, ?) FROM documents WHERE kind='chat_attachment' AND id=?",
                                                (f'$.pages[{page-1}]', aid)).fetchone()
                        if not result or not result[0]:
                            return self.send(404, {'error':'Page unavailable'})
                        photo = json.loads(result[0])
                    else:
                        photo=get(store,[aid])[0]
                    return self.send(200,decode(photo),photo['mime'])
                except Exception:return self.send(404,{'error':'Photo unavailable'})
            if path=='/api/chat':
                account=auth.account(self.session())
                if not account:return self.send(401,{'error':'Sign in to continue'})
                history=Chat(auth.account_store(account['id']),account['id']).history()
                return self.send(200,{**history,'account_id':account['id']})
            if path=='/api/endurance':
                if not auth.valid(self.session()):return self.send(401,{'error':'Sign in to continue'})
                return self.send(200,auth.user_store(self.session()).dispatch('endurance',{}))
            if path=='/api/strava':
                if not auth.valid(self.session()):return self.send(401,{'error':'Sign in to continue'})
                return self.send(200,strava.view(auth.account(self.session())['id']))
            if path=='/api/state':
                if not auth.valid(self.session()):return self.send(401,{'error':'Sign in to continue'})
                user_store=auth.user_store(self.session())
                with user_store.connection() as db:
                    # One read transaction gives the page a consistent snapshot.
                    db.execute('BEGIN')
                    result=user_store.dashboard(db)
                    result['account']=auth.account(self.session())
                result['today']=datetime.now(ZoneInfo(result['settings'].get('timezone','UTC'))).date().isoformat()
                # A failed chat history download must not disable an otherwise available composer.
                try:result['chat_enabled']=Chat(user_store,result['account']['id']).enabled
                except (OSError,ValueError,AttributeError):pass  # Keep the dashboard usable during a configuration outage.
                result['bodyspec'] = bodyspec.view(user_store)
                result['strava']=strava.view(result['account']['id'])
                return self.send(200,result)
            if path.startswith(('/api/','/auth/')):return self.send(404,{'error':'Not found'})
            # Only the explicitly bundled static directory is reachable.
            files={'/body-scans.js':'body-scans.js','/bodyspec.js':'bodyspec.js','/endurance.js':'endurance.js','/strava.js':'strava.js','/strength-benchmarks.js':'strength-benchmarks.js','/strength-benchmarks-data.js':'strength-benchmarks-data.js','/':'index.html','/index.html':'index.html','/appearance.js':'appearance.js','/voice.js':'voice.js','/dialogs.js':'dialogs.js','/app.js':'app.js','/offline.js':'offline.js','/workout-native.js':'workout-native.js','/workout-state.js':'workout-state.js','/workout-finish.js':'workout-finish.js','/set-tools.js':'set-tools.js','/workout-order.js':'workout-order.js','/templates.js':'templates.js','/program-paths.js':'program-paths.js','/programs.js':'programs.js','/progression.js':'progression.js','/style.css':'style.css',
                   '/manifest.webmanifest':'manifest.webmanifest','/sw.js':'sw.js','/rest-complete.wav':'rest-complete.wav','/icon.svg':'icon.svg',
                   '/icon-192.png':'icon-192.png','/icon-512.png':'icon-512.png','/apple-touch-icon.png':'apple-touch-icon.png'}
            if path not in files:return self.send(404,{'error':'Not found'})
            f=STATIC/files[path]
            if not f.is_file():return self.send(404,{'error':'Not found'})
            ctype='application/octet-stream' if f.suffix=='.shortcut' else 'application/manifest+json' if f.suffix=='.webmanifest' else (mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
            return self.send(200,f.read_bytes(),ctype)
        def bunny_read(self):
            from bunny_read import read
            reader = auth.bunny_store(self.headers.get('Authorization', ''))
            if not reader:
                return self.send(401, {'error': 'Bunny Man access is disabled or the key has changed.'})
            if self.headers.get_content_type() != 'application/json':
                return self.send(415, {'error': 'JSON required'})
            size = int(self.headers.get('Content-Length', '0'))
            require(0 < size <= 48_000, 'Invalid request size')
            self.connection.settimeout(8)
            body = json.loads(self.rfile.read(size))
            require(isinstance(body, dict), 'Expected a JSON object')
            if not bunny_slots.acquire(blocking=False):
                return self.send(429, {'error': 'Sunday is busy. Retry shortly.'})
            try:
                result = read(reader, body)
            except Invalid as exc:
                return self.send(400, {'error': str(exc)})
            except Exception:
                return self.send(503, {'error': 'Sunday data is unavailable.'})
            finally:
                bunny_slots.release()
            return self.send(200, result)

        def bunny_form(self, path):
            if not bunny_redirect:
                return self.send(503, {'error': 'temporarily_unavailable'})
            if path == bunny.AUTHORIZE and self.headers.get_all('Origin') != [self.browser_origin()]:
                return self.send(403, {'error': 'Origin not allowed'})
            if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                return self.send(415, {'error': 'invalid_request'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                require(self.path == path and 0 < size <= 8192, 'invalid_request')
                self.connection.settimeout(8)
                params = bunny.fields(self.rfile.read(size).decode('ascii'))
            except (Invalid, ValueError):
                return self.send(400, {'error': 'invalid_request'})
            if path == bunny.TOKEN:
                try:
                    return self.send(200, bunny.exchange(auth.store, params, bunny_redirect))
                except Invalid as error:
                    return self.send(400, {'error': str(error)})
            try:
                google = google_by_origin[self.browser_origin()]
                if params.get('decision') == 'google':
                    del params['decision']
                    auth.rate_limit('google-start')
                    url, browser = bunny.start_google(auth.store, google, params, bunny_redirect)
                    return self.send(200, {'url': url}, cookie=self.google_cookie(browser))
                if params.get('decision') == 'prepare':
                    del params['decision']
                    info = bunny.prepare(auth.store, self.session(), params, bunny_redirect)
                    return self.send(200, {**info, 'google': google.enabled})
                return self.redirect(bunny.decide(auth.store, self.session(), params, bunny_redirect))
            except Invalid:
                return self.send(400, b'Approval expired. Reconnect from Bunny Man.', 'text/plain; charset=utf-8')

        def do_POST(self):
            try:
                path=urlsplit(self.path).path
                if path in (bunny.AUTHORIZE, bunny.TOKEN):
                    return self.bunny_form(path)
                if path=='/api/bunny/v1/read':
                    return self.bunny_read()
                if path==strava.webhook_path():
                    require(self.headers.get('Content-Type','').split(';')[0]=='application/json','JSON required')
                    size=int(self.headers.get('Content-Length','0'))
                    require(0<size<=4096,'Invalid Strava event size')
                    self.connection.settimeout(2)
                    return self.send(200,strava.webhook(json.loads(self.rfile.read(size))))
                if path.startswith('/api/share/'):
                    return self.send(410,{'error':'Shortcut sharing has been retired. Upload attachments directly in Sunday chat.'})
                admin=bool(admin_token) and hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+admin_token)
                bearer=self.headers.get('Authorization','').removeprefix('Bearer ')
                agent_store=store if admin else auth.agent_store(bearer)
                if path=='/api/share/incoming':
                    shared=auth.share_account(bearer)
                    if not shared:return self.send(401,{'error':'Sharing is disconnected. Set it up again in Sunday → Account.'})
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send(415,{'error':'JSON required'})
                elif path=='/action':
                    if not agent_store:return self.send(401,{'error':'Unauthorized'})
                else:
                    if self.headers.get_all('Origin')!=[self.browser_origin()]:return self.send(403,{'error':'Origin not allowed'})
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send(415,{'error':'JSON required'})
                size=int(self.headers.get('Content-Length','0'))
                require(0<size<=(14_000_000 if path in ('/api/chat/upload','/api/share/incoming') else 200_000),'Invalid request size')
                self.connection.settimeout(10)
                body=json.loads(self.rfile.read(size))
                require(isinstance(body,dict),'Expected a JSON object')
                if path=='/auth/native/exchange':
                    auth.rate_limit('native-exchange')
                    session=native.exchange(body.get('code'),body.get('verifier'))
                    return self.send(200,{'ok':True},cookie=self.cookie(session))
                if path=='/api/share/incoming':
                    auth.rate_limit('share:'+shared[0])
                    from share import receive
                    return self.send(202,receive(shared[1],shared[0],chat_jobs,body))
                if path=='/auth/google/start':
                    auth.rate_limit('google-start')
                    url,browser=google_by_origin[self.browser_origin()].start(self.session(),body.get('setup_token',''),body.get('link') is True)
                    return self.send(200,{'url':url},cookie=self.google_cookie(browser))
                if path in ('/auth/login','/auth/setup','/auth/pair','/auth/signup','/auth/reset'):
                    # Global single-user rate limit cannot be bypassed by spoofed proxy headers.
                    auth.rate_limit('password-reset' if path=='/auth/reset' else 'auth')
                    session=auth.login(body,path.rsplit('/',1)[1])
                    return self.send(200,{'ok':True},cookie=self.cookie(session))
                if path!='/action' and not auth.valid(self.session()):return self.send(401,{'error':'Sign in to continue'})
                if path=='/api/account/bunny':
                    return self.send(200,auth.bunny_access(self.session(),body))
                if path=='/api/account/reset-code':
                    return self.send(200,auth.reset_code(session=self.session(),account_id=body.get('account_id')))
                if path == '/api/watch/access':
                    return self.send(200, auth.watch_access(self.session(), body.get('account_id')))
                if path=='/api/endurance/preview':
                    require(isinstance(body.get('plan'),dict),'Choose a running goal')
                    return self.send(200,auth.user_store(self.session()).dispatch('endurance_preview',body))
                if path=='/api/endurance/action':
                    from endurance import WRITE_ACTIONS
                    require(body.get('account_id')==auth.account(self.session())['id'],'Account changed. Reopen Cardio.')
                    require(body.get('action') in WRITE_ACTIONS,'Unsupported Cardio action')
                    result=auth.user_store(self.session()).dispatch(body['action'],body.get('args',{}))
                    return self.send(200,{'result':result})
                if path in ('/api/bodyspec/start', '/api/bodyspec/finish', '/api/bodyspec/disconnect'):
                    session = self.session()
                    user_store = auth.user_store(session)
                    if path.endswith('/finish'):
                        bodyspec.finish(user_store, session, body.get('state'), body.get('code'))
                    else:
                        require(body.get('account_id') == auth.account(session)['id'], 'Account changed. Reopen Sunday.')
                        if path.endswith('/start'):
                            return self.send(200, {'url': bodyspec.start(user_store, self.browser_origin(), session, body.get('native') is True)})
                        bodyspec.disconnect(user_store)
                    return self.send(200, bodyspec.view(user_store))
                if path=='/api/strava/sync':
                    account=auth.account(self.session())['id']
                    require(body.get('account_id')==account,'Account changed. Reopen Sunday before syncing.')
                    return self.send(202,strava.schedule(account))
                if path=='/api/share/key':
                    return self.send(200,auth.share_key(self.session(),body.get('revoke') is True))
                if path=='/api/chat/upload':
                    from attachments import upload
                    return self.send(200,upload(auth.user_store(self.session()),body))
                if path=='/api/voice/speech':
                    from voice import reply_audio
                    return self.send(200,reply_audio(auth.user_store(self.session()),body))
                if path in ('/api/chat/send','/api/chat/cancel'):
                    account = auth.account(self.session())['id']
                    if 'account_id' in body:
                        require(body['account_id'] == account, 'Account changed. Reopen Sunday on your iPhone.')
                    if path=='/api/chat/cancel':
                        return self.send(200,chat_jobs.cancel(auth.user_store(self.session()),account,body.get('request_id')))
                    return self.send(202,chat_jobs.enqueue(auth.user_store(self.session()),account,body))
                if path=='/api/chat/device':
                    return self.send(200,push.register(self.session(),auth.account(self.session())['id'],body))
                if path=='/api/chat/read':
                    return self.send(200,push.read(auth.user_store(self.session()),body))
                if path in ('/api/chat/review','/api/chat/undo'):
                    import account_changes
                    account=auth.account(self.session())['id']
                    require(account==body.get('account_id'),'Account changed. Reopen Sunday.')
                    store=auth.account_store(account)
                    turn_id=body.get('turn_id')
                    require(isinstance(turn_id,str) and turn_id,'Choose a message')
                    if path.endswith('/undo'):
                        return self.send(200,account_changes.commit(store,turn_id,undo=True))
                    with store.connection() as db:
                        journal=store.get(db,account_changes.JOURNAL,turn_id)
                        require(journal,'This preview is no longer available')
                        return self.send(200,{'changes':journal['changes']})
                if path=='/api/chat/accept':
                    if 'account_id' in body:
                        require(auth.account(self.session())['id']==body['account_id'],'Account changed. Reopen Sunday.')
                    return self.send(200,Chat(auth.user_store(self.session()),auth.account(self.session())['id']).accept(body.get('turn_id')))
                if path=='/api/agent-key':
                    return self.send(200,{'key':auth.issue_agent_key(self.session())})
                if path=='/auth/logout':
                    push.unregister(self.session());auth.logout(self.session());return self.send(200,{'ok':True},cookie=self.cookie('',0))
                if path in ('/api/action','/action'):
                    action=body['action']
                    if path=='/api/action':
                        if 'account_id' in body:require(body['account_id']==auth.account(self.session())['id'],'Account changed. Reopen Sunday before syncing.')
                        require(action not in ('catalogue_import','source','history','export'),'Use the agent interface for archived records')
                    return self.send(200,{'result':(agent_store if path=='/action' else auth.user_store(self.session())).dispatch(action,body.get('args',{}))})
                return self.send(404,{'error':'Not found'})
            except (Invalid,ValueError,TypeError,KeyError) as e:
                return self.send(400,{'error':str(e)})
            except Exception:
                return self.send(500,{'error':'Could not confirm that change. Refresh before trying again.'})
    server=ThreadingHTTPServer((host,port),Handler)
    server.push=push
    server.chat_jobs=chat_jobs
    server.auth=auth
    server.google=google_by_origin[origin]
    server.native=native
    server.strava=strava
    server.cardio_coach=coach
    original_close=server.server_close
    def close():
        coach.close();strava.close();push.close();original_close()
    server.server_close=close
    coach.start();strava.start()
    return server


if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument('--db',default=os.getenv('GROCERY_DB',str(ROOT/'runtime/health.sqlite')))
    p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8766)
    p.add_argument('--origin',default=os.getenv('PUBLIC_ORIGIN','http://localhost:8766'))
    p.add_argument('--dev',action='store_true');recovery=p.add_mutually_exclusive_group()
    recovery.add_argument('--issue-link',choices=['setup','pair'])
    recovery.add_argument('--issue-reset-code',metavar='USERNAME',help='Issue a 10-minute password reset code')
    a=p.parse_args();store=Store(a.db)
    if a.issue_reset_code:
        print(Auth(store).reset_code(username=a.issue_reset_code)['code'])
    elif a.issue_link:
        token=Auth(store).issue(a.issue_link,86400 if a.issue_link=='setup' else 600)
        print(a.origin+'/#'+a.issue_link+'='+token)
    else:
        aliases=os.getenv('SUNDAY_BROWSER_ORIGINS','').split()
        make_server(store,a.host,a.port,a.origin,os.getenv('GROCERY_TOKEN',''),a.dev,browser_aliases=aliases).serve_forever()
