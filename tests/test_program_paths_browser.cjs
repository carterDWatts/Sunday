const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start');await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.getByRole('button',{name:'Manage',exact:true}).click();await page.getByRole('button',{name:'+ New program',exact:true}).click();
 await page.locator('#program-form [name=name]').fill('Shared then split');await page.locator('[name=mode]').selectOption('flexible');await page.locator('[data-program=add-workout]').click();await page.locator('[data-program-step="0"]').selectOption('push');
 await page.locator('[data-program=add-paths]').click();await page.locator('[data-path-name="0"]').fill('Combined');await page.locator('[data-path-workout="0"]').selectOption('pull');await page.locator('[data-path-name="1"]').fill('Split');await page.locator('[data-path-workout="1"]').selectOption('pull');await page.locator('[data-path-edit=add][data-path="1"]').click();await page.locator('[data-path-workout="1"][data-index="1"]').selectOption('legs');
 await page.locator('[data-path-edit=save]').click();assert.equal(await page.locator('.program-choice-step').count(),1);
 assert.equal(await page.locator('.program-choice-step .program-route').count(),2);
 assert.equal(await page.locator('.program-choice-step [data-program=edit-paths]').innerText(),'Edit paths');
 assert.ok(!(await page.locator('.program-choice-step').innerText()).includes('Step 2'));
 // The diagram stays readable with real-length movement names and narrow phones.
 await page.evaluate(()=>{data.training.routines.find(r=>r.id==='push').name='A: Chest, shoulders, triceps, abs';data.training.routines.find(r=>r.id==='pull').name='B: Back, shoulders, arms';data.training.routines.find(r=>r.id==='legs').name='D1: Chest, shoulders, legs';drawProgramEditor()});
 for(const width of [320,393])for(const theme of ['sunday','evil-winter']){
  await page.setViewportSize({width,height:852});await page.evaluate(t=>{data.settings.theme=t;document.documentElement.dataset.theme=t},theme);await page.waitForTimeout(250);
  await page.locator('.program-choice-step').scrollIntoViewIfNeeded();assert.ok(await page.locator('#program-sheet').evaluate(e=>e.scrollWidth<=e.clientWidth));
  await page.screenshot({path:`/tmp/program-branch-editor-${engine.name()}-${theme}-${width}.png`});
 }
 await page.setViewportSize({width:393,height:852});await page.evaluate(()=>{[['push','Push'],['pull','Pull'],['legs','Legs']].forEach(([id,n])=>data.training.routines.find(r=>r.id===id).name=n);drawProgramEditor()});
 // Draft edits cancel without leaking into the program.
 await page.locator('[data-program=edit-paths]').click();await page.locator('[data-path-name="0"]').fill('Discard this name');await page.locator('[data-path-edit=cancel]').click();assert.ok(!(await page.locator('.program-choice-step').innerText()).includes('Discard this name'));
 await page.locator('#program-form [type=submit]').click();await page.waitForSelector('#program-activate-form');await page.locator('[name=reset_kind]').selectOption('weekly');assert.equal(await page.locator('[name=path_id]').inputValue(),'');await page.locator('[name=start_index]').selectOption('0');await page.locator('#program-activate-form [type=submit]').click();await page.waitForFunction(()=>!document.querySelector('#program-sheet').open);
 await page.getByRole('button',{name:'Today',exact:true}).click();
 assert.equal(await page.evaluate(()=>data.training.program_state.path_id),null);
 assert.equal(await page.locator('.today-workout [data-program=choose-path]').count(),0);
 // Reach the fork naturally, without choosing a route during setup.
 await page.locator('.today-workout-entry').click();await page.locator('#modal [data-training=start]').click();await page.waitForSelector('#workout-sheet[open]');
 await page.locator('[data-training=complete-set]').first().click();await page.locator('[data-training=finish]').click();await page.waitForFunction(()=>!liveWorkout()&&data.training.scheduled_workout.period_completed===1);
 assert.equal(await page.evaluate(()=>data.training.program_state.path_id),null);
 // The overview offers the same picker at the current decision point.
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('.program-current').click();
 await page.locator('#program-sheet [data-program=choose-path]').click();assert.equal(await page.locator('[data-path-preview]').count(),2);
 await page.locator('[data-path-close]').click();await page.locator('[data-program=close]').click();await page.getByRole('button',{name:'Today',exact:true}).click();assert.ok((await page.locator('.today-workout').innerText()).includes('1 of 2–3'));
 await page.locator('.today-workout [data-program=choose-path]').click();assert.equal(await page.locator('[data-path-preview]').count(),2);
 for(const theme of ['sunday','evil-winter']){await page.evaluate(t=>{data.settings.theme=t;document.documentElement.dataset.theme=t},theme);assert.ok(await page.locator('#path-picker').evaluate(e=>e.scrollWidth<=e.clientWidth));await page.waitForTimeout(250);await page.screenshot({path:`/tmp/sunday-path-picker-${engine.name()}-${theme}.png`})}
 // Outside dismissal does not start or choose a workout.
 await page.mouse.click(8,50);assert.equal(await page.locator('#path-picker').evaluate(e=>e.open),false);assert.equal(await page.evaluate(()=>data.training.program_state.path_id),null);
 await page.locator('.today-workout [data-program=choose-path]').click();await page.locator('[data-path-preview]').filter({hasText:'Split'}).click();await page.locator('#modal [data-training=start]').click();await page.waitForSelector('#workout-sheet[open]');await page.waitForFunction(()=>!trainingSyncRunning&&liveWorkout().revision>0);
 assert.equal(await page.evaluate(()=>liveWorkout().program_context.path_id),await page.evaluate(()=>data.training.programs.find(p=>p.name==='Shared then split').steps[1].paths[1].id));
 await page.locator('[data-training=discard]').click();await page.locator('[data-training=discard-confirm]').click();await page.waitForFunction(()=>!liveWorkout());await page.waitForFunction(()=>data.training.scheduled_workout.next_name==='Choose a path');
 // Finish split's first workout: the second remains required.
 await page.locator('.today-workout [data-program=choose-path]').click();await page.locator('[data-path-preview]').filter({hasText:'Split'}).click();await page.locator('#modal [data-training=start]').click();await page.waitForSelector('#workout-sheet[open]');await page.locator('[data-training=complete-set]').first().click();await page.locator('[data-training=finish]').click();await page.waitForFunction(()=>!liveWorkout()&&data.training.scheduled_workout.period_completed===2);assert.equal(await page.evaluate(()=>data.training.scheduled_workout.length),3);assert.equal(await page.evaluate(()=>data.training.scheduled_workout.next_name),'Legs');
 // Reload keeps the branch; setup lists expanded indices.
 await page.reload();await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('.program-current').click();assert.ok((await page.locator('.program-schedule').innerText()).includes('Split'));assert.ok(!(await page.locator('.program-schedule').innerText()).includes('Combined'));await page.locator('[data-program=activate-form]').click();assert.equal(await page.locator('[name=start_index] option').count(),3);
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': visual editor, defer choice, shared workout completion, overview/Today picker, cancel, backdrop, discard, completion, reload passed');
}})().catch(e=>{console.error(e);process.exit(1)});
