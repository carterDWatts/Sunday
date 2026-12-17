// Run against tests/chat_flow_server.py on port 18799 with disposable accounts.
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');

(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try{
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
   const errors=[],posts=[];
   page.on('pageerror',err=>errors.push(err.message));
   await page.addInitScript(()=>{window.setInterval=()=>0});
   await page.goto('http://127.0.0.1:18799/__test/start?test=connection-'+engine.name()+'-'+Date.now());
   const field=page.locator('#chat-message'),send=page.locator('.send-button');
   await field.fill('Delivery during a history outage');
   await page.route('**/api/chat',route=>route.fulfill({status:503,json:{error:'History unavailable'}}));
   await page.reload({waitUntil:'domcontentloaded'});
   await page.waitForFunction(()=>typeof data!=='undefined'&&data?.account);
   if(!await field.isVisible())await page.getByRole('button',{name:'Chat',exact:true}).click();
   assert.equal(await field.inputValue(),'Delivery during a history outage');
   assert.equal(await send.isEnabled(),true,'A missing history response must not disable a configured assistant');
   assert.doesNotMatch(await page.locator('body').innerText(),/Assistant not connected/);
   await page.route('**/api/chat/send',route=>{
    posts.push(route.request().postDataJSON());
    return posts.length===1?route.abort():route.continue();
   });
   await send.tap();
   await page.waitForFunction(()=>chatOutbox().length===1&&!chatFlushes.size);
   await page.evaluate(()=>syncChat());
   assert.equal(posts.length,2,'A history failure must not block retrying a lost send');
   assert.equal(posts[0].account_id,await page.evaluate(()=>data.account.id));
   assert.deepEqual(posts[0],posts[1]);
   await page.unroute('**/api/chat');
   await page.evaluate(()=>syncChat());
   await page.evaluate(async()=>{
    for(let i=0;i<40&&!chatState.turns.some(t=>t.status==='complete');i++){
     await new Promise(resolve=>setTimeout(resolve,100));
     await syncChat();
    }
   });
   await page.locator('.chat-turn[data-status=complete]').waitFor({timeout:2000});
   assert.equal(await page.locator('.chat-turn').count(),1);
   assert.match(await page.locator('.chat-markdown').innerText(),/Reply: Delivery during a history outage/);
   assert.equal(await page.evaluate(()=>chatOutbox().length),0);
   // WebKit's network inspector can report a cached 200 even when fetch receives 304.
   await page.evaluate(()=>{
    const original=window.fetch;
    window.fetch=async(...args)=>{
     const response=await original(...args);
     if(args[0]==='/api/chat')window.pollStatus=response.status;
     return response;
    };
   });
   await page.evaluate(()=>syncChat());
   assert.equal(await page.evaluate(()=>window.pollStatus),304);
   assert.equal(await page.locator('.chat-turn').count(),1);
   let release;
   const gate=new Promise(resolve=>{release=resolve});
   await page.route('**/api/chat',async route=>{
    const history=await (await route.fetch()).json();
    history.turns[0].seq=42;
    await gate;
    await route.fulfill({json:history});
   });
   await page.reload({waitUntil:'domcontentloaded'});
   await field.waitFor({timeout:4000});
   assert.equal(await send.isEnabled(),true);
   let releaseSend;
   const sending=new Promise(resolve=>{releaseSend=resolve});
   await page.route('**/api/chat/send',async route=>{await sending;await route.continue()});
   await field.fill('New message while earlier replies load');
   await send.tap();
   await page.locator('.chat-turn[data-status=queued]').waitFor();
   await field.fill('New draft while earlier replies load');
   release();
   await page.locator('.chat-turn[data-status=complete]').waitFor();
   assert.equal(await page.locator('.chat-turn').last().locator('.chat-user').innerText(),'New message while earlier replies load');
   assert.equal(await field.inputValue(),'New draft while earlier replies load');
   await page.unroute('**/api/chat');
   releaseSend();
   await page.waitForFunction(()=>!chatFlushes.size&&!chatPollBusy);
   await page.route('**/api/state',async route=>{
    const state=await (await route.fetch()).json();
    await route.fulfill({json:{...state,chat_enabled:false}});
   });
   await page.route('**/api/chat',route=>route.fulfill({status:503,json:{error:'History unavailable'}}));
   await page.reload({waitUntil:'domcontentloaded'});
   await field.waitFor();
   assert.equal(await send.isDisabled(),true,'Unconfigured accounts still cannot send');
   assert.equal(await field.inputValue(),'New draft while earlier replies load');
   assert.deepEqual(errors,[]);
   console.log(engine.name(),'history outage, draft, send retry, single reply and unchanged poll passed');
  }finally{await browser.close()}
 }
})().catch(err=>{console.error(err);process.exitCode=1});
