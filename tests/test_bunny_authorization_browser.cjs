// Use the local chat_flow_server.py fixture with SUNDAY_BUNNY_REDIRECT_URI set to the test callback.
const assert = require('node:assert/strict');
const {createHash, randomBytes} = require('node:crypto');
const {chromium, webkit} = require('playwright');
const {execFileSync} = require('node:child_process');
const {mkdtempSync,readFileSync,rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const https = require('node:https');
const site = 'http://127.0.0.1:18791';
const redirect = 'https://localhost:18792/functions/v1/assistant/sunday/callback';
const endpoint = site + '/api/bunny/v1/authorize';
const verifier = randomBytes(48).toString('base64url');
const params = {
  client_id:'bunny-man', redirect_uri:redirect, scope:'sunday.read', response_type:'code',
  state:randomBytes(32).toString('base64url'), code_challenge_method:'S256',
  code_challenge:createHash('sha256').update(verifier).digest('base64url')
};
const start = endpoint + '?' + new URLSearchParams(params);

// Use a real HTTPS redirect. Chromium bypasses Playwright routes after a 303.
const callbacks = [];
const temp = mkdtempSync(tmpdir()+'/sunday-callback-');
let callbackServer;
try {
  execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-days','1',
    '-subj','/CN=localhost','-keyout','key.pem','-out','cert.pem'],{cwd:temp,stdio:'ignore'});
  callbackServer = https.createServer({key:readFileSync(temp+'/key.pem'),cert:readFileSync(temp+'/cert.pem')},(req,res)=>{
    const url=new URL(req.url,redirect);
    if(url.pathname!==new URL(redirect).pathname){res.writeHead(404).end();return}
    assert.equal(req.method,'GET');
    assert.ok(!req.headers.referer && !req.headers.cookie);
    callbacks.push(url.searchParams);
    res.writeHead(200,{'Content-Type':'text/html'}).end('<p>Callback received</p>');
  });
} finally {rmSync(temp,{recursive:true})}

(async()=>{
  await new Promise(resolve=>callbackServer.listen(18792,'127.0.0.1',resolve));
  for(const [engine, theme, width] of [[webkit,'evil-winter',390],[chromium,'sunday',320]]) {
    const browser = await engine.launch();
    try {
      const page = await browser.newPage({viewport:{width,height:740},isMobile:true,hasTouch:true,ignoreHTTPSErrors:true});
      page.setDefaultTimeout(6000);
      await page.addInitScript(value=>localStorage.setItem('sunday-theme',value),theme);
      // No callback, credential or test record leaves this fixture.
      await page.route('**/*', async route=>{
        const req=route.request();
        if(req.url().startsWith(site+'/')) {
          assert.ok(!req.url().includes('/api/state') && !req.url().includes('/api/chat'));
          return route.continue();
        }
        if(req.url().startsWith(redirect+'?')) return route.continue();
        return route.abort();
      });
      const username = 'demo-'+randomBytes(5).toString('hex');
      const password = randomBytes(24).toString('hex');
      const signup=await page.request.post(site+'/auth/signup',{
        data:{username,password}, headers:{Origin:site}
      });
      assert.equal(signup.status(),200);
      await page.context().clearCookies();
      const click = name=>page.getByRole('button',{name,exact:true}).tap();
      const preview = async stage=>{
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        if(process.env.BUNNY_PREVIEW) await page.screenshot({path:'runtime/bunny-oauth/'+theme+'-'+stage+'.png'});
      };
      const waitForCallback=()=>page.getByText('Callback received').waitFor();
      await page.goto(start);
      await page.getByLabel('Sunday username').waitFor();
      await preview('login');
      await click('Cancel');
      await waitForCallback();
      assert.deepEqual(Object.fromEntries(callbacks.pop()),{state:params.state,error:'access_denied'});
      await page.goto(start);
      await page.getByLabel('Sunday username').fill(username);
      await page.getByLabel('Password').fill(password);
      await click('Sign in');
      await page.getByText(username).waitFor();
      await preview('consent');
      assert.equal(callbacks.length,0);
      await click('Allow read-only access');
      await waitForCallback();
      const callback=callbacks.pop();
      assert.deepEqual([...callback.keys()].sort(),['code','state']);
      assert.equal(callback.get('state'),params.state);
      const form={client_id:params.client_id,redirect_uri:redirect,code:callback.get('code'),
        grant_type:'authorization_code',code_verifier:verifier};
      const result=await page.request.post(site+'/api/bunny/v1/token',{form});
      assert.equal(result.status(),200);
      const access=await result.json();
      assert.equal(access.scope,'sunday.read');
      assert.equal(access.token_type,'Bearer');
      const read=async()=> (await page.request.post(site+'/api/bunny/v1/read',{
        headers:{Authorization:'Bearer '+access.access_token},data:{action:'schema'}
      })).status();
      assert.equal(await read(),200);
      await page.goto(start);
      await page.getByText(username).waitFor();
      await click('Switch account');
      await page.getByLabel('Sunday username').waitFor();
      await click('Cancel');
      await waitForCallback();
      assert.equal(callbacks.pop().get('error'),'access_denied');
      assert.equal(await read(),200);
      console.log(engine.name(),theme,'passed sign-in, approval, exchange, returning session and cancellation');
    } finally {
      await browser.close();
    }
  }
})().catch(err=>{console.error(err);process.exitCode=1}).finally(()=>callbackServer.close());
