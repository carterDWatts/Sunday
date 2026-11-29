"""Google authorization-code login. Tokens are obtained only over backend TLS."""
import base64
import hashlib
import json
import secrets
import time
import uuid
import urllib.parse
import urllib.request
from pathlib import Path
from grocery import Store, require

SCHEMA='''
CREATE TABLE IF NOT EXISTS google_identities(subject TEXT PRIMARY KEY,user_id TEXT UNIQUE NOT NULL,email TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS google_flows(state_hash TEXT PRIMARY KEY,browser_hash TEXT NOT NULL,nonce TEXT NOT NULL,verifier TEXT NOT NULL,user_id TEXT,setup_hash TEXT,expires REAL NOT NULL);
'''
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def b64(s):return base64.urlsafe_b64encode(s).decode().rstrip('=')

class GoogleLogin:
    def __init__(self,auth,origin,client_id='',client_secret=''):
        self.auth=auth;self.origin=origin;self.client_id=client_id;self.client_secret=client_secret
        with auth.store.connection() as db:db.executescript(SCHEMA)
    @property
    def enabled(self):return bool(self.client_id and self.client_secret)
    @property
    def callback(self):return self.origin+'/auth/google/callback'
    def start(self,session='',setup_token='',link=False):
        require(self.enabled,'Google sign-in is not configured yet')
        account=self.auth.account(session) if link else None
        require(not link or account,'Sign in before linking Google')
        state=secrets.token_urlsafe(32);browser=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
        setup_hash=digest(setup_token) if setup_token else None
        with self.auth.store.connection() as db:
            if setup_hash:
                row=db.execute("SELECT user_id FROM web_links WHERE digest=? AND scope='setup' AND expires>?",(setup_hash,time.time())).fetchone()
                require(row,'Setup link expired or used')
                require(not account,'Choose setup or account linking')
                user_id=row['user_id']
            else:user_id=account['id'] if account else None
            db.execute('DELETE FROM google_flows WHERE expires<?',(time.time(),))
            db.execute('INSERT INTO google_flows VALUES(?,?,?,?,?,?,?)',(digest(state),digest(browser),nonce,verifier,user_id,setup_hash,time.time()+600));db.commit()
        query=urllib.parse.urlencode({'client_id':self.client_id,'redirect_uri':self.callback,'response_type':'code','scope':'openid email profile','state':state,'nonce':nonce,'code_challenge':b64(hashlib.sha256(verifier.encode()).digest()),'code_challenge_method':'S256','prompt':'select_account'})
        return 'https://accounts.google.com/o/oauth2/v2/auth?'+query,browser
    def exchange(self,code,flow):
        payload=urllib.parse.urlencode({'client_id':self.client_id,'client_secret':self.client_secret,'redirect_uri':self.callback,'grant_type':'authorization_code','code':code,'code_verifier':flow['verifier']}).encode()
        req=urllib.request.Request('https://oauth2.googleapis.com/token',data=payload,headers={'Content-Type':'application/x-www-form-urlencoded'})
        with urllib.request.urlopen(req,timeout=15) as r:tokens=json.load(r)
        # This ID token comes directly from Google's authenticated TLS token endpoint,
        # never from a client-supplied JWT. Still validate all binding claims.
        part=tokens['id_token'].split('.')[1];claims=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)))
        require(claims.get('iss') in ('https://accounts.google.com','accounts.google.com'),'Invalid issuer')
        require(claims.get('aud')==self.client_id and claims.get('azp',self.client_id)==self.client_id,'Invalid audience')
        require(float(claims.get('exp',0))>time.time(),'Expired identity')
        require(claims.get('nonce')==flow['nonce'],'Invalid nonce')
        require(claims.get('email_verified') is True and isinstance(claims.get('sub'),str) and claims['sub'],'Verified Google identity required')
        require(isinstance(claims.get('email'),str) and claims['email'],'Email required')
        return claims
    def finish(self,state,browser,code):
        require(state and browser and code,'Google sign-in was cancelled or incomplete')
        with self.auth.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM google_flows WHERE state_hash=?',(digest(state),)).fetchone()
            require(row and row['expires']>time.time() and secrets.compare_digest(row['browser_hash'],digest(browser)),'Sign-in expired or browser did not match. Try again.')
            flow=dict(row);db.execute('DELETE FROM google_flows WHERE state_hash=?',(digest(state),));db.commit()
        claims=self.exchange(code,flow)
        with self.auth.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            identity=db.execute('SELECT user_id FROM google_identities WHERE subject=?',(claims['sub'],)).fetchone()
            target=flow['user_id']
            if identity:
                require(not target or target==identity[0],'This Google account is already linked to a different account')
                user_id=identity[0]
            else:
                user_id=target or str(uuid.uuid4())
                require(not db.execute('SELECT 1 FROM google_identities WHERE user_id=?',(user_id,)).fetchone(),'This account already has a Google identity linked')
                if flow['setup_hash']:
                    link=db.execute("SELECT user_id FROM web_links WHERE digest=? AND scope='setup' AND expires>?",(flow['setup_hash'],time.time())).fetchone()
                    require(link and link[0]==user_id,'Setup link expired or used')
                    require(not db.execute('SELECT 1 FROM account_users WHERE id=?',(user_id,)).fetchone(),'Account already claimed')
                    db.execute('DELETE FROM web_links WHERE digest=?',(flow['setup_hash'],))
                if not db.execute('SELECT 1 FROM account_users WHERE id=?',(user_id,)).fetchone():
                    if user_id!='owner':Store(Path(self.auth.store.path).parent/'users'/user_id/'health.sqlite')
                    # Empty hash deliberately prevents password login for Google-only accounts.
                    db.execute('INSERT INTO account_users VALUES(?,?,?,?)',(user_id,'google-'+uuid.uuid4().hex,secrets.token_hex(16),''))
                db.execute('INSERT INTO google_identities VALUES(?,?,?)',(claims['sub'],user_id,claims['email']))
            session=secrets.token_urlsafe(32)
            db.execute('INSERT INTO web_sessions(digest,expires,user_id) VALUES(?,?,?)',(digest(session),time.time()+30*86400,user_id));db.commit()
        return session
