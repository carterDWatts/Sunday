const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18794';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch();try{
  const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`${base}/__test/start?precision=1&theme=${theme}`);await page.waitForSelector('#chat-message');
  await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-library=options][data-id=push]').click();await page.locator('[data-library=edit]').click();
  async function entry(scope){
   const weight=page.locator(`[data-${scope}-set="0"][data-key=weight]`),reps=page.locator(`[data-${scope}-set="0"][data-key=reps]`);
   // Keyboard typing deliberately avoids fill(), which would select all on its own.
   const touchEvents=await weight.evaluateHandle(input=>{
    const events=[];
    for(const name of ['pointerdown','pointerup','click']) window.addEventListener(name,e=>{
     if(e.target===input)events.push([name,e.defaultPrevented]);
    },{once:true});
    return events;
   });
   await weight.tap();
   assert.deepEqual(await touchEvents.jsonValue(),[['pointerdown',false],['pointerup',false],['click',false]],'A touch tap reaches native input activation');
   await page.waitForFunction(input=>input.selectionStart===0&&input.selectionEnd===input.value.length,await weight.elementHandle(),{timeout:1500});
   await page.keyboard.type('32.75');assert.equal(await weight.inputValue(),'32.75');
   await weight.tap();await page.keyboard.type('40.25');assert.equal(await weight.inputValue(),'40.25','A second tap on the focused field also replaces');
   await reps.tap();await page.keyboard.type('8');assert.equal(await reps.inputValue(),'8');
   await reps.tap();await page.keyboard.press('Backspace');assert.equal(await reps.inputValue(),'');
   await page.keyboard.type('10');assert.equal(await reps.inputValue(),'10');
   await weight.focus();await page.keyboard.type('35.25');assert.equal(await weight.inputValue(),'35.25','Keyboard focus also starts replacement entry');
   // Typed characters append within the same entry; no reselection on every input event.
   await page.keyboard.type('5');assert.equal(await weight.inputValue(),'35.255');
   const hide=page.getByRole('button',{name:'Hide keyboard',exact:true});
   await hide.tap();
   assert.equal(await weight.evaluate(e=>document.activeElement===e),false);
   assert.equal(await hide.count(),0);
   assert.equal(await weight.inputValue(),'35.255');
   await weight.focus();await hide.focus();await page.keyboard.press('Enter');
   assert.equal(await hide.count(),0,'Keyboard activation dismisses the control');
   const rows=await page.evaluate(scope=>(scope==='live'?liveWorkout():routineDraft).sets.map(s=>[s.weight,s.reps]),scope);
   assert.deepEqual(rows,[[35.255,10],[28.75,12],[26.25,12]],'Neighboring sets and source precision stay intact');
   const third=page.locator(`[data-${scope}-set="2"][data-key=weight]`);
   await third.tap();await page.keyboard.type('invalid');assert.equal(await page.evaluate(scope=>(scope==='live'?liveWorkout():routineDraft).sets[2].weight,scope),null);
   await third.tap();await page.keyboard.press('Backspace');await page.keyboard.type('26.25');assert.equal(await third.inputValue(),'26.25');
   await page.screenshot({path:`/tmp/sunday-replacement-${scope}-${engine.name()}-${theme}.png`});
  }
  await entry('template');await page.locator('[data-template=exit]').click();
  await page.locator('.workout-template-main[data-id=push]').click();await page.locator('.preview-start').click();await page.waitForFunction(()=>!trainingSyncRunning&&liveWorkout()?.revision>0);
  await entry('live');
  await page.locator('[data-training=complete-set][data-id="0"]').tap();
  assert.deepEqual(await page.evaluate(()=>liveWorkout().sets.map(s=>s.completed)),[true,false,false]);assert.equal(await page.evaluate(()=>currentRest().set_index),0);
  // A drag beginning over a value reveals Delete without toggling completion or editing.
  const input=page.locator('[data-live-set="1"][data-key=weight]'),b=await input.boundingBox();
  await page.mouse.move(b.x+b.width/2,b.y+b.height/2);await page.mouse.down();await page.mouse.move(b.x-80,b.y+b.height/2,{steps:12});await page.mouse.up();
  assert.equal(await page.locator('.live-exercise .swipe-row.is-open').count(),1);
  assert.deepEqual(await page.evaluate(()=>liveWorkout().sets.map(s=>[s.weight,s.reps,s.completed])),[[35.255,10,true],[28.75,12,false],[26.25,12,false]]);
  assert.deepEqual(errors,[]);console.log(`${engine.name()} ${theme}: template/live tap replacement, retap, deletion, keyboard focus, continued entry, precision, completion and swipe passed`);
 }finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
