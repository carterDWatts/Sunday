const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){const browser=await engine.launch();try{
 const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.stack));
 async function ready(){await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training)}
 async function start(){await page.evaluate(async()=>{view='train';const w=offlineStartWorkout('push');data.training.active=w;keepLive(w);workoutSheetExpanded=true;redrawTraining();await queueTrainingSave()})}
 async function kind(value){await page.locator('[data-set-tools=options][data-index="0"]').click();assert.match(await page.locator('#action-sheet').innerText(),/RPE/);await page.locator(`[data-set-tools=kind][data-value=${value}]`).click()}
 async function finish(){await page.locator('[data-training=complete-set][data-id="0"]').click();await page.locator('[data-training=finish]').click();await page.locator('[data-workout-finish=done]').click()}
 async function drained(){await page.waitForFunction(()=>!offlineFlush&&workoutOutbox().length===0)}
 await page.goto('http://127.0.0.1:18767/__test/start?theme='+(engine===webkit?'evil-winter':'sunday'));await ready();await start();await kind('warmup');await finish();
 await page.screenshot({path:'/tmp/sunday-template-update-'+engine.name()+'.png'});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.locator('[data-template-update=keep]').click();await drained();assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets[0].set_type),'normal');
 // Accept online, including a changed set count; recorded RPE never becomes a default.
 await start();await kind('drop');await page.locator('[data-set-tools=options][data-index="0"]').click();await page.locator('[data-set-tools=rpe]').click();await page.locator('[data-set-tools=effort][data-value="8"]').click();await page.locator('[data-training=add-set]').first().click();
 await page.locator('[data-live-set="0"][data-key=weight]').fill('108.75');
 await page.locator('[data-live-set="0"][data-key=reps]').fill('11');
 await finish();
 const both=page.getByRole('button',{name:'Update template & values',exact:true});
 await both.waitFor();
 assert.deepEqual(await page.locator('#action-sheet [data-template-update]').allTextContents(),['Update template & values','Update values only','Keep template as is']);
 await page.screenshot({path:'/tmp/sunday-combined-template-'+engine.name()+'.png'});
 const save=page.waitForResponse(r=>r.url().endsWith('/api/action')&&r.request().postDataJSON()?.args?.source_workout_id);
 await both.click();
 const response=await save;
 assert.equal(response.request().postDataJSON().args.update_scope,'template');
 const saved=(await response.json()).result;
 assert.deepEqual(saved.sets.map(s=>[s.weight,s.reps]),[[108.75,11],[null,null]]);
 assert.equal(saved.sets[0].set_type,'drop');
 await page.waitForFunction(()=>templateUpdates().at(-1).choice==='saved');await drained();
 assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets.length),2);assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets[0].set_type),'drop');assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets.some(s=>s.rpe!=null)),false);
 // RPE alone must not prompt to modify a template.
 await start();await page.locator('[data-set-tools=options][data-index="0"]').click();await page.locator('[data-set-tools=rpe]').click();await page.locator('[data-set-tools=effort][data-value="9"]').click();await finish();assert.equal(await page.locator('#action-sheet').evaluate(d=>d.open),false);await drained();
 // Dismissing the choice retains it through reload. Accept offline, then sync once.
 await start();await kind('warmup');await page.waitForFunction(()=>!trainingSyncRunning);await context.setOffline(true);await finish();await page.getByRole('button',{name:'Decide later'}).click();
 await context.setOffline(false);await drained();await page.reload();await ready();await drained();await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-template-update=open]').click();await context.setOffline(true);await page.locator('[data-template-update=update]').click();
 assert.equal(await page.evaluate(()=>templateUpdates().at(-1).choice),'update');await context.setOffline(false);await page.reload();await ready();await page.waitForFunction(()=>templateUpdates().at(-1).choice==='saved');await drained();
 assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets[0].set_type),'warmup');
 // A changed template on another device is never overwritten.
 await start();await kind('normal');await page.evaluate(async()=>{const r=data.training.routines.find(r=>r.id==='push');await request('/api/action',{action:'routine_save',args:{...r,name:'Changed elsewhere',expected_revision:r.revision,request_id:uid()}})});await finish();await page.locator('[data-template-update=update]').click();await page.waitForFunction(()=>templateUpdates().at(-1).choice==='conflict');await drained();
 assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').name),'Changed elsewhere');
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-template-update=open]').click();assert.match(await page.locator('#action-sheet').innerText(),/changed|refresh/i);await page.locator('[data-template-update=keep]').click();
 // The server committed a template update but its reply was lost. Reopening retries the same ID.
 await start();await kind('normal');await finish();await page.evaluate(()=>{window.realFetch=fetch;window.fetch=async(...args)=>{const response=await realFetch(...args);if(args[0]==='/api/action'&&JSON.parse(args[1].body).args?.source_workout_id)throw TypeError('lost template reply');return response}});await page.locator('[data-template-update=update]').click();await page.waitForFunction(()=>!offlineFlush);assert.equal(await page.evaluate(()=>templateUpdates().at(-1).choice),'update');
 await page.reload();await ready();await page.waitForFunction(()=>templateUpdates().at(-1).choice==='saved');await drained();
 assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').revision),5);assert.equal(await page.evaluate(()=>data.workouts.length),6);
 // With no structural edits there is just one way to apply new values.
 await start();await page.locator('[data-live-set="0"][data-key=weight]').fill('112.5');await finish();
 const values=page.getByRole('button',{name:'Update values only',exact:true});
 await values.waitFor();
 assert.equal(await both.count(),0);
 const update=page.waitForResponse(r=>r.url().endsWith('/api/action')&&r.request().postDataJSON()?.args?.source_workout_id);
 await values.click();
 const result=await update;
 assert.equal(result.request().postDataJSON().args.update_scope,'values');
 assert.equal((await result.json()).result.sets[0].weight,112.5);
 await drained();
 assert.deepEqual(errors,[]);console.log(engine.name()+': combined and values-only updates, RPE, decline, no-change finish, offline recovery, conflict and lost acknowledgement passed');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
