// Exercise real event handlers against the synthetic native-preview backend only.
// Run: node tests/test_workout_flow_matrix.cjs (serve_native_preview.py on port 18766)
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base='http://127.0.0.1:18766/';
const permutations=[[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];
async function setup(browser,{width=393,theme='evil-winter',network='fast'}={}){
 const context=await browser.newContext({viewport:{width,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await context.newPage();
 const errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto(base);await p.waitForSelector('#chat-message');
 await p.evaluate(({theme,network})=>{
  nativeState.settings.theme=theme;window.flowCalls=[];window.failSaves=false;window.loseAck=false;
  const original=window.fetch;window.fetch=async(path,opts)=>{
   const args=path==='/api/action'?JSON.parse(opts.body).args:null;
   if(args?.mode){flowCalls.push(structuredClone(args));if(args.mode==='save'&&failSaves)throw TypeError('Offline');if(network==='slow')await new Promise(r=>setTimeout(r,80));}
   const result=await original(path,opts);if(args?.mode==='save'&&loseAck){loseAck=false;throw TypeError('Lost acknowledgement')}return result;
  };data.settings.theme=theme;applyTheme(theme);
 },{theme,network});
 await p.getByRole('button',{name:'Train',exact:true}).click();await p.locator('[data-library=preview]').click();await p.getByRole('button',{name:'Start workout',exact:true}).click();await p.locator('[data-training=complete-set]').first().waitFor();await p.locator('#workout-sheet').evaluate(async e=>await Promise.all(e.getAnimations().map(a=>a.finished)));
 return {p,context,errors};
}
const check=(p,i)=>p.locator(`[data-training=complete-set][data-id="${i}"]`);
async function invariant(p,completed){
 assert.deepEqual(await p.evaluate(()=>liveWorkout()?.sets.map(s=>s.completed)),completed);
 const rows=await p.locator('.workout-set').evaluateAll(els=>els.map(el=>({completed:el.classList.contains('completed'),checked:el.querySelector('.workout-complete').getAttribute('aria-pressed'),inputs:[...el.querySelectorAll('[data-live-set]')].map(input=>({index:Number(input.dataset.liveSet),key:input.dataset.key,value:input.value,background:getComputedStyle(input).backgroundColor}))})));
 assert.deepEqual(rows.map(r=>r.completed),completed,'The rendered row styling must match the checked set, including its neighbors');
 assert.deepEqual(rows.map(r=>r.checked),completed.map(String));
 for(let i=0;i<rows.length;i++)for(const input of rows[i].inputs){
  assert.equal(input.index,i,'Input belongs to the same row as its check');
  assert.equal(input.background==='rgba(0, 0, 0, 0)',completed[i],'Only completed rows lose their input backgrounds');
 }

 assert.equal(await p.evaluate(()=>flowCalls.filter(c=>c.mode==='finish'||c.mode==='discard').length),0,'Set controls must never end a workout');
 assert.equal(await p.locator('#workout-sheet').evaluate(e=>e.open),true);
 assert.equal(await p.evaluate(()=>data.workouts.length),0,'History must remain untouched');
}
(async()=>{let count=0;for(const engine of [chromium,webkit].filter(e=>!process.env.FLOW_ENGINE||e.name()===process.env.FLOW_ENGINE)){
 const browser=await engine.launch();
 // 32 combinations per engine: theme × width × network × entry path.
 for(const theme of (process.env.FLOW_EDGES_ONLY?[]:['sunday','evil-winter']))for(const width of [320,393])for(const network of ['fast','slow'])for(const entry of ['idle','weight','reps','rest-pad']){
  const {p,context,errors}=await setup(browser,{theme,width,network});
  try{
   if(['weight','reps'].includes(entry))await p.locator(`[data-live-set="0"][data-key="${entry}"]`).fill(entry==='weight'?'140':'10');
   if(entry==='rest-pad'){await p.locator('[data-live-rest="0"]').click();await p.locator('[data-rest-key="1"]').click();await p.locator('[data-rest-key="0"]').click();await p.locator('[data-rest-key="0"]').click();}
   await p.evaluate(()=>{window.originalCheck=document.querySelector('[data-training=complete-set][data-id="0"]');window.originalInput=document.querySelector('[data-live-set="1"][data-key=reps]')});
   const nextBefore=await check(p,1).boundingBox();await check(p,0).tap();await invariant(p,[true,false,false]);
   assert.equal(await p.evaluate(()=>originalCheck===document.querySelector('[data-training=complete-set][data-id="0"]')),true,'Completing a set must preserve the button and input DOM');
   assert.equal(await p.evaluate(()=>originalInput===document.querySelector('[data-live-set="1"][data-key=reps]')),true);
   const nextAfter=await check(p,1).boundingBox();assert.ok(Math.abs(nextAfter.y-nextBefore.y)<2,`Completing a set must not move the next check target: ${nextBefore.y} -> ${nextAfter.y}`);
   assert.equal(await p.evaluate(()=>currentRest().set_index),0);
   // A finger can drift 10px across a check without turning into a delete swipe.
   const r=await check(p,1).boundingBox();await p.mouse.move(r.x+r.width/2,r.y+r.height/2);await p.mouse.down();await p.mouse.move(r.x+r.width/2-10,r.y+r.height/2,{steps:3});await p.mouse.up();await invariant(p,[true,true,false]);
   assert.equal(await p.locator('.live-exercise .is-open').count(),0);
   await p.locator('.workout-minimize').click();await p.getByRole('button',{name:'Today',exact:true}).click();await p.getByRole('button',{name:'Chat',exact:true}).click();await p.locator('#chat-message').fill('Keep my draft');await p.locator('.workout-resume').click();await invariant(p,[true,true,false]);
   await check(p,2).tap();await invariant(p,[true,true,true]);
   await p.evaluate(async()=>{clearTimeout(trainingDebounce);await queueTrainingSave()});assert.deepEqual(await p.evaluate(()=>nativeState.training.active.sets.map(s=>s.completed)),[true,true,true]);
   // Only the explicitly chosen finishing or discard path may end the workout.
   if(entry==='idle'||entry==='weight'){await p.locator('[data-training=finish]').click();await p.waitForFunction(()=>!liveWorkout());assert.equal(await p.evaluate(()=>nativeState.workouts.length),1);assert.equal(await p.evaluate(()=>nativeState.workouts[0].sets.length),3);}
   else{await p.locator('[data-training=discard]').click();await p.getByRole('button',{name:'Keep workout',exact:true}).click();await invariant(p,[true,true,true]);await p.locator('[data-training=discard]').click();await p.locator('[data-training=discard-confirm]').click();await p.waitForFunction(()=>!liveWorkout());assert.equal(await p.evaluate(()=>nativeState.workouts.length),0);}
   assert.deepEqual(errors,[]);count++;
  }catch(e){await p.screenshot({path:`/tmp/workout-flow-failure-${engine.name()}.png`});throw Error(`${engine.name()} ${theme}/${width}/${network}/${entry}: ${e.stack}`)}finally{await context.close()}

 }
 // All six completion orders, with undo and editing while the save is offline.
 for(const order of (process.env.FLOW_EDGES_ONLY?[]:permutations)){const {p,context,errors}=await setup(browser);try{
  await p.evaluate(()=>{failSaves=true;const w=liveWorkout();w.sets.forEach((s,i)=>{s.weight=115+i*20;s.reps=6+i*2});keepLive(w);redrawTraining()});const expected=[false,false,false];
  for(const i of order){
   const before=await p.locator('.workout-set input').evaluateAll(els=>els.map(e=>({value:e.value,background:getComputedStyle(e).backgroundColor,color:getComputedStyle(e).color})));
   await check(p,i).tap();expected[i]=true;await invariant(p,expected);
   const after=await p.locator('.workout-set input').evaluateAll(els=>els.map(e=>({value:e.value,background:getComputedStyle(e).backgroundColor,color:getComputedStyle(e).color})));
   assert.deepEqual(after.map(e=>e.value),before.map(e=>e.value),'Checking a set must never change any weight or rep value');
   for(let j=0;j<after.length;j++)if(Math.floor(j/2)!==i)assert.deepEqual(after[j],before[j],'Checking a set must leave neighboring input boxes unchanged');assert.equal(await p.evaluate(()=>currentRest().set_index),i);}
  await check(p,order[0]).tap();expected[order[0]]=false;await invariant(p,expected);assert.equal(await p.evaluate(()=>currentRest().set_index),order[2]);
  await p.evaluate(()=>{failSaves=false;loseAck=true});await p.evaluate(async()=>{await queueTrainingSave().catch(()=>{});await queueTrainingSave()});assert.deepEqual(await p.evaluate(()=>nativeState.training.active.sets.map(s=>s.completed)),expected);
  assert.deepEqual(errors,[]);count++;
 }finally{await context.close()}}
 // Validation by tracking type, including time and distance, must never finish or silently mark invalid sets.
 for(const [kind,key,invalid,valid] of [['weight_reps','reps','0','8'],['assisted_reps','weight','-1','20'],['reps','reps','1.5','12'],['duration','duration_seconds','0','45'],['distance_duration','distance','-1','2']]){
  const {p,context,errors}=await setup(browser);try{
   await p.evaluate(kind=>{const w=liveWorkout();w.sets[0]={...w.sets[0],tracking_type:kind,distance:1,distance_unit:'km',duration_seconds:45};keepLive(w);redrawTraining()},kind);
   const input=p.locator(`[data-live-set="0"][data-key="${key}"]`);await input.fill(invalid);await check(p,0).click();await invariant(p,[false,false,false]);assert.equal(await p.locator('#toast.error').isVisible(),true);
   await input.fill(valid);await check(p,0).click();await invariant(p,[true,false,false]);assert.deepEqual(errors,[]);count++;
  }finally{await context.close()}
 }
 // A cancelled press is not a check; a double touch is one toggle, not selection.
 {const {p,context,errors}=await setup(browser);try{
  const r=await check(p,0).boundingBox();await p.mouse.move(r.x+22,r.y+22);await p.mouse.down();await p.mouse.move(r.x+2,r.y+22,{steps:3});await p.mouse.up();await invariant(p,[false,false,false]);
  await p.touchscreen.tap(r.x+22,r.y+22);await p.touchscreen.tap(r.x+22,r.y+22);await invariant(p,[true,false,false]);
  assert.equal(await p.evaluate(()=>window.getSelection().toString()),'');await check(p,0).focus();await p.keyboard.press('Space');await invariant(p,[false,false,false]);
  await p.evaluate(()=>{const w=liveWorkout();w.sets=Array.from({length:12},()=>({...w.sets[0],completed:false}));keepLive(w);localStorage.removeItem(liveRestKey());redrawTraining()});
  await p.locator('[data-live-rest="11"]').scrollIntoViewIfNeeded();await p.locator('[data-live-rest="11"]').tap();await p.locator('[data-rest-key="3"]').tap();await check(p,11).tap();
  await invariant(p,Array.from({length:12},(_,i)=>i===11));assert.deepEqual(errors,[]);count++;
 }finally{await context.close()}}
 await browser.close();console.log(engine.name()+': matrix and completion-order permutations passed');
}console.log(`${count} workout flow permutations passed`);})().catch(e=>{console.error(e);process.exit(1)});
