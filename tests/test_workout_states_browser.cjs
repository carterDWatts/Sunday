const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18787';
const orders=[[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];
async function states(p,completed){
 const next=completed.indexOf(false),rows=await p.locator('.workout-set').evaluateAll(els=>els.map(el=>({state:el.dataset.state,current:el.getAttribute('aria-current'),done:el.querySelector('.workout-complete').getAttribute('aria-pressed'),mark:getComputedStyle(el.querySelector('.workout-complete path')).opacity,circle:getComputedStyle(el.querySelector('.workout-complete circle')).fill,values:[...el.querySelectorAll('input')].map(x=>x.value)})));
 assert.deepEqual(rows.map(r=>r.state),completed.map((done,i)=>done?'completed':i===next?'current':'pending'));
 assert.deepEqual(rows.map(r=>r.current),completed.map((_,i)=>i===next?'step':null));
 assert.deepEqual(rows.map(r=>r.done),completed.map(String));
 assert.deepEqual(rows.map(r=>r.mark),completed.map(done=>done?'1':'0'));
 assert.deepEqual(rows.map(r=>r.circle!=='none'),completed);
 assert.deepEqual(rows.map(r=>r.values),[['100','8'],['100','8'],['100','8']]);
}
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();
 for(const theme of ['sunday','evil-winter']){
  const p=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.addInitScript(()=>{
   window.restBellPlays=0;
   const realCreate=(window.AudioContext||window.webkitAudioContext).prototype.createBufferSource;
   (window.AudioContext||window.webkitAudioContext).prototype.createBufferSource=function(){
    const source=realCreate.call(this),start=source.start.bind(source);
    source.start=(...args)=>{window.restBellPlays++;return start(...args)};
    return source;
   };
  });
  await p.goto(`${base}/__test/start?rest=1&theme=${theme}`);await p.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
  await p.getByRole('button',{name:'Train',exact:true}).click();await p.locator('.workout-template-main[data-id=push]').click();await p.locator('.preview-start').click();
  await p.waitForSelector('#workout-sheet[open]');await p.waitForFunction(()=>document.querySelector('.workout-set.is-current'));
  await states(p,[false,false,false]);assert.equal(await p.locator('.workout-next:visible').innerText(),'Now');
  for(const order of orders){
   await p.evaluate(()=>{const w=liveWorkout();w.sets.forEach(s=>s.completed=false);keepLive(w);localStorage.removeItem(liveRestKey());redrawTraining();tickWorkoutClock()});
   await p.locator('#workout-sheet').evaluate(el=>Promise.all(el.getAnimations().map(a=>a.finished)));
   const completed=[false,false,false];
   for(const i of order){
    const before=await p.locator('.workout-set input').evaluateAll(els=>els.map(el=>el.getBoundingClientRect().y));
    await p.locator(`[data-training=complete-set][data-id="${i}"]`).tap();completed[i]=true;await states(p,completed);
    assert.equal(await p.locator('.workout-rest-slot[data-state=running]').getAttribute('data-rest-set'),String(i));
    assert.equal(await p.locator('.workout-rest-countdown small').innerText(),'Rest');
    assert.deepEqual(await p.locator('.workout-set input').evaluateAll(els=>els.map(el=>el.getBoundingClientRect().y)),before,'Completing sets never moves another row');
    if(completed.includes(false))assert.equal(await p.locator('.workout-next:visible').innerText(),'Next');
   }
  }
  await p.evaluate(()=>{const w=liveWorkout();w.sets.forEach((s,i)=>s.completed=i===0);keepLive(w);const r=currentRest();r.set_index=0;r.until=Date.now()+120000;r.duration_ms=120000;localStorage.setItem(liveRestKey(),JSON.stringify(r));redrawTraining();tickWorkoutClock()});
  await states(p,[true,false,false]);
  const original=await p.evaluate(()=>currentRest().until);await p.locator('[data-training=rest-more]').tap();assert.equal(await p.evaluate(()=>currentRest().until),original+10000);await p.locator('[data-training=rest-less]').tap();assert.equal(await p.evaluate(()=>currentRest().until),original);
  for(const width of [320,393]){await p.setViewportSize({width,height:852});assert.ok(await p.locator('#workout-sheet').evaluate(e=>e.scrollWidth<=e.clientWidth));await p.screenshot({path:`/tmp/sunday-set-states-${engine.name()}-${theme}-${width}.png`})}
  await p.waitForFunction(()=>workoutBellBuffer !== null);
  const bell = await p.evaluate(() => {
   const buffer = workoutBellBuffer, samples = buffer.getChannelData(0);
   function rms(start, end) {
    const window = samples.subarray(Math.round(start * buffer.sampleRate), Math.round(end * buffer.sampleRate));
    return Math.sqrt(window.reduce((sum, value) => sum + value * value, 0) / window.length);
   }
   return {duration: buffer.duration, first: rms(0, .025), gap: rms(.165, .190),
           second: rms(.198, .223), tail: rms(.76, .82)};
  });
  assert.ok(bell.duration < 1 && bell.duration > .7, 'The ring resolves in under one second');
  assert.ok(bell.first > .35 && bell.second > .35, 'Both hammer strikes have an audible attack');
  assert.ok(bell.second > bell.gap * 2 && bell.tail < .02, 'The second strike clears the first decay and rings out');
  const plays=await p.evaluate(()=>restBellPlays);
  await p.evaluate(()=>{const r=currentRest();r.until=Date.now()-20;localStorage.setItem(liveRestKey(),JSON.stringify(r));tickWorkoutClock();tickWorkoutClock()});
  assert.equal(await p.evaluate(()=>restBellPlays),plays+1,'Rest completion gives one two-strike bell');assert.equal(await p.locator('.workout-next:visible').innerText(),'Now');assert.equal(await p.locator('#workout-rest-timer').isVisible(),false);
  await p.locator('[data-training=complete-set][data-id="1"]').tap();await p.locator('[data-training=rest-skip]').tap();assert.equal(await p.evaluate(()=>restBellPlays),plays+1,'Skipping is silent');await states(p,[true,true,false]);
  // Native builds own audio, preventing a second web chime.
  await p.evaluate(()=>window.sundayNativeRestAlerts=true);await p.locator('[data-training=complete-set][data-id="2"]').tap();await p.evaluate(()=>{const r=currentRest();r.until=Date.now()-20;localStorage.setItem(liveRestKey(),JSON.stringify(r));tickWorkoutClock()});assert.equal(await p.evaluate(()=>restBellPlays),plays+1);
  // Supersets share the lock-screen ordering: A1, B1, A2, B2.
  await p.evaluate(()=>{const w=liveWorkout();w.sets=[0,1,2,3].map(i=>({...w.sets[0],completed:false,exercise:i<2?'Bench Press':'Row',exercise_group:i<2?'bench':'row',client_set_id:'pair'+i,superset_id:'pair'}));keepLive(w);localStorage.removeItem(liveRestKey());redrawTraining();tickWorkoutClock()});
  for(const [i,next] of [[0,2],[2,1],[1,3],[3,null]]){
   await p.locator(`[data-training=complete-set][data-id="${i}"]`).tap();assert.equal(await p.evaluate(()=>nextWorkoutSet(liveWorkout())),next);
   assert.equal(await p.locator('.workout-set.is-current').count(),next===null?0:1);
  }
  assert.deepEqual(errors,[]);await p.close();console.log(`${engine.name()} ${theme}: six completion orders, clear states, stable rows, countdown, one sound, skip, native dedup and superset order passed`);
 }
 await browser.close();
}})().catch(e=>{console.error(e);process.exit(1)});
