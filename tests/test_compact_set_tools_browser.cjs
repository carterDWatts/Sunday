const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){const browser=await engine.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];page.on('pageerror',e=>errors.push(e.stack));
 await page.goto('http://127.0.0.1:18767/__test/start?theme='+theme);await page.waitForSelector('#chat-message');
 await page.evaluate(async()=>{const r=data.training.routines.find(r=>r.id==='push');await action('routine_save',{...r,expected_revision:r.revision,sets:['Bench Press','Row','Curl'].flatMap((exercise,i)=>Array.from({length:2},()=>({exercise,exercise_group:'g'+i,weight:100,reps:8,weight_unit:'lb',rest_seconds:120})))});await refresh();view='train';render()});
 if(theme==='sunday')assert.equal(await page.locator('.workout-quick-start').evaluate(e=>getComputedStyle(e).color),'rgb(0, 0, 0)');
 await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();
 await page.locator('[data-set-tools=options][data-index="0"]').click();let box=await page.locator('#action-sheet').boundingBox();assert.ok(box.width<=280&&box.height<280);assert.ok(box.y>=12&&box.y+box.height<=840);
 await page.screenshot({path:`/tmp/sunday-compact-${engine.name()}-${theme}-set.png`});
 // Backdrop closes without completing or changing the underlying set.
 await page.mouse.click(385,20);assert.equal(await page.locator('#action-sheet').evaluate(d=>d.open),false);assert.equal(await page.evaluate(()=>liveWorkout().sets[0].completed),false);
 await page.locator('[data-set-tools=options][data-index="0"]').click();await page.locator('[data-set-tools=kind][data-value=failure]').click();assert.equal(await page.evaluate(()=>liveWorkout().sets[0].set_type),'failure');
 await page.locator('[data-training=complete-set][data-id="0"]').click();const restId=await page.evaluate(()=>liveWorkout().sets[currentRest().set_index].client_set_id);
 await page.locator('[data-live-group=g0] summary').click();await page.screenshot({path:`/tmp/sunday-compact-${engine.name()}-${theme}-exercise.png`});await page.locator('#action-sheet [data-set-tools=warmup-add]').click();
 assert.equal(await page.evaluate(()=>liveWorkout().sets[0].set_type),'warmup');assert.equal(await page.evaluate(()=>liveWorkout().sets[0].weight),null);assert.equal(await page.evaluate(()=>currentRest().set_index),1);assert.equal(await page.evaluate(()=>liveWorkout().sets[currentRest().set_index].client_set_id),restId);
 async function picker(){await page.locator('[data-live-group=g0] summary').click();await page.locator('#action-sheet [data-set-tools=superset]').click()}
 await picker();await page.locator('[data-superset=toggle][data-group=g1]').click();await page.locator('[data-superset=cancel]').click();assert.equal(await page.evaluate(()=>liveWorkout().sets.some(s=>s.superset_id)),false);
 await picker();await page.locator('[data-superset=toggle][data-group=g1]').click();await page.locator('[data-superset=toggle][data-group=g2]').click();await page.screenshot({path:`/tmp/sunday-compact-${engine.name()}-${theme}-picker.png`});await page.locator('[data-superset=save]').click();
 assert.equal(await page.locator('.live-exercise[data-superset]').count(),3);assert.equal(await page.locator('.superset-link').count(),3);
 await page.screenshot({path:`/tmp/sunday-compact-${engine.name()}-${theme}-paired.png`});
 await page.locator('.superset-link').first().click();await page.locator('[data-superset=toggle][data-group=g2]').click();await page.locator('[data-superset=save]').click();assert.equal(await page.locator('.live-exercise[data-superset]').count(),2);
 await page.locator('.superset-link').first().click();await page.locator('[data-superset=remove]').click();assert.equal(await page.locator('.live-exercise[data-superset]').count(),0);
 await page.locator('[data-set-tools=options][data-index="6"]').click();box=await page.locator('#action-sheet').boundingBox();assert.ok(box.y>=12&&box.y+box.height<=840);await page.mouse.click(385,20);
 await page.waitForFunction(()=>!trainingSyncRunning);await page.reload();await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);assert.equal(await page.evaluate(()=>liveWorkout().sets[1].set_type),'failure');// The same selection overlay is used by the template editor, without touching the active workout.
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-library=options][data-id=push]').click();await page.locator('#action-sheet [data-library=edit]').click();
 await page.locator('#modal [data-group=g0] summary').click();await page.locator('#action-sheet [data-set-tools=superset]').click();await page.locator('[data-superset=toggle][data-group=g1]').click();await page.locator('[data-superset=save]').click();assert.equal(await page.locator('#modal .template-exercise[data-superset]').count(),2);
 await page.locator('#modal [data-group=g0] summary').click();await page.locator('#action-sheet [data-set-tools=warmup-add]').click();await page.locator('[data-template=save]').click();await page.waitForFunction(()=>!templateBusy);assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets[0].set_type),'warmup');assert.equal(await page.evaluate(()=>liveWorkout().sets.some(s=>s.superset_id)),false);
 assert.deepEqual(errors,[]);
 console.log(engine.name()+' '+theme+': compact anchored overlays, backdrop, failure, warm-up timer identity, superset cancel/select/save/edit/remove passed');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
