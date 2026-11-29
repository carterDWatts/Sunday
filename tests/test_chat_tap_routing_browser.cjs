const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 await page.goto('http://127.0.0.1:18768/__test/start?history=long');
 await page.locator('#chat-message').fill('Keep my draft');
 // Opening a local picker must not depend on an unrelated pending network action.
 await page.evaluate(()=>busy=true);
 const choose=page.waitForEvent('filechooser');await page.locator('#chat-photos').tap();
 await choose;assert.equal(await page.evaluate(()=>view),'chat');
 await page.evaluate(()=>busy=false);
 // Touch begins in the composer; simulate the keyboard moving a tab beneath it
 // before release. Use trusted browser pointer input, not dispatchEvent('click').
 const box=await page.locator('.chat-compose').boundingBox();
 const x=box.x+box.width/2,y=box.y+3;
 await page.mouse.move(x,y);await page.mouse.down();
 await page.evaluate(({x,y})=>{const tabs=document.querySelector('.page-tabs');tabs.style.cssText='position:fixed;inset:0;z-index:1000;display:block;background:transparent;pointer-events:none';const train=tabs.querySelector('[data-id="train"]');train.style.cssText=`position:absolute;left:${x-20}px;top:${y-20}px;width:40px;height:40px;pointer-events:auto`;},{x,y});
 await page.mouse.up();
 assert.equal(await page.evaluate(()=>view),'chat','A release over Train must not navigate after a composer press');
 await page.evaluate(()=>{document.querySelector('.page-tabs').removeAttribute('style');document.querySelector('.page-tabs [data-id="train"]').removeAttribute('style')});
 // A cancelled pointer must not later activate a tab through a delayed click.
 const trainBox=await page.getByRole('button',{name:'Train',exact:true}).boundingBox();
 await page.mouse.move(trainBox.x+20,trainBox.y+20);await page.mouse.down();
 await page.evaluate(()=>document.dispatchEvent(new PointerEvent('pointercancel',{pointerId:navigationPress.id,bubbles:true})));
 await page.mouse.up();assert.equal(await page.evaluate(()=>view),'chat');
 // A genuine tap still navigates, including SVG icon targets and return to chat.
 await page.getByRole('button',{name:'Train',exact:true}).tap();assert.equal(await page.evaluate(()=>view),'train');
 await page.getByRole('button',{name:'Chat',exact:true}).tap();await page.locator('#chat-message').waitFor();
 assert.equal(await page.locator('#chat-message').inputValue(),'Keep my draft');
 const again=page.waitForEvent('filechooser');await page.locator('#chat-photos').tap();await again;
 await browser.close();console.log(engine.name()+': direct picker bypasses action lock, no retargeted tab navigation, normal tab taps and draft retention passed');
}})().catch(error=>{console.error(error);process.exit(1)});
