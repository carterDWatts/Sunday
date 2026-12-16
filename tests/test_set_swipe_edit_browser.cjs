const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
async function swipe(page,locator,dx=-105,dy=0){await locator.scrollIntoViewIfNeeded();const b=await locator.boundingBox();await page.mouse.move(b.x+b.width/2,b.y+b.height/2);await page.mouse.down();await page.mouse.move(b.x+b.width/2+dx,b.y+b.height/2+dy,{steps:12});await page.mouse.up()}
(async()=>{for(const engine of [chromium,webkit])for(const choice of ['keep','update']){const browser=await engine.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.emulateMedia({reducedMotion:'reduce'});
 await page.goto('http://127.0.0.1:18767/__test/start?order=1');await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);await page.getByRole('button',{name:'Train',exact:true}).click();
 await page.locator('[data-library=options][data-id=push]').click();await page.locator('[data-library=edit]').click();
 const templateRow=page.locator('#modal [data-group=bench]>.swipe-row').nth(1);
 await swipe(page,templateRow.locator('input[data-key=reps]'));assert.ok(await templateRow.evaluate(e=>e.classList.contains('is-open')));assert.equal(await page.locator('#action-sheet').evaluate(e=>e.open),false);
 await templateRow.locator('[data-template=remove-set]').click();assert.deepEqual(await page.evaluate(()=>routineDraft.sets.slice(0,2).map(s=>s.weight)),[90,110]);assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem(templateDraftKey())).sets.length),5);
 await page.locator('[data-template=exit]').click();await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();
 const row=i=>page.locator('#workout-sheet .swipe-row').nth(i);
 // Ordinary taps keep working; horizontal drags from controls never activate them.
 await page.locator('[data-training=complete-set][data-id="0"]').click();assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),true);const timer=await page.evaluate(()=>currentRest());
 for(const control of ['[data-key=weight]','[data-key=reps]','.workout-complete']){
  await swipe(page,row(0).locator(control));assert.ok(await row(0).evaluate(e=>e.classList.contains('is-open')),control);assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),true);assert.equal(await page.evaluate(()=>currentRest().until),timer.until);await page.keyboard.press('Escape');
 }
 // A small horizontal drag must not complete a different set; vertical drags don't reveal Delete.
 await swipe(page,row(1).locator('.workout-complete'),-10);assert.equal(await page.evaluate(()=>liveWorkout().sets[1].completed),false);assert.equal(await row(1).evaluate(e=>e.classList.contains('is-open')),false);
 await swipe(page,row(1).locator('[data-key=reps]'),0,-60);assert.equal(await row(1).evaluate(e=>e.classList.contains('is-open')),false);
 // Cancelled gestures leave the set and its completion state alone.
 const field=row(1).locator('[data-key=reps]');await field.scrollIntoViewIfNeeded();const b=await field.boundingBox();await page.mouse.move(b.x+10,b.y+10);await page.mouse.down();await page.mouse.move(b.x-70,b.y+10,{steps:8});await page.evaluate(()=>finishRowSwipe({pointerId:rowSwipe.pointer,type:'pointercancel'}));await page.mouse.up();assert.equal(await row(1).evaluate(e=>e.classList.contains('is-open')),false);
 if(choice==='update')await page.route('**/api/**',route=>route.abort());
 await swipe(page,row(1).locator('[data-key=reps]'));await row(1).locator('[data-training=remove-set]').click();assert.equal(await page.evaluate(()=>liveWorkout().sets.length),5);assert.equal(await page.evaluate(()=>currentRest().set_index),0);assert.equal(await page.evaluate(()=>currentRest().until),timer.until);
 await swipe(page,row(0).locator('.workout-complete'));await row(0).locator('[data-training=remove-set]').click();assert.equal(await page.evaluate(()=>currentRest()),null);assert.equal(await page.evaluate(()=>liveWorkout().sets[0].weight),110);
 await page.locator('[data-live-set="0"][data-key=weight]').fill('115');await page.locator('[data-live-set="0"][data-key=reps]').fill('9');await page.locator('[data-training=complete-set][data-id="0"]').click();assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),true);
 await page.locator('[data-training=finish]').click();await page.locator('[data-workout-finish=done]').click();await page.waitForSelector('[data-template-update='+choice+']');assert.match(await page.locator('#action-sheet').innerText(),/Set count/);await page.locator('[data-template-update='+choice+']').click();
 if(choice==='update'){await page.waitForFunction(()=>!offlineFlush);await page.unroute('**/api/**');await page.evaluate(()=>flushOfflineWorkouts())}
 await page.waitForFunction(()=>!workoutOutbox().length&&templateUpdates().every(o=>['keep','saved'].includes(o.choice)));
 const saved=await page.evaluate(async()=>{const t=await action('training',{},false);return t.routines.find(r=>r.id==='push')});assert.equal(saved.sets.length,choice==='update'?4:6);
 assert.equal(await page.evaluate(()=>data.workouts.length),1);assert.equal(await page.evaluate(()=>data.workouts[0].sets[0].weight),115);assert.equal(await page.evaluate(()=>data.workouts[0].sets[0].reps),9);assert.deepEqual(errors,[]);
 console.log(engine.name()+' '+choice+': swipe from inputs/check, cancel/vertical guards, editing, timer identity, template draft, finish choice and '+(choice==='update'?'offline template update':'unchanged template')+' passed');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
