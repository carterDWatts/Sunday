const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[];
 await page.addInitScript(()=>{const interval=window.setInterval;window.setInterval=(fn,ms,...args)=>{if(ms===15000)window.cardioTestPoll=fn;return interval(fn,ms,...args)}});
 page.setDefaultTimeout(12000);page.on('pageerror',e=>errors.push(e.message));
 const tap=(a,id)=>page.locator(`[data-endurance="${a}"]${id===undefined?'':`[data-eid="${id}"]`}:visible`).first().tap();
 const close=()=>page.locator('#modal [data-action=close]').tap();
 try{
  await page.goto(base+'/__test/start?lifting=1&theme='+theme);await page.locator('[data-action=nav][data-id=endurance]').tap();
  await tap('new');await page.getByRole('button',{name:'Next',exact:true}).tap();await page.getByLabel('Starting point',{exact:true}).selectOption('new');await page.getByRole('button',{name:'Next',exact:true}).tap();
  const day=await page.evaluate(()=>(new Date(data.today+'T12:00:00').getDay()+6)%7);
  for(let i=0;i<7;i++)await page.locator(`[name=weekdays][value="${i}"]`).setChecked([day,(day+2)%7,(day+4)%7].includes(i));
  const rect=await page.locator('#modal').boundingBox();assert.ok(rect.width<=361&&rect.x>=12);
  assert.equal(await page.getByLabel('Start date',{exact:true}).evaluate(el=>getComputedStyle(el).fontWeight),'400');
  await page.getByRole('button',{name:'Start goal',exact:true}).tap();await page.locator('.endurance-next').waitFor();
  assert.equal(await page.evaluate(()=>data.endurance.active.cursor),0);assert.equal(await page.evaluate(()=>data.endurance.active.schedule.length),27);
  await page.screenshot({path:`/tmp/sunday-endurance-${engine.name()}-${theme}.png`});
  assert.equal(await page.evaluate(async()=>{const control=document.querySelector('.endurance-next');await new Promise(resolve=>setTimeout(resolve,350));await window.cardioTestPoll();return control===document.querySelector('.endurance-next')}),true,'An unchanged background response must preserve the tapped control');
  const original=await page.evaluate(()=>JSON.stringify(data.endurance.active.original_schedule));
  await page.locator('[data-action=nav][data-id=today]').tap();
  assert.equal(await page.locator('.today-workout + .today-endurance').count(),1);
  assert.equal(await page.locator('.endurance-today-entry svg').innerHTML(),await page.locator('.page-tabs [data-id=endurance] svg').innerHTML());
  await page.screenshot({path:`/tmp/sunday-cardio-today-${engine.name()}-${theme}.png`});
  await page.locator('.endurance-today-entry').tap();assert.equal(await page.locator('.endurance-intervals').isVisible(),false);await page.locator('.endurance-breakdown summary').tap();await page.locator('.endurance-intervals').waitFor();
  await page.touchscreen.tap(2,200);assert.equal(await page.locator('#modal').evaluate(el=>el.open),false);
  await page.locator('[data-action=nav][data-id=endurance]').tap();
  await tap('log');assert.equal(await page.getByLabel('Distance (km)',{exact:true}).inputValue(),'');await page.getByLabel('Distance (km)',{exact:true}).fill('3.25');await page.getByLabel('Moving time (min)',{exact:true}).fill('30');await page.locator('#modal button[type=submit],#modal .endurance-footer button:not([type])').tap();
  await page.locator('.review-run').waitFor();await page.locator('.review-run').tap();
  await page.getByText('As planned',{exact:true}).tap();await page.getByText('Kinda easy',{exact:true}).tap();await page.locator('#modal .btn').tap();
  await page.waitForFunction(()=>data.endurance.active.cursor===1);assert.equal(await page.evaluate(()=>JSON.stringify(data.endurance.active.original_schedule)),original);
  await page.locator('[data-action=nav][data-id=today]').tap();assert.match(await page.locator('.endurance-today-entry').innerText(),/Completed/);
  // Render date/state permutations without changing persisted user records.
  assert.deepEqual(await page.evaluate(()=>{const saved=structuredClone(data),results=[];data.today=shiftDay(data.today,1);results.push(window.sundayEndurance.today());data=structuredClone(saved);data.endurance.activities=[];data.endurance.active.attempts=[];data.endurance.active.paused=true;results.push(window.sundayEndurance.today());data.endurance.active=null;results.push(window.sundayEndurance.today());data=saved;return results}),['','','']);
  await page.locator('[data-action=nav][data-id=endurance]').tap();
  await tap('schedule');await tap('schedule-mode','original');assert.equal(await page.locator('#modal .endurance-row').count(),27);await close();
  await tap('session','1');await tap('move','1');const nextDate=await page.evaluate(()=>shiftDay(data.endurance.active.schedule[0].date,1));await page.getByLabel('Date',{exact:true}).fill(nextDate);await page.locator('#modal .btn').tap();await page.waitForFunction(d=>data.endurance.active.schedule[0].date===d,nextDate);
  await tap('goals');assert.equal(await page.locator('.endurance-milestone').count(),3);await close();
  // Offline writes survive a reload and replay with their original request ID.
  await tap('log');await page.getByLabel('Distance (km)',{exact:true}).fill('1.25');await page.getByLabel('Moving time (min)',{exact:true}).fill('15');await context.setOffline(true);await page.locator('#modal .btn').tap();await page.getByRole('button',{name:'1 pending save',exact:true}).waitFor();
  const pending=await page.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id)));assert.equal(pending.length,1);
  await context.setOffline(false);await page.waitForFunction(()=>data.endurance.activities.length===2);await page.reload();await page.locator('[data-action=nav][data-id=endurance]').tap();await page.locator('.endurance-home').waitFor();assert.equal(await page.evaluate(()=>data.endurance.activities.length),2);
  await tap('menu');await tap('pause');await page.locator('.endurance-status').filter({hasText:'Paused'}).waitFor();await tap('resume');await page.locator('.endurance-next').waitFor();
  await tap('menu');await tap('new');await page.getByLabel('Goal distance',{exact:true}).selectOption('10k');await page.getByRole('button',{name:'Next',exact:true}).tap();await page.getByLabel('Starting point',{exact:true}).selectOption('distance');await page.getByLabel('Distance (km)',{exact:true}).fill('3');await page.getByRole('button',{name:'Next',exact:true}).tap();await page.getByRole('button',{name:'Start goal',exact:true}).tap();await page.waitForFunction(()=>data.endurance.plans.length===2);
  await tap('menu');await tap('plans');const id=await page.evaluate(()=>data.endurance.plans.find(p=>p.goal_type==='5k').id);await tap('plan',id);await tap('delete',id);await tap('confirm-delete',id);await page.waitForFunction(()=>data.endurance.plans.length===1);assert.equal(await page.evaluate(()=>data.endurance.active.plan.name),'10K');
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,': creation, Today, review, progression, calendar, move, milestones, offline replay, pause and deletion passed');
 }catch(error){await page.screenshot({path:'/tmp/endurance-failure.png'});console.error(await page.locator('#modal').innerText());console.error('errors',errors);throw error}finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
