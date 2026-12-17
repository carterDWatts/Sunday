const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){const browser=await engine.launch();try{
 const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start?timed=1');await page.waitForSelector('#chat-message');await page.evaluate(()=>getMovements());
 await page.evaluate(()=>navigator.serviceWorker.ready);await page.waitForFunction(()=>navigator.serviceWorker.controller);
 await fetch("http://127.0.0.1:18767/__test/network?offline=1");await page.reload();await page.waitForSelector('[data-training=start-empty], .training-content',{timeout:15000});
 assert.equal(await page.evaluate(()=>view),'train');
 await page.evaluate(()=>{const w=offlineStartWorkout('push');data.training.active=w;keepLive(w);workoutSheetExpanded=true;redrawTraining()});
 await page.locator('[data-training=complete-set]').first().click();assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),true);
 await page.reload();await page.waitForSelector('.training-content');assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),true);
 await page.evaluate(()=>{workoutSheetExpanded=true;redrawTraining()});await page.locator('[data-training=finish]').click();
 await page.waitForFunction(()=>workoutOutbox().length===1);assert.equal(await page.evaluate(()=>liveWorkout()),null);assert.equal(await page.evaluate(()=>data.workouts.filter(w=>w.pending_sync).length),1);
 await page.reload();await page.getByRole('button',{name:'Train',exact:true}).click();await page.waitForSelector('.training-content');assert.equal(await page.evaluate(()=>workoutOutbox().length),1);
 await fetch("http://127.0.0.1:18767/__test/network?offline=0");await page.evaluate(()=>flushOfflineWorkouts());await page.waitForFunction(()=>workoutOutbox().length===0);
 assert.equal(await page.evaluate(()=>data.workouts.length),1);assert.equal(await page.evaluate(()=>data.workouts[0].sets[0].reps),8);
 await page.evaluate(()=>flushOfflineWorkouts());assert.equal(await page.evaluate(()=>data.workouts.length),1);
 // Repeated offline sessions remain separate and replay in sequence.
 await fetch("http://127.0.0.1:18767/__test/network?offline=1");await page.evaluate(()=>{for(const id of ['pull','legs']){const w=offlineStartWorkout(id);data.training.active=w;keepLive(w);w.sets[0].completed=true;queueOfflineEnd(w,'finish')}});
 assert.equal(await page.evaluate(()=>workoutOutbox().length),2);await fetch("http://127.0.0.1:18767/__test/network?offline=0");await page.evaluate(()=>flushOfflineWorkouts());await page.waitForFunction(()=>workoutOutbox().length===0);assert.equal(await page.evaluate(()=>data.workouts.length),3);

 // An already-acknowledged online session must still recover from the device cache.
 await page.evaluate(async()=>{const w=offlineStartWorkout('push');data.training.active=w;keepLive(w);await queueTrainingSave()});
 await fetch("http://127.0.0.1:18767/__test/network?offline=1");await page.reload();await page.waitForSelector('.training-content');assert.ok(await page.evaluate(()=>liveWorkout()?.id));
 await page.evaluate(()=>{workoutSheetExpanded=true;redrawTraining()});await page.locator('[data-training=complete-set]').first().click();await page.locator('[data-training=finish]').click();await page.locator('[data-workout-finish=done]').click();await page.waitForFunction(()=>workoutOutbox().length===1);
 await fetch("http://127.0.0.1:18767/__test/network?offline=0");await page.evaluate(()=>flushOfflineWorkouts());await page.waitForFunction(()=>workoutOutbox().length===0);assert.equal(await page.evaluate(()=>data.workouts.length),4);
 // A lost finish acknowledgement is retried with the original immutable request ID.
 await page.evaluate(async()=>{let w=offlineStartWorkout('push');data.training.active=w;keepLive(w);await queueTrainingSave();w=liveWorkout();window.originalFetch=fetch;window.fetch=async(...args)=>{const r=await originalFetch(...args);if(args[0]==='/api/action'&&JSON.parse(args[1].body).args?.intent==='finish')throw TypeError('lost acknowledgement');return r};w.sets[0].completed=true;keepLive(w);workoutSheetExpanded=true;redrawTraining()});
 await page.locator('[data-training=finish]').click();await page.waitForFunction(()=>workoutOutbox().length===1&&!offlineFlush);await page.reload();await page.waitForFunction(()=>typeof data!=='undefined'&&data&&workoutOutbox().length===0);assert.equal(await page.evaluate(()=>data.workouts.length),5);
 assert.deepEqual(errors,[]);console.log(engine.name()+': offline cold reload, completed sets restored, finish across reload, reconnect, duplicate protection, multiple queued sessions passed');
 }finally{await fetch("http://127.0.0.1:18767/__test/network?offline=0");await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
