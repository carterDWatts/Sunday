const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const gate=()=>{let release;return {promise:new Promise(r=>release=r),release:()=>release()}};
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();
 try{
  const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>window.setInterval=()=>0);
  await page.route('**/api/chat/attachment?*',route=>route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC4kAAAAASUVORK5CYII=','base64')}));
  let history={enabled:true,turns:[]},readGate=null,sendGate=null,sendMode='accept',posts=[];
  await page.route('**/api/chat',async route=>{const snapshot=structuredClone(history),held=readGate;readGate=null;if(held)await held.promise;await route.fulfill({json:snapshot})});
  await page.route('**/api/chat/send',async route=>{const body=route.request().postDataJSON();posts.push(body);if(sendGate)await sendGate.promise;if(sendMode==='network')return route.abort();if(sendMode==='reject')return route.fulfill({status:400,json:{error:'Assistant not connected'}});await route.fulfill({status:202,json:{id:body.request_id,accepted:true}})});
  await page.goto('http://127.0.0.1:18799/__test/start?theme=evil-winter');await page.waitForSelector('#chat-message');
  // A poll that started before Send returns while the POST is still in flight.
  readGate=gate();const held=readGate,firstRead=page.waitForRequest(r=>r.url().endsWith('/api/chat'));await page.evaluate(()=>{window.poll=syncChat()});await firstRead;
  sendGate=gate();await page.evaluate(()=>{chatPhotos=['photo-test'];render()});await page.locator('#chat-message').fill('Keep this message visible');await page.locator('.send-button').tap();
  await page.waitForFunction(()=>document.querySelectorAll('.chat-turn').length===1);
  await page.evaluate(()=>{window.userNode=document.querySelector('.chat-user-message');window.photoNode=userNode.querySelector('img');window.missing=0;window.watcher=new MutationObserver(()=>{if(!userNode.isConnected)missing++});watcher.observe(document.querySelector('.chat-thread'),{childList:true,subtree:true})});
  held.release();await page.waitForTimeout(100);
  assert.equal(await page.locator('.chat-turn').count(),1);assert.equal(posts.length,1,'Poll reuses in-flight send');
  const status=page.locator('.chat-message-status'),dots=page.locator('.pending-reply .reply-dots i');
  assert.equal(await status.innerText(),'Sending…');
  assert.equal(await dots.count(),0);
  sendGate.release();await page.waitForFunction(()=>chatFlushes.size===0&&!chatPollBusy);sendGate=null;
  await page.evaluate(()=>syncChat());
  assert.equal(posts.length,1,'Accepted outbox is not resent');assert.equal(await page.locator('.chat-turn').count(),1);
  assert.equal(await status.innerText(),'');
  assert.equal(await dots.count(),3);
  const req=posts[0];history.turns=[{id:req.request_id,seq:1,user:req.message,attachment_ids:req.attachment_ids,status:'queued'}];
  await page.evaluate(()=>syncChat());
  assert.equal(await status.innerText(),'');
  assert.equal(await dots.count(),3);
  history.turns[0].status='pending';
  await page.evaluate(()=>syncChat());assert.equal(await page.evaluate(()=>localStorage.getItem(chatOutboxKey())),null);
  history.turns[0]={...history.turns[0],status:'complete',assistant:'Got it.'};await page.evaluate(()=>syncChat());
  assert.equal(await page.locator('.chat-markdown').innerText(),'Got it.');
  assert.equal(await dots.count(),0);
  assert.equal(await page.evaluate(()=>userNode===document.querySelector('.chat-user-message')&&photoNode===userNode.querySelector('img')&&missing===0),true,'Bubble stays mounted throughout delivery');
  // An older refresh cannot replace a newer completed reply.
  history.turns[0].status='pending';history.turns[0].assistant='';readGate=gate();const stale=readGate;
  const observed=page.waitForRequest(r=>r.url().endsWith('/api/chat'));await page.evaluate(()=>{window.oldRefresh=refresh()});await observed;
  history.turns[0].status='complete';history.turns[0].assistant='Latest reply';await page.evaluate(()=>syncChat());stale.release();await page.evaluate(()=>window.oldRefresh);
  assert.equal(await page.locator('.chat-markdown').innerText(),'Latest reply');
  // Unknown delivery failures retain the turn and retry with the same ID.
  sendMode='network';await page.locator('#chat-message').fill('Network recovery');await page.locator('.send-button').tap();await page.waitForFunction(()=>chatFlushes.size===0&&!busy);
  assert.equal(await page.locator('.chat-turn').count(),2);const failedId=posts.at(-1).request_id;
  sendMode='accept';await page.evaluate(()=>syncChat());assert.equal(posts.at(-1).request_id,failedId);
  await page.reload();await page.waitForSelector('#chat-message');assert.equal(await page.locator('.chat-turn').count(),2,'Accepted outbox survives reload before history catches up');
  history.turns.push({id:failedId,seq:2,user:'Network recovery',attachment_ids:[],status:'complete',assistant:'Recovered'});await page.evaluate(()=>syncChat());assert.equal(await page.locator('.chat-turn').count(),2);
  // A confirmed rejection restores the draft, rather than pretending it was sent.
  sendMode='reject';await page.locator('#chat-message').fill('Rejected message');await page.locator('.send-button').tap();await page.waitForFunction(()=>chatFlushes.size===0&&!busy);
  assert.equal(await page.locator('.chat-turn').count(),3);assert.equal(await page.locator('.chat-turn').last().getAttribute('data-status'),'failed');assert.match(await page.locator('.chat-turn').last().innerText(),/Assistant not connected/);
  assert.equal(await page.evaluate(()=>localStorage.getItem(chatOutboxKey())),null);
  assert.deepEqual(errors,[]);
  console.log(engine.name()+': stale polls, POST deduplication, stable DOM, late replies, network retry, reload, rejection passed');
 }finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
