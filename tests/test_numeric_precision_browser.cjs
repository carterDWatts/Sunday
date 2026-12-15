// Real API, synthetic accounts: presentation must never change recorded precision.
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18793';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch();try{
  const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`${base}/__test/start?precision=1&theme=${theme}`);await page.waitForSelector('#chat-message');
  await page.getByRole('button',{name:'Today',exact:true}).click();
  assert.deepEqual(await page.locator('.progress-metric-value').allTextContents(),['152.25 lb','745 cal','57 g']);
  // Exact quarter weights, hundredths, separators, zeroes, absent values, and float tails.
  assert.deepEqual(await page.evaluate(()=>[31.25,28.75,1.27,0.01,0,1000.25,31.2,31,null,1.005,0.1+0.2].map(num)),['31.25','28.75','1.27','0.01','0','1,000.25','31.2','31','—','1.01','0.3']);
  await page.getByRole('button',{name:'Stats',exact:true}).click();await page.locator('[data-action=stats-tab][data-id=body]').click();
  assert.match(await page.locator('.scan-chart').filter({hasText:'Lean mass'}).innerText(),/120\.75 lb/);
  await page.locator('.body-scan > summary').click();
  await page.locator('.scan-content > *').first().waitFor({state:'attached'});
  assert.match(await page.locator('.scan-content').innerText(),/18\.55%/);assert.match(await page.locator('.scan-content').innerText(),/1\.27 g\/cm²/);
  await page.locator('[data-action=stats-tab][data-id=strength]').click();
  const chart=page.locator('.interactive-strength').first();await chart.focus();await page.keyboard.press('ArrowRight');
  assert.match(await page.locator('.strength-readout').first().innerText(),/43\.75 lb/);assert.match(await page.locator('.strength-readout').first().innerText(),/31\.25 lb × 12/);
  await page.locator('[data-action=workout]').first().click();await page.waitForSelector('#modal[open] .compact-set');assert.match(await page.locator('#modal').innerText(),/31\.25 lb × 12/);await page.locator('#modal [data-action=close]').click();
  await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-library=options][data-id=push]').click();await page.locator('[data-library=edit]').click();
  assert.deepEqual(await page.locator('[data-template=apply-previous]').allTextContents(),['31.25 lb × 12','28.75 lb × 12','26.25 lb × 12']);
  await page.locator('[data-template=exit]').click();await page.locator('.workout-template-main[data-id=push]').click();await page.locator('.preview-start').click();
  await page.waitForFunction(()=>!trainingSyncRunning&&liveWorkout()?.revision>0);
  assert.deepEqual(await page.locator('[data-training=apply-previous]').allTextContents(),['31.25 lb × 12','28.75 lb × 12','26.25 lb × 12']);
  const weight=page.locator('[data-live-set="0"][data-key=weight]');await weight.fill('32.75');await page.locator('[data-training=apply-previous][data-id="0"]').click();assert.equal(await weight.inputValue(),'31.25');
  assert.deepEqual(await page.evaluate(()=>liveWorkout().sets.map(s=>s.weight)),[31.25,28.75,26.25]);
  // Lock-screen text shares the formatter, including when an unfinished set is copied.
  const snapshot=await page.evaluate(()=>{let captured;window.webkit={messageHandlers:{sunday:{postMessage:m=>{captured=m}}}};nativeWorkoutSignature='';publishNativeWorkout();return captured.snapshot});
  assert.equal(snapshot.sets[0].detail,'31.25 lb × 12 reps');
  await page.evaluate(async()=>{clearTimeout(trainingDebounce);await queueTrainingSave()});await page.waitForFunction(()=>!trainingSyncRunning);
  await page.screenshot({path:`/tmp/sunday-precision-${engine.name()}-${theme}.png`});
  await page.reload();await page.waitForSelector('[data-training=apply-previous][data-id="0"]',{state:'attached'});
  assert.equal(await weight.inputValue(),'31.25');assert.equal(await page.locator('[data-training=apply-previous][data-id="0"]').innerText(),'31.25 lb × 12');
  assert.equal(await page.evaluate(()=>data.scans[0].bmd_g_cm2),1.27);assert.equal(await page.evaluate(()=>data.daily.find(d=>d.day===data.today).calories),746.67);
  await page.evaluate(()=>{data.settings.unit_system='metric';redrawTraining()});
  assert.equal(await page.locator('[data-training=apply-previous][data-id="0"]').innerText(),'14.17 kg × 12');assert.equal(await weight.inputValue(),'14.175');
  assert.equal(await page.evaluate(()=>liveWorkout().sets[0].weight),31.25);
  assert.deepEqual(errors,[]);console.log(`${engine.name()} ${theme}: Today, body scans, chart selection, history, slot records, copying, persistence, units and native bridge retain precision`);
 }finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
