const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const catalogue=JSON.parse(fs.readFileSync('/tmp/sunday-mobile-preview/movement-fixture.json'));
(async()=>{for(const engine of [chromium,webkit]){
 const b=await engine.launch(),p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.addInitScript(()=>window.setInterval=()=>0);await p.goto('http://127.0.0.1:18765');await p.waitForSelector('#chat-message');
 await p.evaluate(rows=>{
  window.catalogue=rows;window.calls=[];window.applied={};window.loseSave=false;window.loseFinish=false;
  const m=rows.find(m=>m.aliases.includes('iso lat bench'))||rows.find(m=>m.name.includes('Chest Press'))||rows[0];
  previewState.today='2026-11-18';previewState.workouts=[{id:'old',day:'2026-11-17',activity:'Push',sets:[{exercise:m.name,movement_id:m.id,weight:186,weight_unit:'lb',reps:8}]}];
  previewState.training={active:null,routines:[{id:'push',name:'Push day',revision:1,sets:[{exercise:m.name,movement_id:m.id,exercise_group:'bench',tracking_type:'weight_reps',weight:180,weight_unit:'lb',reps:7,rest_seconds:120,completed:false}]}]};
  const oldFetch=window.fetch;window.fetch=async(path,options)=>{
   if(path==='/api/state')return {ok:true,json:async()=>structuredClone(previewState)};
   if(path!='/api/action')return oldFetch(path,options);
   const {action,args}=JSON.parse(options.body);if(action==='movements')return {ok:true,json:async()=>({result:catalogue})};
   if(action!=='training_session')return oldFetch(path,options);
   if(args.mode==='discard'&&window.rejectDiscard){window.rejectDiscard=false;return {ok:false,status:409,json:async()=>({error:'Please retry discard.'})}}
   calls.push(structuredClone(args));
   if(applied[args.request_id])return {ok:true,json:async()=>({result:applied[args.request_id]})};
   let result;
   if(args.mode==='start'){result={id:'live',revision:1,routine_id:args.routine_id||null,activity:args.routine_id?'Push day':'Workout',date:previewState.today,started_at:new Date(Date.now()-65000).toISOString(),sets:args.routine_id?structuredClone(previewState.training.routines[0].sets):[]};previewState.training.active=result}
   else if(args.mode==='save'){if(args.expected_revision!==previewState.training.active.revision)return {ok:false,status:409,json:async()=>({error:'Revision conflict'})};result={...args,revision:args.expected_revision+1};previewState.training.active=result}
   else {result={id:'completed',day:args.date,activity:args.activity,sets:(args.sets||[]).filter(s=>s.completed)};if(args.mode==='finish')previewState.workouts.push(result);previewState.training.active=null}
   applied[args.request_id]=structuredClone(result);
   if(args.mode==='finish'&&loseFinish){loseFinish=false;throw new TypeError('Connection lost')}
   if(args.mode==='save'&&loseSave){loseSave=false;throw new TypeError('Connection lost')}
   return {ok:true,json:async()=>({result})};
  };data=structuredClone(previewState);view='train';render();
 },catalogue);
 const history=await p.evaluate(()=>JSON.stringify(data.workouts));
 await p.locator('[data-library=preview][data-id=push]').click();await p.locator('.preview-start').click();await p.waitForSelector('.workout-set');
 assert.equal(await p.locator('[data-live-set="0"][data-key=weight]').inputValue(),'180');
 await p.waitForFunction(()=>document.querySelector('[data-training=apply-previous]').textContent.includes('186'));
 assert.ok((await p.locator('[data-training=apply-previous]').innerText()).includes('× 8'));
 await p.locator('[data-training=apply-previous]').click();assert.equal(await p.locator('[data-live-set="0"][data-key=reps]').inputValue(),'8');
 await p.locator('[data-live-set="0"][data-key=weight]').fill('190');
 await p.locator('.workout-minimize').click();await p.locator('.page-tabs [data-id=today]').click();await p.locator('.page-tabs [data-id=train]').click();await p.locator('.workout-resume').click();
 assert.equal(await p.locator('[data-live-set="0"][data-key=weight]').inputValue(),'190');
 await p.locator('[data-training=complete-set]').click();assert.equal(await p.locator('[data-training=complete-set]').getAttribute('aria-pressed'),'true');assert.ok(await p.locator('#workout-rest-timer').isVisible());
 assert.equal(await p.locator('#workout-rest-progress').getAttribute('max'),'120000');
 assert.equal(await p.locator('.workout-sheet-head #workout-rest-timer').count(),0);
 assert.equal(await p.locator('#workout-rest-timer').evaluate(e=>e.closest('[data-rest-set]').dataset.restSet),'0');
 assert.equal(await p.locator('.workout-sheet-grip').evaluate(e=>getComputedStyle(e).outlineStyle),'none');
 const setRect=await p.locator('.workout-set').first().boundingBox(),timerRect=await p.locator('#workout-rest-timer').boundingBox();assert.ok(timerRect.y>=setRect.y+setRect.height-1);

 await p.evaluate(()=>{window.realNow=Date.now;const now=Date.now();Date.now=()=>now+60000;tickWorkoutClock()});
 assert.ok(Number(await p.locator('#workout-rest-progress').getAttribute('value'))<61000);
 await p.evaluate(()=>{Date.now=realNow;tickWorkoutClock()});
 // Pull the sheet down, then use Chat while the same rest timer keeps running.
 const grip=p.locator('.workout-sheet-grip'),r=await grip.boundingBox();await p.mouse.move(r.x+r.width/2,r.y+r.height/2);await p.mouse.down();await p.mouse.move(r.x+r.width/2,r.y+130,{steps:8});await p.mouse.up();
 assert.equal(await p.locator('#workout-sheet').evaluate(e=>e.open),false);
 await p.locator('.page-tabs [data-id=chat]').click();assert.match(await p.locator('.workout-resume-time').innerText(),/Rest/);assert.equal(await p.locator('.workout-resume-progress').isVisible(),true);
 await p.locator('#chat-message').fill('Workout draft');await p.locator('.workout-resume').click();assert.equal(await p.locator('[data-live-set="0"][data-key=weight]').inputValue(),'190');
 // A downward touch from blank space at the top also minimizes, without losing the draft.
 await p.locator('.workout-date').dispatchEvent('touchstart',{touches:[{identifier:1,clientX:40,clientY:180}]});
 await p.locator('.workout-date').dispatchEvent('touchmove',{touches:[{identifier:1,clientX:40,clientY:285}]});
 await p.locator('.workout-date').dispatchEvent('touchend',{touches:[]});assert.equal(await p.locator('#workout-sheet').evaluate(e=>e.open),false);
 await p.locator('.workout-resume').click();assert.equal(await p.locator('#workout-sheet').evaluate(e=>e.open),true);
 // A resting row opens the local keypad without a text field or viewport zoom.
 const scale=await p.evaluate(()=>visualViewport.scale);
 const before=await p.evaluate(()=>currentRest().until);await p.locator('[data-training=rest-more]').click();assert.equal(await p.evaluate(()=>currentRest().until),before+10000);await p.locator('[data-training=rest-less]').click();assert.equal(await p.evaluate(()=>currentRest().until),before);
 await p.locator('[data-training=add-set]').click();assert.equal(await p.locator('.workout-set').count(),2);assert.equal(await p.locator('[data-training=complete-set]').last().getAttribute('aria-pressed'),'false');
 const secondRest=p.locator('[data-live-rest="1"]');await secondRest.click();
 assert.equal(await p.locator('.rest-keypad').isVisible(),true);assert.equal(await p.evaluate(()=>visualViewport.scale),scale);
 assert.equal(await p.locator('.rest-keypad input').count(),0);
 await p.locator('[data-rest-key="1"]').click();assert.equal(await p.locator('.rest-keypad output').innerText(),'0:01');
 await p.locator('[data-rest-key="3"]').click();await p.locator('[data-rest-key="0"]').click();assert.equal(await p.locator('.rest-keypad output').innerText(),'1:30');
 await p.locator('[data-rest-key=delete]').click();assert.equal(await p.locator('.rest-keypad output').innerText(),'0:13');await p.locator('[data-rest-key="5"]').click();await p.locator('[data-rest-key=done]').click();
 assert.equal(await secondRest.innerText(),'1:35');assert.equal(await p.evaluate(()=>liveWorkout().sets[1].rest_seconds),95);
 await secondRest.click();await p.locator('[data-rest-key="2"]').click();await p.keyboard.press('Escape');assert.equal(await secondRest.innerText(),'1:35');
 // Rest belongs to the most recently completed set, including after edits above it.
 await p.locator('[data-training=complete-set]').last().click();assert.equal(await p.evaluate(()=>currentRest().set_index),1);
 await p.locator('[data-training=complete-set]').first().click();assert.equal(await p.evaluate(()=>currentRest().set_index),1);
 await p.locator('.live-exercise [data-order-kind=set]').first().click();await p.getByRole('button',{name:'Delete set',exact:true}).click();assert.equal(await p.evaluate(()=>currentRest().set_index),0);
 assert.equal(await p.locator('#workout-rest-timer').evaluate(e=>e.closest('[data-rest-set]').dataset.restSet),'0');
 await p.locator('[data-training=add-set]').click();
 // Deleting the timer's source clears it; deleting another set does not.
 await p.locator('[data-training=complete-set]').last().click();assert.equal(await p.evaluate(()=>currentRest().set_index),1);
 // Keyboard-accessible reveal uses the same delete tray as a swipe.
 await p.locator('.live-exercise [data-order-kind=set]').last().focus();await p.locator('.live-exercise [data-order-kind=set]').last().click();await p.getByRole('button',{name:'Delete set',exact:true}).click();assert.equal(await p.locator('.workout-set').count(),1);
 assert.equal(await p.evaluate(()=>currentRest()),null);
 await p.locator('[data-training=complete-set]').first().click();await p.locator('[data-training=complete-set]').first().click();
 await p.evaluate(()=>{window.realNow=Date.now;const now=Date.now();Date.now=()=>now+121000;tickWorkoutClock()});
 assert.equal(await p.locator('#workout-rest-timer').isVisible(),false);assert.equal(await p.locator('[data-live-rest="0"]').isVisible(),true);assert.equal(await p.evaluate(()=>currentRest()),null);
 await p.evaluate(()=>Date.now=realNow);
 await p.locator('[data-training=complete-set]').first().click();await p.locator('[data-training=complete-set]').first().click();
 await p.locator('[data-training=add-exercise]').click();await p.locator('#movement-search').fill('lateral raise cable');await p.locator('.movement-choice').first().click();assert.equal(await p.locator('.live-exercise').count(),2);assert.equal(await p.locator('#movement-picker').evaluate(e=>e.open),false);
 // Lost acknowledgement must retry the same request, then send any newer edits.
 await p.evaluate(async()=>{clearTimeout(trainingDebounce);await queueTrainingSave();loseSave=true;const w=liveWorkout();w.sets[0].weight=195;keepLive(w);await queueTrainingSave().catch(()=>{});const failed=JSON.parse(localStorage.getItem(livePendingKey()));window.failedID=failed.request_id;const latest=liveWorkout();latest.sets[0].weight=200;keepLive(latest);await queueTrainingSave();redrawTraining()});
 assert.equal(await p.evaluate(()=>trainingError),'');assert.equal(await p.evaluate(()=>previewState.training.active.sets[0].weight),200);
 assert.equal(await p.evaluate(()=>calls.filter(c=>c.request_id===failedID).length),2);
 assert.equal(await p.evaluate(()=>JSON.stringify(data.workouts)),history);
 for(const theme of ['sunday','evil-winter']){await p.evaluate(t=>{data.settings.theme=t;redrawTraining();tickWorkoutClock()},theme);for(const width of [320,393,1100]){await p.setViewportSize({width,height:852});assert.ok(await p.locator('.live-workout').evaluate(e=>e.scrollWidth<=e.clientWidth+1));}await p.setViewportSize({width:393,height:852});await p.screenshot({path:`/tmp/sunday-live-${theme}-${engine.name()}.png`});}
 await p.evaluate(()=>{data.settings.unit_system='metric';redrawTraining()});assert.ok(Math.abs(Number(await p.locator('[data-live-set="0"][data-key=weight]').inputValue())-90.718)<.001);
 await p.locator('[data-training=apply-previous]').first().click();assert.ok(Math.abs(Number(await p.locator('[data-live-set="0"][data-key=weight]').inputValue())-84.368)<.001);assert.equal(await p.locator('[data-live-set="0"][data-key=reps]').inputValue(),'8');
 await p.evaluate(()=>loseFinish=true);await p.locator('[data-training=finish]').click();await p.locator('.workout-minimize').click();await p.waitForSelector('[data-action=retry]');await p.locator('.main [data-action=retry]').click();await p.waitForFunction(()=>!sessionStorage.getItem('sunday-pending'));assert.equal(await p.evaluate(()=>previewState.workouts.length),2);assert.equal(await p.evaluate(()=>previewState.workouts.at(-1).sets.length),1);assert.equal(await p.evaluate(()=>localStorage.getItem(liveKey())),null);
 assert.equal(await p.evaluate(()=>JSON.stringify(previewState.workouts.slice(0,1))),history);
 // Native webviews may reject browser confirm dialogs. Discard uses app UI instead.
 await p.evaluate(()=>{window.confirm=()=>{throw Error('Browser confirm must not be used')};view='train';render()});
 await p.locator('[data-training=start]').first().click();await p.waitForSelector('#workout-sheet[open]');
 await p.locator('[data-training=discard]').click();await p.getByRole('button',{name:'Keep workout',exact:true}).click();assert.ok(await p.evaluate(()=>!!liveWorkout()));
 await p.evaluate(async()=>{clearTimeout(trainingDebounce);await trainingQueue;const w=liveWorkout();w.activity='Unfinished';w.sets=[{exercise:'Unfinished movement',weight:-1,reps:null}];keepLive(w);window.discardStart=calls.length});
 await p.evaluate(()=>window.rejectDiscard=true);await p.locator('[data-training=discard]').click();await p.locator('[data-training=discard-confirm]').click();await p.waitForFunction(()=>!trainingBusy);
 assert.match(await p.locator('#modal .form-error').innerText(),/retry discard/);assert.ok(await p.evaluate(()=>!!liveWorkout()));
 await p.locator('[data-training=discard-confirm]').click();await p.waitForFunction(()=>!trainingBusy);

 assert.equal(await p.evaluate(()=>liveWorkout()),null);assert.equal(await p.locator('.workout-resume').count(),0);assert.equal(await p.locator('#workout-sheet').count(),0);
 assert.deepEqual(await p.evaluate(()=>calls.slice(discardStart).map(c=>c.mode)),['discard']);assert.equal(await p.evaluate(()=>previewState.workouts.length),2);
 assert.deepEqual(errors,[]);await b.close();console.log(engine.name()+': template start, previous values, draft navigation, set completion/rest, picker, delete, retry idempotency, metric, finish passed');
}})().catch(e=>{console.error(e);process.exit(1)});
