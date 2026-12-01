const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base='http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await context.newPage(),errors=[];
 p.setDefaultTimeout(12000);p.on('pageerror',e=>errors.push(e.message));
 try{
  await p.goto(base+`/__test/start?goal=5k&starting=practice&distance_m=1609.344&units=imperial&backdate=7&coach=1&theme=${theme}`);
  await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.locator('.endurance-coach-status').waitFor();
  assert.match(await p.locator('.endurance-next').innerText(),/Run 0.75 mi/);
  assert.match(await p.locator('.endurance-coach-status').innerText(),/Plan updated/);
  const id=await p.evaluate(()=>data.endurance.active.id);
  await p.locator('.endurance-coach-status').tap();
  assert.match(await p.locator('#modal').innerText(),/shortened your next runs to 0.75 mile/);
  const box=await p.locator('#modal').boundingBox();assert.ok(box.width<=370&&box.height<400);
  await p.screenshot({path:`/tmp/cardio-coach-overlay-${engine.name()}-${theme}.png`});
  await p.touchscreen.tap(2,180);assert.equal(await p.locator('#modal').evaluate(el=>el.open),false);
  const recorded=await p.evaluate(()=>JSON.stringify(data.endurance.active.attempts));
  await p.evaluate(async()=>{
   const a=data.endurance.active;
   await request('/api/endurance/action',{account_id:data.account.id,action:'endurance_adjust',args:{
    request_id:crypto.randomUUID(),mode:'pace',target_seconds:1200,distance_m:1609.344,
    enrollment_id:a.id,expected_revision:a.revision}});
   data.endurance=await request('/api/endurance');render();
  });
  assert.match(await p.locator('.endurance-next').innerText(),/20:00 min\/mi/);
  assert.match(await p.locator('.endurance-following-run').first().innerText(),/20:00 min\/mi/);
  await p.locator('.endurance-next').tap();await p.getByText('Details',{exact:true}).tap();
  assert.match(await p.locator('#modal').innerText(),/Target time 15:00/);
  await p.touchscreen.tap(2,180);
  assert.equal(await p.evaluate(()=>JSON.stringify(data.endurance.active.attempts)),recorded);
  await p.getByRole('button',{name:'Running plan actions',exact:true}).tap();
  await p.getByRole('button',{name:'Pause automatic adjustments',exact:true}).tap();
  await p.waitForFunction(()=>data.endurance.coaching.enabled===false);
  assert.equal(await p.evaluate(()=>data.endurance.active.paused),false,'Pausing coaching must not pause running');
  assert.equal(await p.evaluate(()=>data.endurance.active.id),id);
  await p.getByRole('button',{name:'Chat',exact:true}).tap();
  await p.locator('.chat-turn').waitFor();
  assert.equal(await p.locator('.chat-user-message').count(),0,'No fake user bubble');
  assert.equal(await p.getByRole('button',{name:'Edit message',exact:true}).count(),0);
  assert.match(await p.locator('.chat-assistant').innerText(),/0.75 mile/);
  await p.getByLabel('Message Sunday',{exact:true}).fill('Why did you change that?');
  await p.screenshot({path:`/tmp/cardio-coach-chat-${engine.name()}-${theme}.png`});
  await p.getByRole('button',{name:'Cardio',exact:true}).tap();
  await p.getByRole('button',{name:'Running plan actions',exact:true}).tap();
  await p.getByRole('button',{name:'Enable automatic adjustments',exact:true}).tap();
  await p.waitForFunction(()=>data.endurance.coaching.enabled===true);
  await p.getByRole('button',{name:'Chat',exact:true}).tap();
  assert.equal(await p.getByLabel('Message Sunday',{exact:true}).inputValue(),'Why did you change that?');
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,'automatic update, compact overlay, assistant-only chat, preference and draft preservation passed');
 }catch(e){await p.screenshot({path:'/tmp/cardio-coach-failure.png'});throw e}finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
