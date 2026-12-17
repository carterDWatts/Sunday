// Real API, disposable accounts. Start serve_program_preview.py on port 18784.
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18784';
const initial=[[120,12],[110,11],[100,10]],records=[[200,8],[180,9],[160,10]];
const inputs=(p,target)=>p.locator(`[data-${target}-set]`).evaluateAll(els=>Array.from({length:els.length/2},(_,i)=>[Number(els[i*2].value),Number(els[i*2+1].value)]));
async function checkPrevious(p,target,expected){
 const selector=`[data-${target==='live'?'training':'template'}=apply-previous]`;
 assert.deepEqual(await p.locator(selector).allTextContents(),expected.map(([w,r])=>`${w} lb × ${r}`));
}
async function applyEverySlot(p,target){
 const expected=structuredClone(initial),attr=target==='live'?'training':'template';
 for(const index of [1,2,0]){
  await p.locator(`[data-${attr}=apply-previous][data-id="${index}"]`).tap();expected[index]=records[index];
  assert.deepEqual(await inputs(p,target),expected,'Copying Previous only edits the tapped slot');
 }
}
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();
 for(const theme of ['sunday','evil-winter']){
  const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await context.newPage(),errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  await p.goto(`${base}/__test/start?previous=1&theme=${theme}`);await p.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
  await p.getByRole('button',{name:'Train',exact:true}).click();
  await p.locator('[data-library=options][data-id=push]').click();await p.locator('[data-library=edit]').click();
  assert.deepEqual(await inputs(p,'template'),initial,'Template values are from its latest run, not its best');
  await p.evaluate(()=>refreshTemplatePrevious());await checkPrevious(p,'template',records);await applyEverySlot(p,'template');
  // Refreshing aliases/history must retain each distinct record and accessibility label.
  await p.evaluate(()=>refreshTemplatePrevious());await checkPrevious(p,'template',records);
  assert.equal(await p.locator('[data-template=apply-previous][data-id="1"]').getAttribute('aria-label'),'Apply 180 lb × 9 to Bench Press set 2');
  await p.locator('[data-template=exit]').click();
  await p.locator('.workout-template-main[data-id=push]').click();
  assert.deepEqual(await p.locator('.workout-preview p').allTextContents(),['3 working sets','120 lb × 12 · 110 lb × 11 · 100 lb × 10'],'Preview shows the latest values, independent of personal records');
  await p.locator('.preview-start').click();
  await p.waitForSelector('#workout-sheet[open]');await p.waitForFunction(()=>!trainingSyncRunning&&liveWorkout()?.revision>0);
  assert.deepEqual(await inputs(p,'live'),initial,'Starting still remembers the latest run of this template');
  await p.evaluate(()=>refreshLivePrevious());await checkPrevious(p,'live',records);await applyEverySlot(p,'live');
  assert.deepEqual(await p.evaluate(()=>liveWorkout().sets.map(s=>s.completed)),[false,false,false]);
  // Unit conversion applies only to the tapped set; reps remain the actual winning reps.
  await p.evaluate(()=>{data.settings.unit_system='metric';redrawTraining()});
  await p.locator('[data-live-set="1"][data-key=weight]').fill('50');await p.locator('[data-live-set="1"][data-key=reps]').fill('5');
  await p.locator('[data-training=apply-previous][data-id="1"]').tap();
  assert.ok(Math.abs((await inputs(p,'live'))[1][0]-81.647)<.001);assert.equal((await inputs(p,'live'))[1][1],9);
  await p.evaluate(()=>{data.settings.unit_system='imperial';redrawTraining()});
  await p.locator('[data-training=add-set]').click();assert.equal(await p.locator('[data-training=apply-previous][data-id="3"]').isDisabled(),true);
  await p.locator('.live-exercise [data-order-kind=set]').last().click();await p.getByRole('button',{name:'Delete set',exact:true}).click();
  await p.locator('.live-exercise summary').first().click();
  await p.locator('#action-sheet [data-set-tools=warmup-add]').click();
  assert.ok(await p.locator('[data-training=apply-previous][data-id="0"]').isDisabled());
  assert.deepEqual((await p.locator('[data-training=apply-previous]').allTextContents()).slice(1),records.map(([w,r])=>`${w} lb × ${r}`));
  await p.evaluate(async()=>{clearTimeout(trainingDebounce);await queueTrainingSave()});
  const offline=theme==='evil-winter';if(offline)await context.setOffline(true);
  await p.locator('[data-live-set="3"][data-key=weight]').fill('190');
  await p.locator('[data-training=complete-set][data-id="3"]').tap();
  assert.deepEqual(await p.evaluate(()=>liveWorkout().sets.map(s=>s.completed)),[false,false,false,true]);
  await p.locator('[data-training=finish]').click();await p.locator('[data-template-update=keep]').click();await p.waitForFunction(()=>!liveWorkout());
  await p.locator('[data-workout-finish=done]').click();
  if(!offline)await p.waitForFunction(()=>workoutOutbox().length===0);
  else await p.evaluate(()=>{const legacy=data.workouts.find(w=>w.pending_sync);legacy.sets[0].set_number=1;delete legacy.sets[0].exercise_set_index;delete legacy.sets[0].performance_set_index;overlayOfflineWorkouts(data)});
  assert.deepEqual(await p.evaluate(()=>{const w=data.workouts.find(w=>w.day===data.today);return w.sets.map(s=>[s.exercise_set_index??s.set_number-1,s.performance_set_index,s.weight,s.reps])}),[[3,2,190,10]],'Finishing only set 3 must not turn it into set 1');
  await p.getByRole('button',{name:'Train',exact:true}).click();await p.locator('[data-library=options][data-id=push]').click();await p.locator('[data-library=edit]').click();
  await checkPrevious(p,'template',[[200,8],[180,9],[190,10]]);
  if(offline){await context.setOffline(false);await p.evaluate(async()=>await flushOfflineWorkouts());await p.waitForFunction(()=>workoutOutbox().length===0);await p.evaluate(()=>refreshTemplatePrevious());await checkPrevious(p,'template',[[200,8],[180,9],[190,10]])}
  await p.locator('[data-template=exit]').click();await p.reload();await p.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
  await p.getByRole('button',{name:'Train',exact:true}).click();await p.locator('.workout-template-main[data-id=push]').click();await p.locator('.preview-start').click();await p.waitForSelector('#workout-sheet[open]');
  await checkPrevious(p,'live',[[200,8],[180,9],[190,10]]);assert.equal((await inputs(p,'live'))[2][0],190);
  await p.screenshot({path:`/tmp/sunday-previous-slots-${engine.name()}-${theme}.png`});
  assert.deepEqual(errors,[]);await context.close();console.log(`${engine.name()} ${theme}: template/live slot records, copy isolation, latest-run inputs, metric, skipped set, ${offline?'offline replay, ':''}reload passed`);
 }
 await browser.close();
}})().catch(e=>{console.error(e);process.exit(1)});
