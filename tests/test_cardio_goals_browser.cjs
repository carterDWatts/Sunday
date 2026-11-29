const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[];
 page.setDefaultTimeout(12000);page.on('pageerror',e=>errors.push(e.message));
 const next=()=>page.getByRole('button',{name:'Next',exact:true}).tap();
 const tap=a=>page.locator(`[data-endurance="${a}"]:visible`).first().tap();
 try{
  for(const units of ['imperial','metric']){
   const unit=units==='imperial'?'mi':'km';
   await page.goto(base+`/__test/start?pace=1&units=${units}&theme=${theme}`);await page.getByRole('button',{name:'Cardio',exact:true}).tap();await tap('new');
   assert.deepEqual(await page.getByLabel('Goal distance').locator('option').allTextContents(),['1 mile','2 miles','5K','10K','Half marathon','Marathon','Custom distance']);
   await page.getByLabel('Goal distance').selectOption('10k');await next();
   assert.equal(await page.getByLabel('Starting point').inputValue(),'','History does not silently choose ability');
   await page.getByRole('button',{name:/Use recent continuous run/}).tap();
   const input=page.getByLabel(`Distance (${unit})`,{exact:true});
   assert.equal(await input.inputValue(),'');assert.ok(Number(await input.getAttribute('placeholder'))>0);
   assert.equal(await input.evaluate(el=>getComputedStyle(el).fontWeight),'400');
   assert.notEqual(await input.evaluate(el=>getComputedStyle(el,'::placeholder').color),await input.evaluate(el=>getComputedStyle(el).color));
   await next();await page.locator('.endurance-goal-preview').waitFor();
   assert.match(await page.locator('.endurance-goal-preview').innerText(),units==='imperial'?/Run 1.3 mi/:/Run 1.9 km/);
   const box=await page.locator('#modal').boundingBox();assert.ok(box.width<=361&&box.height<600&&box.x>=12);
   await page.screenshot({path:`/tmp/sunday-goal-setup-${engine.name()}-${theme}-${units}.png`});
   await page.getByRole('button',{name:'Back',exact:true}).tap();await page.getByLabel(`Distance (${unit})`,{exact:true}).fill(units==='imperial'?'1':'2');await next();
   assert.match(await page.locator('.endurance-goal-preview').innerText(),units==='imperial'?/Run 0.6 mi/:/Run 1.3 km/);
   for(let i=0;i<7;i++)await page.locator(`[name=weekdays][value="${i}"]`).setChecked(i===0||i===1);
   await page.getByRole('button',{name:'Start goal',exact:true}).tap();await page.getByText('Leave a rest day between runs',{exact:true}).waitFor();
   assert.equal(await page.evaluate(()=>data.endurance.active),null);
   await page.locator('[name=weekdays][value="1"]').uncheck();await page.locator('[name=weekdays][value="2"]').check();
   await page.getByRole('button',{name:'Start goal',exact:true}).tap();await page.locator('.endurance-next').waitFor();
   assert.equal(await page.evaluate(()=>data.endurance.active.plan.kind),'goal');assert.equal(await page.evaluate(()=>data.endurance.active.plan.training_stage),'distance');
   assert.doesNotMatch(await page.locator('.endurance-next').innerText(),/Run \d+ of/);
   assert.match(await page.locator('.endurance-next').innerText(),new RegExp(`min/${unit}`));
   assert.equal(await page.locator('.endurance-route').count(),1);
   await page.screenshot({path:`/tmp/sunday-goal-home-${engine.name()}-${theme}-${units}.png`});
   // Dismissing a changed goal keeps the current training and underlying position.
   const activeId=await page.evaluate(()=>data.endurance.active.id);await tap('menu');await tap('new');await next();
   await page.touchscreen.tap(2,200);assert.equal(await page.locator('#modal').evaluate(el=>el.open),false);
   assert.equal(await page.evaluate(()=>data.endurance.active.id),activeId);
  }
  // Custom distance, new-runner entry and durable offline goal creation.
  await page.goto(base+`/__test/start?units=imperial&theme=${theme}`);await page.getByRole('button',{name:'Cardio',exact:true}).tap();await tap('new');
  await page.getByLabel('Goal distance').selectOption('distance');await page.getByLabel('Distance (mi)',{exact:true}).fill('3.5');await next();
  await page.getByLabel('Starting point').selectOption('new');await next();assert.match(await page.locator('.endurance-goal-preview').innerText(),/Run 1 min × 8/);
  await context.setOffline(true);await page.getByRole('button',{name:'Start goal',exact:true}).tap();await page.getByRole('button',{name:'1 pending save',exact:true}).waitFor();
  const queued=await page.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id)));
  assert.equal(queued[0].body.args.plan.target_distance_m,3.5*1609.344);
  await context.setOffline(false);await page.waitForFunction(()=>data.endurance.active?.plan.name==='3.5 mi');await page.reload();await page.getByRole('button',{name:'Cardio',exact:true}).tap();await page.locator('.endurance-next').waitFor();
  assert.equal(await page.evaluate(()=>data.endurance.plans.length),1);assert.deepEqual(errors,[]);
  console.log(engine.name(),theme,': personalized goal, confirmation, units, placeholders, preview, validation, dismissal, offline creation passed');
 }catch(e){await page.screenshot({path:'/tmp/sunday-goal-failure.png'});console.error(await page.locator('#modal').innerText());throw e}finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
