// Exercise the actual phone web app, durable queues and backend using the native preview fixture.
const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { webkit } = require('playwright');

(async () => {
 const browser = await webkit.launch();
 try {
  const page = await browser.newPage({serviceWorkers:'block'});
  await page.addInitScript(() => {
   window.sundayNativeWatch = window.sundayNativeWorkoutSync = true;
   window.watchMessages = {};
   window.webkit = {messageHandlers:{sunday:{postMessage(message){window.watchMessages[message.action] = message}}}};
  });
  await page.goto('http://127.0.0.1:18769/__test/start?watch=library&active=1&case='+randomUUID());
  await page.waitForFunction(() => window.watchMessages.watchLibrary?.routines.length === 3);
  const writer = randomUUID(), id = randomUUID(), now = Date.now()/1000-10;
  const {account,routines} = await page.evaluate(()=>watchMessages.watchLibrary);
  const today = await page.evaluate(()=>watchMessages.watchToday.snapshot);
  assert.equal(today.calorieProgress.actual,1890/2000);
  assert.ok(today.calorieProgress.planned > today.calorieProgress.actual);
  assert.equal(today.proteinProgress.actual,116/120);
  assert.equal(today.sleepProgress.actual,7/8);
  const routine = routines.find(r => r.id === 'push');
  const event = (kind,number,fields) => ({kind,number,account,workoutID:id,time:now+number,...fields});
  const apply = events => page.evaluate(batch=>SundayWorkoutNative.applyWatch(batch), {writer,events});
  const start = event('start',1,{routine}), first = routine.rows[0], second = routine.rows[1];
  const edit = event('edit',2,{token:first.token,previousValues:first.values,values:{...first.values,reps:9}});
  const complete = event('complete',3,{token:first.token,values:edit.values,end:now+123,duration:120});
  await apply([start,edit,complete]);
  await page.evaluate(()=>trainingQueue);
  assert.equal(await page.evaluate(()=>watchMessages.workout.snapshot?.templateValueTokens),undefined);
  assert.deepEqual(await page.evaluate(()=>liveWorkout().sets.map(r=>[r.reps,r.completed])),[[9,true],[12,false],[12,false]]);
  const originalEnd = await page.evaluate(()=>currentRest().until);
  await apply([start,edit,complete]);
  assert.equal(await page.evaluate(()=>currentRest().until),originalEnd);
  // Resolve an independent phone edit by field; a stale rest adjustment must not take the timer over.
  await page.evaluate(()=>{const w=liveWorkout();w.sets[1].weight=85.25;keepLive(w)});
  await apply([event('edit',4,{token:second.token,previousValues:second.values,values:{...second.values,weight:90,reps:7}}),
   event('rest',5,{token:first.token,previousEnd:now,end:now+50,duration:50})]);
  await page.evaluate(()=>trainingQueue);
  assert.equal(await page.evaluate(()=>currentRest().until),originalEnd);
  assert.deepEqual(await page.evaluate(()=>[liveWorkout().sets[1].weight,liveWorkout().sets[1].reps]),[85.25,7]);
  const finish = event('finish',6,{});
  await apply([finish]);
  await page.waitForFunction(()=>!workoutOutbox().length && !liveWorkout());
  assert.equal(await page.evaluate(()=>templateUpdates().length),0,'Watch finishes cannot leave unanswered prompts on the phone');
  const late = event('complete',7,{token:second.token,values:{...second.values,weight:85.25,reps:7}});
  await apply([late]); await apply([late]);
  const history = await page.evaluate(async id=>(await request('/api/state')).workouts.find(w=>w.id==='live:'+id), id);
  assert.deepEqual(history.sets.map(r=>[r.client_set_id,r.reps,r.weight]),[[first.token,9,100],[second.token,7,85.25]]);
  assert.equal(await apply([{...complete,number:8,account:'different'}]),null);
  // A layout edited on the phone can be finished on the Watch while offline.
  // No template mutation is sent until the finished session is acknowledged.
  await page.waitForFunction(()=>!offlineFlush);
  const edited=await page.evaluate(async()=>{
   const w=offlineStartWorkout('push');
   w.sets[0].rest_seconds=50;w.sets[0].completed=true;w.sets[0].weight=123.75;
   data.training.active=w;keepLive(w);await queueTrainingSave();publishNativeWorkout();
   return {id:w.id,token:w.sets[0].client_set_id,eligible:watchMessages.workout.snapshot.templateValueTokens};
  });
  assert.ok(edited.eligible.includes(edited.token));
  const watchFinish=event('finish',8,{workoutID:edited.id,time:Date.now()/1000,templateChoice:'values'});
  await page.context().setOffline(true);
  await apply([watchFinish]);await apply([watchFinish]);
  assert.deepEqual(await page.evaluate(()=>workoutOutbox().map(q=>q.template_update.scope)),['values']);
  await page.context().setOffline(false);
  await page.waitForFunction(()=>!offlineFlush&&!workoutOutbox().length&&!templateUpdates().length);
  const result=await page.evaluate(()=>data.training.routines.find(r=>r.id==='push'));
  assert.equal(result.sets[0].weight,123.75);
  assert.notEqual(result.sets[0].rest_seconds,50);
  assert.equal(result.revision,JSON.parse(routine.seed).template_revision+1);
  await page.goto('http://127.0.0.1:18769/__test/start?targets=1&case='+randomUUID());
  await page.waitForFunction(()=>window.watchMessages.watchToday?.snapshot?.calorieGoal==='1,725');
  const budget=await page.evaluate(()=>watchMessages.watchToday.snapshot);
  assert.equal(budget.calories,'1,890');
  assert.equal(budget.calorieGoal,'1,725');
  assert.equal(budget.calorieProgress.actual,1890/1725);
  assert.equal(budget.proteinGoal,'145');
  assert.equal(budget.proteinProgress.actual,116/145);
  assert.doesNotMatch(JSON.stringify(budget),/foodBudget|sharedAllowance|calorieBase|sharedCalories/);
  // A background refresh on the lifting tab deliberately preserves the visible DOM.
  // The new nutrition snapshot must still reach the native bridge.
  await page.evaluate(async () => {
   navigate('train');
   if (navigationRefresh) await navigationRefresh;
   await request('/api/action', {action:'daily_update', args:{request_id:uid(), date:data.today, calories:2033, protein_g:123.7}});
   stateLoadedAt=0;
   await refreshNavigation();
  });
  const updated = await page.evaluate(()=>watchMessages.watchToday.snapshot);
  assert.deepEqual([updated.calories,updated.protein,updated.calorieGoal,updated.proteinGoal], ['2,035','124','1,725','145']);
  console.log('Passed Watch nutrition bars, start, live edits, stable set IDs, timer ownership, account isolation and finish replay.');
 } finally { await browser.close(); }
})().catch(error => {console.error(error);process.exitCode=1});
