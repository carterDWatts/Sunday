const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const b=await engine.launch(),context=await b.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await context.newPage(),errors=[];
 p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(12000);
 try{
  await p.goto(base+'/__test/start?active=1&lifting=1&pace=1&units=imperial&theme='+theme);
  await p.getByRole('button',{name:'Cardio',exact:true}).tap();
  assert.match(await p.locator('.endurance-next').innerText(),/9:45–10:15 min\/mi/);
  const original=await p.evaluate(()=>JSON.stringify(data.endurance.active.original_schedule));
  const profile=await p.evaluate(()=>JSON.stringify(data.endurance.pace_profiles));
  // Change the real account preference, not a test-only formatting flag.
  await p.evaluate(()=>navigate('more'));await p.getByText('Appearance & units',{exact:true}).tap();await p.locator('#unit-system').selectOption('metric');
  await p.waitForFunction(()=>data.settings.unit_system==='metric');
  await p.getByRole('button',{name:'Cardio',exact:true}).tap();
  assert.match(await p.locator('.endurance-next').innerText(),/6:00–6:25 min\/km/);
  assert.match(await p.locator('.endurance-run-list').innerText(),/3.22 km/);
  assert.equal(await p.evaluate(()=>JSON.stringify(data.endurance.pace_profiles)),profile);
  await p.getByRole('button',{name:'Today',exact:true}).tap();assert.match(await p.locator('.today-endurance').innerText(),/6:00–6:25 min\/km/);
  await p.locator('.endurance-today-entry').tap();
  assert.equal(await p.locator('.endurance-breakdown').getAttribute('open'),null);
  await p.locator('.endurance-breakdown summary').tap();assert.match(await p.locator('.endurance-breakdown').innerText(),/Pace · 1 run/);
  await p.touchscreen.tap(2,200);
  await p.evaluate(()=>navigate('more'));await p.getByText('Appearance & units',{exact:true}).tap();await p.locator('#unit-system').selectOption('imperial');await p.waitForFunction(()=>data.settings.unit_system==='imperial');
  await p.getByRole('button',{name:'Cardio',exact:true}).tap();
  await p.getByRole('button',{name:'+ Log',exact:true}).tap();
  await p.getByLabel('Distance (mi)',{exact:true}).fill('1');await p.getByLabel('Moving time (min)',{exact:true}).fill('12');await p.locator('#modal .btn').tap();
  await p.locator('.review-run').tap();await p.getByText('As planned',{exact:true}).tap();await p.getByText('Kinda easy',{exact:true}).tap();await p.getByLabel('No walking in the recorded activity').check();await p.locator('#modal .btn').tap();
  await p.waitForFunction(()=>data.endurance.pace_profiles.easy.samples===2);
  assert.match(await p.locator('.endurance-next').innerText(),/10:40–11:20 min\/mi/);
  assert.equal(await p.evaluate(()=>JSON.stringify(data.endurance.active.original_schedule)),original);
  await p.locator('.endurance-next').tap();
  assert.match(await p.locator('#modal').innerText(),/10:40–11:20 min\/mi/);
  const box=await p.locator('#modal').boundingBox();assert.ok(box.width<=361&&box.height<360);
  await p.screenshot({path:`/tmp/sunday-learned-pace-${engine.name()}-${theme}.png`});
  await p.touchscreen.tap(2,200);
  // Correct the standalone historical entry offline; replay refreshes targets.
  const seed=await p.evaluate(()=>data.endurance.activities.find(r=>r.date<data.today).id);
  await p.locator(`[data-endurance=run][data-eid="${seed}"]`).tap();
  await p.getByLabel('No walking in the recorded activity').uncheck();await context.setOffline(true);await p.locator('#modal .btn').tap();
  await p.getByRole('button',{name:'1 pending save',exact:true}).waitFor();await context.setOffline(false);
  await p.waitForFunction(()=>data.endurance.pace_profiles.easy.samples===1);
  assert.match(await p.locator('.endurance-next').innerText(),/11:40–12:20 min\/mi/);
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,': account units, observed pace, adaptive targets, historical snapshot and offline correction passed');
 }finally{await b.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
