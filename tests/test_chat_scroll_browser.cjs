const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const photo=fs.readFileSync('web/icon-512.png');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>window.setInterval=()=>0);
 let release;const imagesReady=new Promise(resolve=>release=resolve);
 await page.route('**/api/chat/attachment?**',async route=>{await imagesReady;await route.fulfill({contentType:'image/png',body:photo})});
 await page.goto('http://127.0.0.1:18799/__test/start');await page.waitForSelector('#chat-message');
 await page.evaluate(()=>{chatState.turns=Array.from({length:24},(_,i)=>({id:'scroll-'+i,seq:i+1,user:'Meal '+i,assistant:'Saved your meal. Keep going!',status:'complete',attachment_ids:['scroll-photo-'+i]}));view='chat';render()});
 const gap=()=>page.locator('.chat-thread').evaluate(e=>e.scrollHeight-e.scrollTop-e.clientHeight);
 assert.ok(await gap()<3,'Starts at newest reply');assert.equal(await page.locator('.chat-jump-bottom').isVisible(),false);release();
 await page.waitForFunction(()=>[...document.querySelectorAll('.chat-thread img')].every(i=>i.complete&&i.naturalWidth));
 await page.waitForTimeout(100);assert.ok(await gap()<3,`${engine.name()}: delayed photos moved the latest reply off screen (${await gap()}px)`);
 // A deliberate move into history survives updates while the conversation stays open.
 await page.locator('.chat-thread').evaluate(e=>{e.scrollTop=e.scrollHeight*.4});await page.waitForTimeout(50);
 assert.equal(await page.locator('.chat-jump-bottom').isVisible(),true);
 await page.locator('#chat-message').fill('Keep this draft');
 await page.evaluate(()=>{const thread=document.querySelector('.chat-thread');thread.scrollTop=thread.scrollHeight*.4});await page.waitForTimeout(50);
 const jump=page.locator('.chat-jump-bottom');const bounds=await jump.boundingBox(),composer=await page.locator('.chat-compose').boundingBox();assert.ok(bounds.y+bounds.height<composer.y);
 await jump.tap();assert.ok(await gap()<3,'Jump button reaches newest message');assert.equal(await jump.isVisible(),false);assert.equal(await page.locator('#chat-message').inputValue(),'Keep this draft');
 assert.equal(await page.locator('#chat-message').evaluate(e=>document.activeElement===e),true,'Jump keeps keyboard focus');
 await page.locator('.chat-thread').evaluate(e=>{e.scrollTop=e.scrollHeight*.4});await page.waitForTimeout(50);
 const anchor=await page.evaluate(()=>{const thread=document.querySelector('.chat-thread'),top=thread.getBoundingClientRect().top,node=[...thread.children].find(n=>n.getBoundingClientRect().bottom>top);return{id:node.dataset.turnId,offset:node.getBoundingClientRect().top-top}});
 const anchorOffset=()=>page.evaluate(id=>document.querySelector(`[data-turn-id="${id}"]`).getBoundingClientRect().top-document.querySelector('.chat-thread').getBoundingClientRect().top,anchor.id);
 await page.evaluate(()=>render());await page.waitForTimeout(60);assert.ok(Math.abs(await anchorOffset()-anchor.offset)<3,'Rerender keeps reading position');
 // Older content grows after loading while reading: preserve the same visible turn.
 await page.evaluate(()=>document.querySelector('.chat-turn').style.paddingBottom='180px');await page.waitForTimeout(100);assert.ok(Math.abs(await anchorOffset()-anchor.offset)<3,'Older layout growth keeps reading position');
 // Incoming replies preserve a reader's place; sending a message follows the new turn.
 await page.evaluate(()=>{window.oldRequest=request;
  const reply={id:'new-reply',seq:25,user:'An earlier question',assistant:'A long answer. '.repeat(450)+'\n\nEnd of the latest reply.',status:'complete'};
  window.request=async(path,body)=>path==='/api/chat'?{...chatState,turns:[...chatState.turns.filter(turn=>turn.id!==reply.id),reply]}:oldRequest(path,body)});
 await page.evaluate(()=>syncChat());await page.waitForTimeout(100);assert.ok(Math.abs(await anchorOffset()-anchor.offset)<3,'Incoming reply keeps reading position');
 // Re-entering Chat is a new visit, including when the last answer fills several screens.
 await page.getByRole('button',{name:'Today',exact:true}).tap();
 await page.getByRole('button',{name:'Chat',exact:true}).tap();
 await page.getByText('End of the latest reply.',{exact:true}).waitFor({state:'attached'});
 assert.ok(await gap()<3,'Opening Chat reaches the end of a long reply');
 assert.equal(await page.locator('#chat-message').inputValue(),'Keep this draft');
 const openNotification=id=>page.evaluate(turn_id=>SundayChatNotifications.receive({kind:'open',account:data.account.id,turn_id}),id);
 await openNotification('scroll-7');
 assert.ok(Math.abs(await page.locator('[data-turn-id="scroll-7"] .chat-assistant').evaluate(el=>el.getBoundingClientRect().top-document.querySelector('.chat-thread').getBoundingClientRect().top))<3,'Older notification opens its own reply');
 await openNotification('new-reply');
 assert.ok(await gap()<3,'Newest notification reaches the end of a long reply');
 // The history read finishes after the app has already returned to the foreground.
 await page.locator('.chat-thread').evaluate(el=>{el.scrollTop=el.scrollHeight*.4});
 await page.waitForTimeout(50);
 await page.evaluate(()=>{
  Object.defineProperty(document,'hidden',{value:true,configurable:true});
  document.dispatchEvent(new Event('visibilitychange'));
  const delayed=new Promise(resolve=>window.releaseHistory=resolve);
  window.request=async(path,body)=>{
   if(path!=='/api/chat')return oldRequest(path,body);
   await delayed;
   return {...chatState,turns:[...chatState.turns,{id:'while-away',seq:26,user:'Another question',assistant:'New paragraph. '.repeat(420),status:'complete'}]};
  };
  Object.defineProperty(document,'hidden',{value:false,configurable:true});
  document.dispatchEvent(new Event('visibilitychange'));
 });
 assert.ok(await gap()<3,'Foreground opens the latest cached turn immediately');
 await page.evaluate(()=>window.releaseHistory());
 await page.locator('[data-turn-id="while-away"]').waitFor({state:'attached'});
 assert.ok(await gap()<3,'Foreground follows the reply delivered while away');
 await page.evaluate(()=>{window.request=async(path,body)=>path==='/api/chat/send'?{}:oldRequest(path,body)});
 await page.locator('#chat-message').fill('Next question');await page.locator('.send-button').click();await page.waitForFunction(()=>!busy);await page.waitForTimeout(100);assert.ok(await gap()<3,'Sending follows newest turn');
 // At the bottom, keyboard and app resume layout changes must stay at the bottom.
 await page.locator('.chat-thread').evaluate(e=>{e.scrollTop=e.scrollHeight});await page.waitForTimeout(50);
 await page.evaluate(()=>{Object.defineProperty(visualViewport,'height',{configurable:true,get:()=>480});visualViewport.dispatchEvent(new Event('resize'))});await page.waitForTimeout(100);assert.ok(await gap()<3,'Keyboard resize follows latest reply');
 await page.evaluate(()=>{Object.defineProperty(visualViewport,'height',{configurable:true,get:()=>852});window.dispatchEvent(new Event('pageshow'))});await page.waitForTimeout(100);assert.ok(await gap()<3,'Resume stays at latest reply');
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': delayed photos, reader anchor, tab return, layout growth and keyboard/resume scroll passed');
}})().catch(e=>{console.error(e);process.exit(1)});
