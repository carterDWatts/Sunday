const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(`http://127.0.0.1:18799/__test/start?theme=${theme}`);
 const field=page.locator('#chat-message');await field.fill('Keep this caption.');
 // Upload actual images through the normal file input and disposable-account API.
 const image=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=200;c.height=160;const ctx=c.getContext('2d');ctx.fillStyle='#b9d9dd';ctx.fillRect(0,0,200,160);ctx.fillStyle='#eef3ed';ctx.beginPath();ctx.arc(100,80,55,0,Math.PI*2);ctx.fill();return c.toDataURL('image/png').split(',')[1]});
 const file={name:'meal.png',mimeType:'image/png',buffer:Buffer.from(image,'base64')};
 const second=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=200;c.height=160;c.getContext('2d').fillRect(0,0,200,160);return c.toDataURL('image/png').split(',')[1]});
 await page.locator('#chat-photos').setInputFiles([file,{...file,name:'other.png',buffer:Buffer.from(second,'base64')}]);
 await page.waitForFunction(()=>!chatUploading&&chatPhotos.length===2);
 assert.equal(await page.locator('.compose-attachments').innerText(),'');
 const remove=page.getByRole('button',{name:'Remove attached photo',exact:true});
 const originalURL=page.url(),preview=page.locator('#chat-photo-viewer');
 const openPhoto=page.getByRole('button',{name:'Open attached photo',exact:true});
 await openPhoto.first().tap();await preview.waitFor();
 assert.equal(page.url(),originalURL);assert.equal(page.context().pages().length,1);
 assert.equal(await field.inputValue(),'Keep this caption.');
 const fitted=await preview.locator('.chat-photo-full').boundingBox();assert.ok(fitted.x>=16&&fitted.x+fitted.width<=377&&fitted.height<=852*.78+1);
 await page.screenshot({path:`/tmp/sunday-photo-overlay-${engine.name()}-${theme}.png`});
 await page.getByRole('button',{name:'Close photo',exact:true}).tap();await preview.waitFor({state:'detached'});
 await openPhoto.last().tap();await preview.waitFor();await page.touchscreen.tap(4,426);await preview.waitFor({state:'detached'});
 await openPhoto.first().tap();await preview.waitFor();await page.keyboard.press('Escape');await preview.waitFor({state:'detached'});
 assert.equal(await field.inputValue(),'Keep this caption.');
 assert.equal(await remove.count(),2);
 const boxes=await page.locator('.compose-attachments .chat-photos>div').evaluateAll(rows=>rows.map(row=>{const image=row.querySelector('img').getBoundingClientRect(),bubble=row.querySelector('.attachment-remove>span').getBoundingClientRect(),target=row.querySelector('.attachment-remove').getBoundingClientRect();return{image:{right:image.right,top:image.top,bottom:image.bottom},bubble:{right:bubble.right,top:bubble.top,bottom:bubble.bottom},target:{width:target.width,height:target.height}}}));
 for(const box of boxes){assert.equal(box.target.width,44);assert.equal(box.target.height,44);assert.ok(Math.abs(box.bubble.right-box.image.right)<4);assert.ok(box.bubble.top<=box.image.top+2);assert.ok(box.bubble.bottom<box.image.bottom)}
 await page.screenshot({path:`/tmp/sunday-attachment-${engine.name()}-${theme}.png`});
 await remove.first().tap();assert.equal(await remove.count(),1);assert.equal(await field.inputValue(),'Keep this caption.');
 await page.reload();await field.waitFor();assert.equal(await remove.count(),1);assert.equal(await field.inputValue(),'Keep this caption.');
 await remove.tap();assert.equal(await page.locator('.compose-attachments img').count(),0);
 // Selecting the same file again after removing it must fire a new upload.
 await page.locator('#chat-photos').setInputFiles(file);await page.waitForFunction(()=>!chatUploading&&chatPhotos.length===1);
 assert.equal(await remove.count(),1);
 await page.evaluate(()=>{chatState.turns=[{id:'sent',seq:1,user:'Sent photo',assistant:'Got it.',status:'complete',attachment_ids:[...chatPhotos]}];chatPhotos=[];render()});
 assert.equal(await page.locator('.chat-thread img').count(),1);
 assert.equal(await page.locator('.chat-thread .attachment-remove').count(),0);
 assert.equal(await page.locator('.chat-user .chat-photos').count(),0);
 // A long conversation retains its reading position even if a reply refreshes behind the photo.
 await page.evaluate(()=>{const photo=chatState.turns[0];chatState.turns=Array.from({length:14},(_,i)=>({...photo,id:'photo-'+i,seq:i+1,user:'Photo '+i}));render();const thread=document.querySelector('.chat-thread');thread.scrollTop=thread.scrollHeight/2});
 const middle=page.locator('.chat-thread .chat-photo-open').nth(7);await middle.scrollIntoViewIfNeeded();
 const before=await page.locator('.chat-thread').evaluate(el=>el.scrollTop);
 await middle.tap();await preview.waitFor();
 await page.evaluate(()=>{chatSending=true;render()});assert.equal(await preview.count(),1);
 await page.getByRole('button',{name:'Close photo',exact:true}).tap();await preview.waitFor({state:'detached'});
 assert.ok(Math.abs(await page.locator('.chat-thread').evaluate(el=>el.scrollTop)-before)<2);
 assert.equal(page.url(),originalURL);assert.equal(page.context().pages().length,1);
 assert.deepEqual(errors,[]);await browser.close();console.log(`${engine.name()} ${theme}: upload, corner X, removal, draft persistence, reattach, sent-photo overlay, X/backdrop/Escape dismissal and stable scroll passed`);
}})().catch(error=>{console.error(error);process.exit(1)});
