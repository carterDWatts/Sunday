const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){const browser=await engine.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start');await page.waitForSelector('#chat-message');
 await page.evaluate(async()=>{const r=data.training.routines.find(r=>r.id==='push');await action('routine_save',{...r,expected_revision:r.revision,sets:['Bench Press','Row','Curl','Squat','Lateral Raise','Leg Press'].flatMap((exercise,i)=>Array.from({length:4},()=>({exercise,exercise_group:'g'+i,weight:100,reps:8,weight_unit:'lb',rest_seconds:120})))});await refresh();navigate('train')});
 await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();await page.waitForTimeout(350);
 for(const scope of ['live','template']){
  if(scope==='template'){await page.getByRole('button',{name:'Minimize workout',exact:true}).first().click();await page.locator('[data-library=options][data-id=push]').click();await page.locator('[data-library=edit]').click()}
  const root=scope==='live'?'#workout-sheet':'#modal',body=root+(scope==='live'?' .workout-sheet-body':' .template-body'),group=root+(scope==='live'?' [data-live-group=g3]':' [data-group=g3]');
  async function position(){await page.locator(group+' summary').evaluate(e=>e.scrollIntoView({block:'center'}));await page.waitForTimeout(100);return page.locator(body).evaluate(e=>e.scrollTop)}
  async function same(top,label){await page.waitForTimeout(150);assert.ok(Math.abs(await page.locator(body).evaluate(e=>e.scrollTop)-top)<2,engine.name()+' '+scope+' '+label+': expected '+top+' got '+await page.locator(body).evaluate(e=>e.scrollTop))}
  let top=await position();assert.ok(top>600);
  await page.locator(group+' summary').click();await same(top,'open exercise menu');await page.locator('#action-sheet [data-set-tools=superset]').click();await same(top,'open superset');await page.locator('[data-superset=toggle][data-group=g4]').click();await page.locator('[data-superset=save]').click();await same(top,'save superset');
  await page.locator(group+' .superset-link').click();await page.locator('[data-superset=cancel]').click();await same(top,'cancel superset');
  await page.locator(group+' .superset-link').click();await page.locator('[data-superset=remove]').click();await same(top,'remove superset');
  await page.locator(group+' summary').click();await page.locator('#action-sheet [data-set-tools=warmup-add]').click();await same(top,'warm-up');
  await page.locator(group+' [data-set-tools=options]').first().evaluate(e=>e.scrollIntoView({block:'center'}));top=await page.locator(body).evaluate(e=>e.scrollTop);
  await page.locator(group+' [data-set-tools=options]').first().click();await page.getByRole('button',{name:'Drop set',exact:true}).click();await same(top,'set type');
  if(scope==='live'){await page.locator(group+' [data-set-tools=options]').first().click();await page.locator('[data-set-tools=rpe]').click();await same(top,'nested RPE');await page.getByRole('button',{name:'RPE 8 out of 10'}).click();await same(top,'RPE save')}
  top=await position();await page.locator(group+' [data-rep-range]').click();await page.locator('[data-range-close]').click();await same(top,'rep range close');
  await page.locator(group+' [data-rep-range]').click();await page.getByRole('button',{name:'Save range',exact:true}).click();await same(top,'rep range save');
  await page.locator(group+' summary').click();await page.keyboard.press('Escape');await same(top,'Escape');
  await page.locator(group+' summary').click();await page.mouse.click(2,2);await same(top,'backdrop');
 }
 // The underlying Today page also stays put for non-workout overlays and refreshes.
 await page.setViewportSize({width:393,height:500});await page.evaluate(()=>{closeDialog(document.querySelector('#modal'));navigate('today');document.querySelector('.main').scrollTop=150});
 const mainTop=await page.locator('.main').evaluate(e=>e.scrollTop);assert.ok(mainTop>0);
 for(const kind of ['food','calendar','programs','actions']){
  await page.evaluate(kind=>{if(kind==='food')document.querySelector('.meal-title-button').click();if(kind==='calendar')modal('Calendar',workoutCalendarView());if(kind==='programs')programList();if(kind==='actions')actionMenu('Actions','<button type="button">Cancel</button>')},kind);
  assert.equal(await page.locator('.main').evaluate(e=>e.scrollTop),mainTop,kind+' opening keeps Today position');
  await page.keyboard.press('Escape');await page.waitForTimeout(50);
  assert.equal(await page.locator('.main').evaluate(e=>e.scrollTop),mainTop,kind+' dismissal keeps Today position');
 }
 await page.evaluate(()=>render());assert.equal(await page.locator('.main').evaluate(e=>e.scrollTop),mainTop,'menu-triggered page refresh');
 await page.evaluate(top=>document.querySelector('.main').scrollTop=top-50,mainTop);await page.waitForTimeout(200);assert.equal(await page.locator('.main').evaluate(e=>e.scrollTop),mainTop-50,'no delayed reset fights the next scroll');
 assert.deepEqual(errors,[]);console.log(engine.name()+': live/template menu open, nested menus, superset save/cancel/remove, warm-up, set type, RPE, range, Escape and backdrop preserve scroll');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
