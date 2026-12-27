// Run against tests/chat_flow_server.py. Never use an owner login or the system clipboard.
const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const {chromium, webkit} = require('playwright');

(async () => {
 for (const [engine,theme,width] of [[chromium,'sunday',320],[webkit,'evil-winter',393]]) {
  const browser = await engine.launch();
  try {
   const page = await browser.newPage({viewport:{width,height:760},isMobile:true,hasTouch:true});
   page.setDefaultTimeout(5000);
   await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {value:{writeText:async key=>{
     if(window.denyClipboard)throw new Error('Clipboard blocked');
     window.testKey=key;
    }}});
   });
   await page.goto('http://127.0.0.1:18799/__test/start?test=bunny-'+randomUUID()+'&theme='+theme);
   const tap = name => page.getByRole('button',{name}).click();
   await tap('Account');
   await tap('Bunny Man');
   const dialog=page.locator('#modal[open]');
   await dialog.getByText('Create read-only key').waitFor();
   assert.ok(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth&&d.scrollHeight<=d.clientHeight));
   if(process.env.BUNNY_PREVIEW)await page.screenshot({path:'runtime/bunny-'+theme+'.png'});
   await page.touchscreen.tap(4,10);
   await dialog.waitFor({state:'hidden'});
   await tap('Bunny Man');
   await tap('Create read-only key');
   await dialog.getByText('Paste in Bunny Man → Connections → Sunday').waitFor();
   assert.ok(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth&&d.scrollHeight<=d.clientHeight));
   await tap('Copy key');
   await dialog.getByText('Copied').waitFor();
   assert.ok(await page.evaluate(()=>window.testKey.startsWith('sun_read_v1_')&&
    ![document.body.innerHTML,JSON.stringify(localStorage),JSON.stringify(sessionStorage)].some(s=>s.includes(window.testKey))));
   const status = () => page.evaluate(async()=> (await fetch('/api/bunny/v1/read',{
    method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+window.testKey},
    body:JSON.stringify({action:'today'})})).status);
   assert.equal(await status(),200);
   await dialog.getByRole('button',{name:'Close'}).click();
   await tap('Bunny Man');
   await tap('Revoke access');
   await dialog.waitFor({state:'hidden'});
   assert.equal(await status(),401);
   await tap('Bunny Man');
   await dialog.getByText('Create read-only key').waitFor();
   await page.evaluate(()=>{window.denyClipboard=true});
   await tap('Create read-only key');
   await tap('Copy key');
   const fallback=page.getByLabel('Read-only key',{exact:true});
   await fallback.waitFor();
   assert.ok(await fallback.evaluate(input=>input.readOnly&&input.value.startsWith('sun_read_v1_')));
   await page.keyboard.press('Escape');
   await page.waitForFunction(()=>!document.querySelector('#modal .bunny-access input'));
   await tap('Bunny Man');
   await tap('Revoke access');
   console.log(engine.name(),theme,'create, copy, reopen, revoke passed');
  } finally { await browser.close(); }
 }
})().catch(error=>{console.error(error);process.exit(1)});
