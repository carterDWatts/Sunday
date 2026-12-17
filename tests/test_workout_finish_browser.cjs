const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){const browser=await engine.launch();try{
 const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start?records=1&theme='+theme);await page.waitForSelector('#chat-message');
 async function start(){await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();await page.waitForFunction(()=>!trainingSyncRunning)}
 async function complete(edited=false){for(let i=0;i<3;i++)await page.locator(`[data-training=complete-set][data-id="${i}"]`).click();await page.locator('[data-training=finish]').click();if(edited)await page.locator('[data-template-update=keep]').click();await page.waitForSelector('.workout-finish-sheet[open]')}
 await start();await complete();
 const sheet=page.locator('.workout-finish-sheet');assert.equal(await sheet.locator('.workout-pr').count(),3);assert.match(await sheet.innerText(),/Weight PR.*110 lb/s);assert.match(await sheet.innerText(),/Volume PR.*3,300 lb/s);assert.match(await sheet.innerText(),/Est. 1RM PR.*146\.67 lb/s);
 for(const width of [320,393]){await page.setViewportSize({width,height:852});assert.ok(await sheet.evaluate(e=>e.scrollWidth<=e.clientWidth));await page.screenshot({path:`/tmp/sunday-workout-pr-${engine.name()}-${theme}-${width}.png`})}
 await page.waitForFunction(()=>!offlineFlush&&!workoutOutbox().length);assert.equal(await sheet.locator('.workout-pr').count(),3);await page.locator('[data-workout-finish=done]').click();await page.waitForFunction(()=>!document.querySelector('#modal').classList.contains('workout-finish-sheet'));
 // A repeat offline produces no records; completing it never depends on connectivity.
 await start();await context.setOffline(true);await complete();assert.equal(await sheet.locator('.workout-pr').count(),0);assert.match(await sheet.innerText(),/Saved offline/);assert.equal(await page.evaluate(()=>workoutOutbox().length),1);
 await page.mouse.click(5,20);await page.waitForFunction(()=>!document.querySelector('#modal').open);await context.setOffline(false);await page.evaluate(()=>flushOfflineWorkouts());await page.waitForFunction(()=>!offlineFlush&&!workoutOutbox().length);
 // Metric display, incomplete sets excluded, and structural template choice before saving.
 await page.evaluate(async()=>{await action('settings',{unit_system:'metric'});await refresh()});
 await start();await page.locator('[data-training=add-set]').first().click();await page.locator('[data-live-set="0"][data-key=weight]').fill('60');await complete(true);assert.equal(await sheet.locator('.workout-pr').count(),3);assert.match(await sheet.innerText(),/Weight PR.*60 kg/s);assert.equal(await sheet.locator('.workout-finish-totals dd').nth(1).innerText(),'3');
 await page.locator('[data-workout-finish=done]').click();await page.waitForFunction(()=>!offlineFlush);assert.equal(await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').sets.length),3);
 assert.deepEqual(errors,[]);console.log(engine.name()+' '+theme+': finish badges, repeat, offline sync, backdrop, metric, incomplete sets and template choice passed');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
