const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');

async function backdrop(page,id){
 const box=await page.locator(id).boundingBox(),size=page.viewportSize();
 if(box.y>2)return {x:Math.min(size.width-2,Math.max(2,box.x+8)),y:Math.max(1,box.y-24)};
 if(box.x>2)return {x:Math.max(1,box.x-24),y:Math.max(2,box.y+8)};
 if(box.y+box.height<size.height-2)return {x:8,y:Math.min(size.height-1,box.y+box.height+24)};
 throw Error('No exposed backdrop for '+id);
}
async function checkPopup(page,id){
 await page.waitForSelector(id+'[open]');await page.waitForTimeout(250);
 const box=await page.locator(id).boundingBox();
 await page.mouse.click(box.x+4,box.y+4);
 assert.equal(await page.locator(id).evaluate(d=>d.open),true,'Inside padding stays open');
 const point=await backdrop(page,id);
 await page.touchscreen.tap(point.x,point.y);
 await page.waitForFunction(id=>!document.querySelector(id).open,id);
}
(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  for(const theme of ['sunday','evil-winter']){
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:18767/__test/start?timed=1&theme='+theme);
   await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
   await page.evaluate(()=>navigate('today'));
   await page.locator('.meal-title-button').tap();
   const mealDialog=page.locator('#modal');
   assert.ok((await mealDialog.boundingBox()).height<400,'Recipe summary opens as a compact overlay');
   const disclosures=mealDialog.locator('.recipe-details details');assert.equal(await disclosures.count(),2);
   assert.equal(await disclosures.locator('p:visible,ul:visible').count(),0,'Instructions and ingredients start collapsed');
   await disclosures.nth(0).locator('summary').click();assert.ok(await disclosures.nth(0).locator('li').count()>0);
   assert.equal(await disclosures.nth(0).locator('ul').isVisible(),true);
   await disclosures.nth(1).locator('summary').click();assert.ok((await disclosures.nth(1).locator('p').innerText()).length>20);
   assert.equal(await mealDialog.evaluate(d=>d.open),true,'Expanding details does not dismiss the overlay');
   await checkPopup(page,'#modal');
   await page.locator('.today-workout-entry[data-program]').tap();await checkPopup(page,'#modal');
   await page.evaluate(()=>modal('Calendar',workoutCalendarView()));await checkPopup(page,'#modal');
   await page.evaluate(()=>programList());await checkPopup(page,'#program-sheet');
   await page.locator('.today-workout .program-more').tap();await checkPopup(page,'#action-sheet');
   // A gesture starting inside, or a drag on the backdrop, is not a dismissal.
   await page.evaluate(()=>modal('Calendar',workoutCalendarView()));
   const box=await page.locator('#modal').boundingBox(),out=await backdrop(page,'#modal');
   await page.mouse.move(box.x+4,box.y+4);await page.mouse.down();await page.mouse.move(out.x,out.y);await page.mouse.up();
   assert.equal(await page.locator('#modal').evaluate(d=>d.open),true);
   await page.mouse.move(out.x,out.y);await page.mouse.down();await page.mouse.move(out.x+25,out.y);await page.mouse.up();
   assert.equal(await page.locator('#modal').evaluate(d=>d.open),true);
   await page.touchscreen.tap(out.x,out.y);await page.waitForFunction(()=>!document.querySelector('#modal').open);
   // Stacked exercise/range popups close only the top surface; drafts survive.
   await page.evaluate(()=>{routineDraft={...structuredClone(data.training.routines[0]),name:'Unsaved popup test'};openTemplateEditor()});
   await page.locator('[data-template=picker]').tap();await checkPopup(page,'#movement-picker');
   assert.equal(await page.locator('#modal').evaluate(d=>d.open),true);
   await page.evaluate(()=>openRepRange('template',templateGroups()[0].id));await checkPopup(page,'#rep-range-sheet');
   assert.equal(await page.locator('#modal').evaluate(d=>d.open),true);
   await page.setViewportSize({width:1100,height:852});await checkPopup(page,'#modal');
   assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem(templateDraftKey())).name),'Unsaved popup test');
   // Future native dialogs automatically inherit the same behavior.
   await page.evaluate(()=>{const d=document.createElement('dialog');d.id='new-popup';d.textContent='New popup';document.body.append(d);d.showModal()});await checkPopup(page,'#new-popup');
   await page.setViewportSize({width:393,height:852});await page.evaluate(()=>navigate('today'));
   // Dismissing a running workout minimizes it; never finishes or discards it.
   const historyCount=await page.evaluate(()=>data.workouts.length);
   await page.locator('.today-workout-entry[data-program]').tap();await page.locator('.preview-start').tap();
   await page.waitForSelector('#workout-sheet[open]');await page.waitForTimeout(250);
   const workoutId=await page.evaluate(()=>liveWorkout().id);
   await checkPopup(page,'#workout-sheet');
   assert.equal(await page.evaluate(()=>liveWorkout().id),workoutId);
   assert.equal(await page.evaluate(()=>workoutSheetExpanded),false);
   assert.equal(await page.evaluate(()=>data.workouts.length),historyCount);
   await page.locator('[aria-label="Resume workout"]').tap();await page.waitForSelector('#workout-sheet[open]');
   await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.querySelector('#workout-sheet').open);
   assert.equal(await page.evaluate(()=>liveWorkout().id),workoutId);
   assert.deepEqual(errors,[]);
   console.log(engine.name(),theme+': food, calendar, preview, programs, menus, nested picker/range, editor draft, future dialogs, gesture guards, and workout minimize passed');
   await page.close();
  }
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exit(1)});
