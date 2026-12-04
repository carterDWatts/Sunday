const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18799';
(async()=>{for(const engine of [chromium,webkit]){for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const suffix=engine.name()+' '+theme+' '+Date.now();
 try{
  await page.goto(base+'/__test/start?theme='+theme+'&test=queue-'+engine.name()+'-'+theme+'-'+Date.now());const input=page.locator('#chat-message');await input.waitFor();assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
  const send=async text=>{await input.fill(text);await page.getByRole('button',{name:'Send message',exact:true}).tap();await page.waitForFunction(()=>chatFlushes.size===0)};
  await send('Hold first '+suffix);
  await page.waitForFunction(s=>chatState.turns.some(t=>t.user===s&&t.status==='pending'),'Hold first '+suffix);
  const first=page.locator('.chat-turn').filter({hasText:'Hold first '+suffix});
  const dots=first.locator('.pending-reply .reply-dots i');
  assert.equal(await dots.count(),3);
  assert.equal(await first.getByText('Queued',{exact:true}).count(),0);
  assert.equal(await dots.first().evaluate(el=>getComputedStyle(el).animationName),'reply-dot-hop');
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await dots.first().evaluate(el=>getComputedStyle(el).animationName),'none');
  await page.emulateMedia({reducedMotion:'no-preference'});
  const oldNode=await input.elementHandle();await input.fill('Draft while thinking');await page.evaluate(()=>render());assert.equal(await oldNode.evaluate(el=>el===document.querySelector('#chat-message')),true);
  assert.equal(await page.locator('#chat-photos').isDisabled(),false);
  await send('Hold second '+suffix);
  const second=page.locator('.chat-turn').filter({hasText:'Hold second '+suffix});await second.getByText('Queued',{exact:true}).waitFor();
  assert.equal(await page.locator('.sunny').count(),1);
  assert.equal(await dots.count(),3);
  assert.equal(await second.locator('.pending-reply').count(),0);
  await input.fill('Keep my unsent draft');
  await second.getByRole('button',{name:'Edit message',exact:true}).tap();
  await page.waitForFunction(()=>!!chatEditing);
  assert.equal(await input.inputValue(),'Hold second '+suffix);
  await input.fill('Edited second '+suffix);await page.getByRole('button',{name:'Send message',exact:true}).tap();
  await page.waitForFunction(()=>chatFlushes.size===0);
  assert.equal(await input.inputValue(),'Keep my unsent draft');
  await first.getByRole('button',{name:'Stop reply',exact:true}).tap();
  await page.waitForFunction(s=>chatState.turns.some(t=>t.user===s&&t.status==='complete'),'Edited second '+suffix);
  assert.equal(await first.getByText('Stopped',{exact:true}).count(),1);
  assert.equal(await second.getByText('Stopped',{exact:true}).count(),1);
  assert.equal(await page.locator('.sunny').count(),1);
  // The actual server finishes after every page and browser connection is closed.
  await send('Background '+suffix);const storage=await context.storageState();await context.close();
  await new Promise(resolve=>setTimeout(resolve,8500));
  const returned=await browser.newContext({storageState:storage,viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),back=await returned.newPage();
  await back.goto(base);await back.getByText('Reply: Background '+suffix,{exact:true}).waitFor({timeout:10000});
  assert.equal(await back.locator('html').getAttribute('data-theme'),theme);await back.screenshot({path:'/tmp/sunday-chat-'+engine.name()+'-'+theme+'.png'});
  // Losing the POST response then retrying cannot duplicate a turn or reorder following messages.
  let lose=true;await back.route('**/api/chat/send',async route=>{const response=await route.fetch();if(lose){lose=false;await route.abort()}else await route.fulfill({response})});
  await back.locator('#chat-message').fill('Retry '+suffix);await back.getByRole('button',{name:'Send message',exact:true}).tap();
  await back.waitForFunction(()=>chatFlushes.size===0);await back.evaluate(()=>syncChat());
  await back.waitForFunction(s=>chatState.turns.some(t=>t.user===s&&t.status==='complete'),'Retry '+suffix);
  assert.equal(await back.locator('.chat-user .chat-text').filter({hasText:'Retry '+suffix}).count(),1);
  assert.deepEqual(errors,[]);await returned.close();
  console.log(engine.name(),theme+': queue, draft/DOM stability, cancel running/queued, edit/resend, closed-app completion, retry deduplication passed');
 }finally{await browser.close()}
}}})().catch(e=>{console.error(e);process.exit(1)});
