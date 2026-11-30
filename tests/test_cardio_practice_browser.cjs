const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base='http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await context.newPage(),errors=[];
 p.setDefaultTimeout(12000);p.on('pageerror',e=>errors.push(e.message));
 const tap=(a)=>p.locator(`[data-endurance="${a}"]:visible`).first().tap();
 try{
  await p.goto(base+`/__test/start?goal=5k&starting=practice&distance_m=1609.344&units=imperial&paused=1&backdate=14&theme=${theme}`);
  await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.locator('.endurance-paused-preview').waitFor();
  assert.match(await p.locator('.endurance-stage').innerText(),/Repeat 1 mi.*Paused/s);
  assert.match(await p.locator('.endurance-paused-preview').innerText(),/When resumed.*Run 1 mi/s);
  assert.equal(await p.locator('.endurance-following-run').count(),2);
  assert.match(await p.locator('.endurance-progression-rule').innerText(),/0 of 3 comfortable runs.*1.1 mi/s);
  assert.equal(await p.locator('.endurance-route-goal').count(),0,'Distant milestones must not look like the next session');
  await tap('progression');assert.match(await p.locator('#modal').innerText(),/3 consecutive comfortable runs/);await p.touchscreen.tap(2,180);assert.equal(await p.locator('#modal').evaluate(el=>el.open),false);
  await p.screenshot({path:`/tmp/cardio-practice-paused-${engine.name()}-${theme}.png`});
  await tap('session');assert.match(await p.locator('#modal').innerText(),/Paused/);assert.equal(await p.getByRole('button',{name:'Log run',exact:true}).count(),0);await p.touchscreen.tap(2,180);
  const dates=await p.evaluate(()=>data.endurance.active.original_schedule.slice(0,3).map(r=>r.date));
  await tap('resume');await p.locator('.endurance-next').waitFor();
  for(let i=0;i<3;i++){
   await tap('log');await p.getByLabel('Date',{exact:true}).fill(dates[i]);await p.getByLabel('Distance (mi)',{exact:true}).fill('1');await p.getByLabel('Moving time (min)',{exact:true}).fill('12');await p.locator('#modal .btn').tap();
   await p.locator('.review-run').waitFor();await tap('review');await p.getByText('As planned',{exact:true}).tap();await p.getByText('Kinda easy',{exact:true}).tap();await p.getByText('No walking in the recorded activity',{exact:true}).tap();await p.locator('#modal .btn').tap();
   await p.waitForFunction(n=>data.endurance.active.cursor===n,i+1);
   assert.match(await p.locator('.endurance-next .endurance-target').innerText(),i<2?/Run 1 mi$/:/Run 1.1 mi$/);
   if(i===1){assert.match(await p.locator('.endurance-progression-rule').innerText(),/2 of 3 comfortable runs/);await p.screenshot({path:`/tmp/cardio-practice-progress-${engine.name()}-${theme}.png`})}
  }
  assert.equal(await p.evaluate(()=>data.endurance.active.attempts.length),3);assert.equal(await p.evaluate(()=>data.endurance.active.progression.comfortable_runs),0);
  await p.getByRole('button',{name:'Today',exact:true}).tap();await p.getByRole('button',{name:'Cardio',exact:true}).tap();assert.match(await p.locator('.endurance-next').innerText(),/Run 1.1 mi/);
  // The same validated action used by chat updates the existing screen and rules.
  const id=await p.evaluate(()=>data.endurance.active.id);
  await p.evaluate(async()=>{
   const a=data.endurance.active;
   await request('/api/endurance/action',{account_id:data.account.id,action:'endurance_adjust',args:{
    request_id:crypto.randomUUID(),enrollment_id:a.id,expected_revision:a.revision,
    mode:'progression',comfortable_runs:6,increase_m:80.4672}});
   data.endurance=await request('/api/endurance');render();
  });
  assert.equal(await p.evaluate(()=>data.endurance.active.id),id);
  assert.equal(await p.evaluate(()=>data.endurance.active.attempts.length),3);
  assert.match(await p.locator('.endurance-progression-rule').innerText(),/0 of 6 comfortable runs.*1.15 mi/s);
  assert.equal(await p.locator('.endurance-repeat-dots i').count(),6);
  await tap('progression');assert.match(await p.locator('#modal').innerText(),/6 consecutive comfortable runs/);await p.touchscreen.tap(2,180);
  await p.reload();await p.getByRole('button',{name:'Cardio',exact:true}).tap();
  assert.match(await p.locator('.endurance-progression-rule').innerText(),/0 of 6 comfortable runs.*1.15 mi/s);
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,'paused preview, repeated miles, review gate, small increase and persistence passed');
 }catch(e){await p.screenshot({path:'/tmp/cardio-practice-failure.png'});throw e}finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
