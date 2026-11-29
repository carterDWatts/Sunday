const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start?progression=1&theme=evil-winter');await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();
 await page.waitForSelector('#workout-sheet[open]');
 assert.ok((await page.locator('.progression-offer').innerText()).includes('105 lb × 8'));
 assert.equal(await page.locator('[data-live-set="0"][data-key=weight]').inputValue(),'100');
 await page.waitForTimeout(250);await page.screenshot({path:`/tmp/sunday-progression-offer-${engine.name()}.png`});
 // Dismiss stays dismissed after refresh; no input changes and no lost session.
 await page.locator('[data-progression=dismiss]').click();assert.equal(await page.locator('.progression-offer').count(),0);
 await page.waitForFunction(()=>!trainingSyncRunning);await page.reload();await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training?.active);
 await page.getByRole('button',{name:'Resume workout',exact:true}).click();assert.equal(await page.locator('.progression-offer').count(),0);
 // A rep-range edit persists to the server and permits a fresh, explicit suggestion.
 await page.locator('[data-rep-range=live]').click();for(const [name,placeholder] of [['Minimum reps','8'],['Maximum reps','12'],['Weight increment','5']]){const input=page.getByRole('spinbutton',{name,exact:true});assert.equal(await input.inputValue(),'');assert.equal(await input.getAttribute('placeholder'),placeholder)}await page.getByRole('spinbutton',{name:'Weight increment',exact:true}).pressSequentially('2.5');await page.getByRole('button',{name:'Save range',exact:true}).click();
 assert.ok((await page.locator('.progression-offer').innerText()).includes('102.5 lb × 8'));
 await page.locator('[data-progression=apply]').click();assert.equal(await page.locator('.progression-offer').count(),0);
 for(let i=0;i<3;i++){assert.equal(await page.locator(`[data-live-set="${i}"][data-key=weight]`).inputValue(),'102.5');assert.equal(await page.locator(`[data-live-set="${i}"][data-key=reps]`).inputValue(),'8');}
 await page.locator('[data-training=complete-set][data-id="0"]').click();
 await page.locator('[data-live-set="1"][data-key=reps]').fill('7');const setBefore=await page.locator('[data-training=complete-set][data-id="1"]').boundingBox();await page.locator('[data-training=complete-set][data-id="1"]').click();const setAfter=await page.locator('[data-training=complete-set][data-id="1"]').boundingBox();assert.ok(Math.abs(setAfter.y-setBefore.y)<1,'Coaching must not move the set just checked');
 assert.ok((await page.locator('.progression-offer').innerText()).includes('100 lb × 8–12 reps'));
 const before=await page.locator('[data-training=complete-set][data-id="1"]').boundingBox();
 await page.locator('[data-progression=apply]').click();
 assert.equal(await page.locator('[data-live-set="0"][data-key=weight]').inputValue(),'102.5');assert.equal(await page.locator('[data-live-set="1"][data-key=reps]').inputValue(),'7');assert.equal(await page.locator('[data-live-set="2"][data-key=weight]').inputValue(),'100');
 assert.equal(await page.locator('.workout-set.completed').count(),2);assert.equal(await page.locator('[data-training=finish]').count(),1);assert.equal(await page.locator('#workout-rest-timer').count(),1);
 // Settings dialog and compact range cue remain readable at small widths in both themes.
 for(const theme of ['sunday','evil-winter']){
  await page.evaluate(theme=>applyTheme(theme),theme);await page.waitForTimeout(250);await page.setViewportSize({width:320,height:852});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:`/tmp/sunday-progression-${engine.name()}-${theme}.png`});
  await page.locator('[data-rep-range=live]').click();assert.ok(await page.locator('#rep-range-sheet').evaluate(e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().height<320));
  await page.screenshot({path:`/tmp/sunday-rep-range-${engine.name()}-${theme}.png`});await page.getByRole('button',{name:'Close rep range',exact:true}).click();
 }
 await page.setViewportSize({width:393,height:852});
 // Removing range removes coaching but leaves all performance untouched.
 await page.locator('[data-rep-range=live]').click();await page.getByRole('button',{name:'Remove range',exact:true}).click();assert.equal(await page.locator('.rep-range-control').innerText(),'Set rep range');
 await page.waitForFunction(()=>!trainingSyncRunning);assert.equal(await page.evaluate(()=>data.training.active.sets.some(r=>r.rep_range)),false);await page.locator('[data-rep-range=live]').click();assert.equal(await page.getByRole('spinbutton',{name:'Minimum reps',exact:true}).inputValue(),'');await page.getByRole('spinbutton',{name:'Minimum reps',exact:true}).pressSequentially('6');await page.mouse.click(5,50);assert.equal(await page.locator('#rep-range-sheet').evaluate(e=>e.open),false);assert.equal(await page.evaluate(()=>liveWorkout().sets.some(r=>r.rep_range)),false);
 await page.getByRole('button',{name:'Minimize workout',exact:true}).first().click();await page.getByRole('button',{name:'Resume workout',exact:true}).click();assert.equal(await page.locator('[data-live-set="2"][data-key=weight]').inputValue(),'100');
 await page.getByRole('button',{name:'Minimize workout',exact:true}).first().click();
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-library=options][data-id=push]').click();await page.locator('[data-library=edit]').click();
 await page.locator('[data-rep-range=template]').click();await page.getByRole('spinbutton',{name:'Minimum reps',exact:true}).fill('15');await page.getByRole('button',{name:'Save range',exact:true}).click();assert.equal(await page.locator('#rep-range-sheet').evaluate(e=>e.open),true);assert.ok((await page.locator('#rep-range-form .form-error').innerText()).includes('Minimum'));
 await page.getByRole('spinbutton',{name:'Minimum reps',exact:true}).fill('8');await page.getByRole('spinbutton',{name:'Maximum reps',exact:true}).fill('10');await page.getByRole('button',{name:'Save range',exact:true}).click();await page.locator('[data-template=save]').click();
 await page.waitForFunction(()=>data.training.routines.find(r=>r.id==='push').sets[0].rep_range.max===10);
 assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets.every(s=>s.rep_range.max===10&&s.weight===100)),true);
 assert.equal(await page.evaluate(()=>liveWorkout().sets.some(s=>s.rep_range)),false,'Template changes must not silently alter an active workout');
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': progression accept/dismiss, reload, backoff, completed-set protection, range settings, themes passed');
}})().catch(e=>{console.error(e);process.exit(1)});
