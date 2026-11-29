const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 await page.addInitScript(()=>window.setInterval=()=>0);await page.goto('http://127.0.0.1:18765');const input=page.locator('#chat-message');await input.fill('Keep this unsent draft.');
 async function swipe(selector,dx,dy,multi=false){return page.evaluate(({selector,dx,dy,multi})=>{const target=document.querySelector(selector);const send=(name,x,y)=>{const e=new Event(name,{bubbles:true,cancelable:true});Object.defineProperty(e,'touches',{value:[{identifier:1,clientX:x,clientY:y},...(multi?[{identifier:2,clientX:x+20,clientY:y}]:[])]});target.dispatchEvent(e);return e.defaultPrevented};const blocked=[send('touchstart',100,300)];target.dispatchEvent(new PointerEvent('pointercancel',{bubbles:true}));blocked.push(send('touchmove',100+dx,300+dy));target.dispatchEvent(new Event('touchend',{bubbles:true}));return blocked},{selector,dx,dy,multi})}
 // Input selection, upward/horizontal scrolling, small motions and pinch stay native.
 for(const [selector,dx,dy,multi] of [['#chat-message',0,80],['.chat-thread',0,-80],['.chat-thread',80,10],['.chat-thread',0,15],['.chat-thread',0,80,true]]){
  await input.focus();assert.deepEqual(await swipe(selector,dx,dy,multi),[false,false]);assert.equal(await input.evaluate(el=>el===document.activeElement),true);
 }
 // Native scrolling cancels pointer events, but a downward touch still dismisses.
 assert.deepEqual(await swipe('.chat-thread',5,65),[false,false]);assert.equal(await input.evaluate(el=>el===document.activeElement),false);assert.equal(await input.inputValue(),'Keep this unsent draft.');assert.equal(await page.evaluate(()=>localStorage.getItem('sunday-chat-draft:'+data.account.id)),'Keep this unsent draft.');
 await browser.close();console.log(engine.name()+': downward swipe dismisses, native scrolling and input gestures preserved, draft retained');
}})().catch(e=>{console.error(e);process.exit(1)});
