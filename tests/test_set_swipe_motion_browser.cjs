const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){const browser=await engine.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 await page.goto('http://127.0.0.1:18767/__test/start?order=1');await page.waitForSelector('#chat-message');await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('[data-routine-tile=push] .workout-template-main').click();await page.locator('#modal [data-training=start]').click();await page.waitForTimeout(300);
 const row=page.locator('#workout-sheet .swipe-row').nth(1),input=row.locator('[data-key=reps]'),surface=row.locator('.swipe-surface'),tray=row.locator('.swipe-trailing');await input.scrollIntoViewIfNeeded();const b=await input.boundingBox(),x=b.x+b.width/2,y=b.y+b.height/2;
 const offset=()=>surface.evaluate(e=>new DOMMatrixReadOnly(getComputedStyle(e).transform).m41);
 await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x-80,y,{steps:8});await page.waitForTimeout(20);const first=await offset();await page.mouse.move(x-150,y,{steps:8});await page.waitForTimeout(20);const further=await offset();
 assert.ok(first<-65&&first>-80);assert.ok(further<first-20,'continued dragging must not hit the old hard stop');assert.ok(further>-116,'overdrag is gently limited');
 await page.mouse.up();await page.waitForTimeout(280);assert.ok(Math.abs(await offset()+76)<1);assert.equal(await row.evaluate(e=>e.classList.contains('is-open')),true);
 await page.screenshot({path:'/tmp/set-swipe-smooth-'+engine.name()+'.png'});
 // While closing, the action stays visible behind the moving row, then becomes hidden.
 await page.evaluate(()=>revealSwipe(document.querySelectorAll('#workout-sheet .swipe-row')[1],false));
 assert.equal(await tray.evaluate(e=>getComputedStyle(e).visibility),'visible');assert.equal(await tray.evaluate(e=>e.inert),true);
 await page.waitForTimeout(60);const moving=await offset();assert.ok(moving<0&&moving>-76,'release interpolates instead of jumping');await page.waitForTimeout(260);assert.ok(Math.abs(await offset())<1);assert.equal(await tray.evaluate(e=>getComputedStyle(e).visibility),'hidden');
 // A short flick reveals the action; flicking right closes it without changing data.
 await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x-24,y,{steps:3});await page.mouse.up();await page.waitForTimeout(280);assert.equal(await row.evaluate(e=>e.classList.contains('is-open')),true);
 const opened=await input.boundingBox();await page.mouse.move(opened.x+10,opened.y+10);await page.mouse.down();await page.mouse.move(opened.x+36,opened.y+10,{steps:3});await page.mouse.up();await page.waitForTimeout(280);assert.equal(await row.evaluate(e=>e.classList.contains('is-open')),false);
 assert.equal(await page.evaluate(()=>liveWorkout().sets.length),6);assert.equal(await page.evaluate(()=>liveWorkout().sets.some(s=>s.completed)),false);console.log(engine.name()+': continuous drag, resisted overdrag, smooth settle/close and reversible flicks passed');
 }finally{await browser.close()}}})().catch(e=>{console.error(e);process.exit(1)});
