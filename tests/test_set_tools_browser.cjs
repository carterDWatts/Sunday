const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){const browser=await engine.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];page.on('pageerror',e=>errors.push(e.stack));
 await page.goto('http://127.0.0.1:18767/__test/start?timed=1');await page.waitForSelector('#chat-message');
 await page.evaluate(async()=>{const r=data.training.routines.find(r=>r.id==='push');await action('routine_save',{...r,expected_revision:r.revision,sets:['Bench Press (Barbell)','Lat Pulldown (Cable)'].flatMap((exercise,i)=>Array.from({length:3},()=>({exercise,exercise_group:'g'+i,weight:100,reps:8,weight_unit:'lb',rest_seconds:120}))) });await refresh()});
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();await page.waitForFunction(()=>!trainingSyncRunning);
 const options=i=>page.locator(`[data-set-tools=options][data-index="${i}"]`);
 await options(0).click();await page.locator('[data-set-tools=kind][data-value=warmup]').click();assert.equal(await options(0).getAttribute('data-kind'),'warmup');assert.match(await options(0).innerText(),/^W/);
 await options(2).click();await page.locator('[data-set-tools=kind][data-value=drop]').click();assert.equal(await options(2).getAttribute('data-kind'),'drop');assert.match(await options(2).innerText(),/^D/);
 await options(1).click();await page.locator('[data-set-tools=rpe]').click();await page.locator('[data-set-tools=effort][data-value="8"]').click();assert.match(await options(1).innerText(),/8/);
 await page.locator('[data-live-group=g0] summary').click();await page.locator('[data-set-tools=superset][data-group=g0]:visible').click();await page.locator('[data-superset=toggle][data-group=g1]').click();await page.locator('[data-superset=save]').click();assert.equal(await page.locator('.live-exercise[data-superset]').count(),2);
 // Warm-up rests; the first paired working set waits for the matching exercise.
 await page.locator('[data-training=complete-set][data-id="0"]').click();assert.equal(await page.evaluate(()=>currentRest()?.set_index),0);
 await page.locator('[data-training=complete-set][data-id="1"]').click();assert.equal(await page.evaluate(()=>currentRest()),null);
 await page.locator('[data-training=complete-set][data-id="3"]').click();assert.equal(await page.evaluate(()=>currentRest()?.set_index),3);
 await page.waitForFunction(()=>!trainingSyncRunning);await page.reload();await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training&&liveWorkout());if(!await page.locator('#workout-sheet[open]').count())await page.getByRole('button',{name:'Resume workout',exact:true}).first().click();
 assert.equal(await page.evaluate(()=>liveWorkout().sets[0].set_type),'warmup');assert.equal(await page.evaluate(()=>liveWorkout().sets[1].rpe),8);assert.equal(await page.evaluate(()=>liveWorkout().sets[2].set_type),'drop');
 // New set identity must not alias its copied neighbor. Native actions target stable IDs after a deletion.
 await page.locator('[data-training=add-set][data-id=g0]').click();assert.equal(await page.evaluate(()=>new Set(liveWorkout().sets.map(s=>s.client_set_id)).size),7);
 await page.evaluate(()=>{window.nativeMessages=[];window.webkit={messageHandlers:{sunday:{postMessage:m=>nativeMessages.push(m)}}};publishNativeWorkout()});
 const token=await page.evaluate(()=>liveWorkout().sets[5].client_set_id);
 await page.evaluate(()=>document.querySelector('[data-training=remove-set][data-id="2"]').click());
 await page.evaluate(token=>{const w=liveWorkout();SundayWorkoutNative.receive([{id:'native-a',account:data.account.id,workoutID:w.id,action:'complete',setToken:token,restSet:token,restEnd:Date.now()/1000+120,restDuration:120}])},token);
 assert.equal(await page.evaluate(token=>liveWorkout().sets.find(s=>s.client_set_id===token).completed,token),true);
 assert.equal(await page.evaluate(()=>liveWorkout().sets[2].completed),false);
 for(const theme of ['sunday','evil-winter']){await page.evaluate(theme=>applyTheme(theme),theme);await page.screenshot({path:`/tmp/sunday-set-tools-${engine.name()}-${theme}.png`});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));}
 await page.locator('[data-training=finish]').click();await page.locator('[data-template-update=keep]').click();await page.locator('[data-workout-finish=done]').click();await page.waitForFunction(()=>workoutOutbox().length===0);assert.equal(await page.evaluate(()=>data.workouts.length),1);
 assert.equal(await page.evaluate(()=>data.workouts[0].sets[0].set_type),'warmup');assert.equal(await page.evaluate(()=>data.workouts[0].sets[1].rpe),8);assert.ok(await page.evaluate(()=>data.workouts[0].sets[1].superset_id));
 // Program breakdown is behind one disclosure and reflects only actually finished sets.
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-program=detail]').first().click();await page.locator('.program-volume > summary').click();assert.match(await page.locator('.program-volume').innerText(),/Chest/);await page.screenshot({path:`/tmp/sunday-program-volume-${engine.name()}.png`});
 assert.deepEqual(errors,[]);console.log(engine.name()+': set types, effort, superset rest, reload, stable native set IDs, finish and program volume passed');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
