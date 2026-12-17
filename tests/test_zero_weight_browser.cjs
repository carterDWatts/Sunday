// Run with serve_program_preview.py on 18786. A string check catches blank fields that Number('') would turn into zero.
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18786';
(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try {
   for(const theme of ['sunday','evil-winter']){
    const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
    const page=await context.newPage(),errors=[];
    page.on('pageerror',err=>errors.push(err.message));
    const tap=name=>page.getByRole('button',{name,exact:true}).tap();
    const field=(key,scope='live')=>page.locator(`[data-${scope}-set="0"][data-key="${key}"]`);
    const start=async()=>{
     await page.locator('.workout-template-main[data-id=push]').tap();
     await tap('Start workout');
     await page.waitForFunction(()=>!trainingSyncRunning&&liveWorkout()?.revision>0);
    };
    await page.goto(base+'/__test/start?zero=1&theme='+theme);
    await tap('Train');await start();
    const check=page.locator('[data-training=complete-set][data-id="0"]');
    await field('weight').fill('');await check.tap();
    assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),false);
    await field('weight').fill('0');await field('reps').fill('12');
    await page.evaluate(async()=>{clearTimeout(trainingDebounce);await queueTrainingSave()});
    const offline=theme==='evil-winter';
    if(offline)await context.setOffline(true);
    await check.tap();
    assert.deepEqual(await page.evaluate(()=>{const s=liveWorkout().sets[0];return [s.completed,s.weight,s.reps]}),[true,0,12]);
    await tap('Finish');await page.locator('[data-workout-finish=done]').tap();
    assert.equal(await page.locator('#action-sheet[open] [data-template-update]').count(),0);
    if(offline)await context.setOffline(false);
    await page.waitForFunction(()=>!offlineFlush&&!workoutOutbox().length&&!templateUpdates().length);
    await page.reload();
    await tap('Stats');await tap('Weights');
    const card=page.locator('.workout-history-card').filter({hasText:'Decline Crunch'});
    assert.equal(await card.locator('.workout-best-row span:last-child').innerText(),'0 lb × 12');
    await card.tap();
    assert.equal(await page.locator('#modal .compact-set span:nth-child(2)').innerText(),'0 lb × 12');
    assert.equal(await page.locator('#modal .set-estimate').innerText(),'');
    await page.locator('#modal .modal-close').tap();
    await tap('Train');await tap('Options for Core');await tap('Edit template');
    assert.equal(await field('weight','template').inputValue(),'0');
    const label='Apply 0 lb × 12 to Decline Crunch set 1';
    await field('weight','template').fill('5');await tap(label);
    assert.equal(await field('weight','template').inputValue(),'0');
    await tap('Close template');await start();
    assert.equal(await field('weight').inputValue(),'0');
    assert.equal(await field('reps').inputValue(),'12');
    await field('weight').fill('20');await field('reps').fill('8');await tap(label);
    assert.equal(await field('weight').inputValue(),'0');
    assert.equal(await field('reps').inputValue(),'12');
    await page.evaluate(()=>{data.settings.unit_system='metric';redrawTraining()});
    assert.equal(await page.locator('[data-training=apply-previous]').innerText(),'0 kg × 12');
    assert.deepEqual(errors,[]);
    await context.close();
    console.log(engine.name(),theme,offline?'offline':'online','zero through completion, sync, history, template and Previous passed');
   }
  }finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
