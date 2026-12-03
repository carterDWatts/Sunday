const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){const b=await engine.launch();const p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});await p.addInitScript(()=>window.setInterval=()=>0);await p.route('http://127.0.0.1:18768/**',async r=>{if(r.request().resourceType()!=='document')return r.continue();const response=await r.fetch();await r.fulfill({response,headers:{...response.headers(),'content-security-policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'"}})});await p.goto('http://127.0.0.1:18768/__test/start');await p.locator('#chat-message').fill('Keep my draft while opening and closing the keyboard');await p.evaluate(()=>{document.documentElement.style.setProperty('--app-safe-top','59px');document.documentElement.style.setProperty('--app-safe-bottom','34px');window.keepInput=document.querySelector('#chat-message')});
for(const [name,height,offset] of [['closed',852,0],['keyboard',480,150],['accessory',790,0],['ios-resized-layout',480,0],['dismissed',852,0]]){
 await p.evaluate(({name,height,offset})=>{Object.defineProperty(window,'innerHeight',{configurable:true,get:()=>name==='ios-resized-layout'?height:852});Object.defineProperty(visualViewport,'height',{configurable:true,get:()=>height});Object.defineProperty(visualViewport,'offsetTop',{configurable:true,get:()=>offset});visualViewport.dispatchEvent(new Event('resize'));visualViewport.dispatchEvent(new Event('scroll'))},{name,height,offset});
 const boxes=await p.evaluate(()=>{const rect=s=>{const r=document.querySelector(s).getBoundingClientRect();return{top:r.top,bottom:r.bottom,height:r.height}};return{shell:rect('.chat-shell'),header:rect('.app-header'),composer:rect('.chat-compose'),inputSame:keepInput===document.querySelector('#chat-message'),focused:document.activeElement===keepInput}});
 assert.equal(boxes.shell.top,offset);assert.equal(boxes.shell.height,height);assert.ok(boxes.header.top>=offset+59);const open=['keyboard','ios-resized-layout'].includes(name);assert.equal(await p.locator('.chat-shell').getAttribute('data-keyboard-open'),String(open));const tabs=await p.locator('.page-tabs').evaluate(e=>e.getBoundingClientRect().height);const expectedPadding=6+tabs;assert.ok(Math.abs(boxes.composer.bottom-(offset+height-expectedPadding))<2,`${engine.name()} ${name} composer gap: ${JSON.stringify(boxes)}`);assert.ok(boxes.inputSame&&boxes.focused);
 if(name==='keyboard')await p.screenshot({path:`/tmp/sunday-viewport-${engine.name()}.png`});
}
await p.locator('.keyboard-dismiss').tap();await p.evaluate(()=>updateChatViewport());assert.equal(await p.locator('.chat-shell .main').evaluate(e=>getComputedStyle(e).paddingBottom),'6px');
assert.match(await p.locator('#chat-message').inputValue(),/Keep my draft/);
await p.goto('http://127.0.0.1:18768/__test/start?history=long');
await p.locator('[data-turn-id="179"]').waitFor({state:'attached'});
const frame=()=>p.evaluate(()=>['.app-header','.chat-compose','.page-tabs'].map(selector=>{
 const rect=document.querySelector(selector).getBoundingClientRect();
 return [rect.top,rect.bottom];
}));
const restingFrame=await frame();
for(const id of ['179','74','179']){
 await p.evaluate(turn_id=>SundayChatNotifications.receive({kind:'open',account:data.account.id,turn_id}),id);
 assert.deepEqual(await frame(),restingFrame,'Opening a reply must only scroll the thread');
 assert.ok(await p.evaluate(id=>{
  const reply=document.querySelector('[data-turn-id="'+id+'"] .chat-assistant').getBoundingClientRect();
  const thread=document.querySelector('.chat-thread').getBoundingClientRect();
  return reply.top>=thread.top-1 && reply.top<thread.bottom;
 },id),'Requested reply is visible');
}
await p.evaluate(()=>{
 Object.defineProperty(visualViewport,'height',{configurable:true,get:()=>465});
 Object.defineProperty(visualViewport,'offsetTop',{configurable:true,get:()=>160});
 window.dispatchEvent(new Event('pageshow'));
});
assert.deepEqual(await frame(),restingFrame,'Reopening without a focused field ignores stale keyboard dimensions');
await p.unrouteAll({behavior:'wait'});await b.close();console.log(engine.name()+': keyboard alignment, cold opening, notification scroll and foreground recovery passed')}})().catch(e=>{console.error(e);process.exit(1)});
