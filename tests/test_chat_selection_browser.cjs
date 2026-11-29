const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 await page.addInitScript(()=>window.setInterval=()=>0);await page.goto('http://127.0.0.1:18765');const input=page.locator('#chat-message');await input.fill('Select these words to edit my message.');let pickers=0;page.on('filechooser',()=>pickers++);
 assert.equal(await page.locator('#chat-photos').isVisible(),false);
 for(const width of [320,393,700]){
  await page.setViewportSize({width,height:852});await page.evaluate(()=>sizeComposer());
  const box=await input.boundingBox();
  // The entire text field, including the edge next to +, must hit the textarea.
  for(const x of [box.x+1,box.x+8,box.x+box.width/2,box.x+box.width-1])assert.equal(await page.evaluate(({x,y})=>document.elementFromPoint(x,y)?.id,{x,y:box.y+box.height/2}),'chat-message');
  for(const count of [2,3]){
   await page.mouse.click(box.x+38,box.y+14,{clickCount:count,delay:80});
   assert.equal(await input.evaluate(el=>document.activeElement===el),true);
   assert.equal(await input.evaluate(el=>el.selectionEnd>el.selectionStart),true);
   await page.evaluate(()=>render());assert.equal(await input.evaluate(el=>document.activeElement===el&&el.selectionEnd>el.selectionStart),true);
  }
  for(let i=0;i<3;i++)await page.touchscreen.tap(box.x+8,box.y+14);
  assert.equal(await input.evaluate(el=>document.activeElement===el),true);assert.equal(pickers,0);
 }
 // Native selection can be edited and persists, rather than triggering attachments.
 await input.evaluate(el=>el.setSelectionRange(0,6));await page.keyboard.press('Backspace');assert.equal(await input.inputValue(),' these words to edit my message.');assert.equal(await page.evaluate(()=>localStorage.getItem('sunday-chat-draft:'+data.account.id)),' these words to edit my message.');assert.equal(pickers,0);
 const chooser=page.waitForEvent('filechooser');await page.locator('.photo-button').tap();await chooser;assert.equal(pickers,1);
 await page.evaluate(()=>{chatState.turns.push({id:'test',status:'pending',user:'test'});render()});assert.equal(await page.locator('.photo-button').isDisabled(),true);
 await browser.close();console.log(engine.name()+': textarea hit area, double/triple selection, editing, draft retention and explicit attachment button passed');
}})().catch(e=>{console.error(e);process.exit(1)});
