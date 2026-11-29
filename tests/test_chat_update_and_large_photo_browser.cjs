const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18768/__test/start');await page.locator('#chat-message').fill('Caption stays here');
 let uploadBytes=0;page.on('request',r=>{if(r.url().endsWith('/api/chat/upload'))uploadBytes=Buffer.from(r.postDataJSON().data,'base64').length});
 const sizes=await page.evaluate(async()=>{
  const c=document.createElement('canvas');c.width=c.height=2400;const ctx=c.getContext('2d'),pixels=ctx.createImageData(2400,2400);let seed=19;
  for(let i=0;i<pixels.data.length;i++){seed=(Math.imul(seed,1664525)+1013904223)|0;pixels.data[i]=i%4===3?255:seed>>>24}ctx.putImageData(pixels,0,0);
  const blob=await new Promise(r=>c.toBlob(r,'image/png')),previous=await new Promise(r=>c.toBlob(r,'image/jpeg',.9));
  await attachChatFiles([new File([blob],'detailed-photo.png',{type:'image/png'})]);return{raw:blob.size,previous:previous.size};
 });
 assert.ok(sizes.raw<25000000&&sizes.previous>2000000,'Fixture must fail the old fixed-quality encoder');
 assert.ok(uploadBytes>0&&uploadBytes<=2000000);assert.equal(await page.locator('.attachment-remove').count(),1);assert.equal(await page.locator('#chat-message').inputValue(),'Caption stays here');
 // An update arriving in the picker stays queued, then waits for typing/saves.
 await page.evaluate(()=>{document.activeElement?.blur();chatPickerOpen=true;window.pageMarker='same document';queueShellRefresh()});
 await page.waitForTimeout(1300);assert.equal(await page.evaluate(()=>window.pageMarker),'same document');
 await page.evaluate(()=>{document.querySelector('#chat-photos').dispatchEvent(new Event('cancel',{bubbles:true}));document.querySelector('#chat-message').focus()});
 await page.waitForTimeout(1300);assert.equal(await page.evaluate(()=>window.pageMarker),'same document');
 await page.evaluate(()=>{document.activeElement?.blur();busy=true});await page.waitForTimeout(1300);assert.equal(await page.evaluate(()=>window.pageMarker),'same document');
 await page.evaluate(()=>{busy=false;shellLastInteraction=0;sessionStorage.setItem('sunday-view','train')});
 await page.waitForFunction(()=>window.pageMarker===undefined);await page.locator('#chat-message').waitFor();
 assert.equal(await page.evaluate(()=>view),'chat');assert.equal(await page.locator('#chat-message').inputValue(),'Caption stays here');assert.equal(await page.locator('.attachment-remove').count(),1);
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': detailed photo compressed below 2 MB, updates deferred through picker/typing/save, reload retains Chat, caption and attachment');
}})().catch(error=>{console.error(error);process.exit(1)});
