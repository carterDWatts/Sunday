const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>window.setInterval=()=>0);
 await page.goto('http://127.0.0.1:18765');await page.waitForSelector('#chat-message');
 await page.evaluate(()=>{
  window.resetMeal=({blank=false}={})=>{
   data.today='2026-11-18';data.settings.tdee=2200;
   data.daily=blank?[]:[{day:'2026-11-17',calories:2000,protein_g:120},{day:data.today,calories:400,protein_g:20,sleep_hours:8,weight_lb:152}];
   data.recipes=[{recipe_id:'1',name:'Original bowl',calories:900,protein:70,yield:1,ingredients:[],instructions:'Cook.'}];
   data.plans=[{week:'2026-11-15',meals:[{date:data.today,slot:'dinner',recipe_id:'1',servings:1.5,status:'planned',recipe_override:{...data.recipes[0],name:'Small bowl',calories:500,protein:40}}]}];
   data.inventory=[];window.before=structuredClone(data);window.calls=[];
   window.action=(name,args)=>{calls.push({name,args});return new Promise((resolve,reject)=>{window.saveOK=resolve;window.saveFail=reject})};
   window.refresh=async()=>{throw Error('Refresh unavailable')};view='today';busy=false;render();
  };
  window.beginSwipe=eaten=>{const row=document.querySelector('.today-meals .swipe-row');revealSwipe(row,true,eaten?1:-1);row.querySelector(`[data-action=planned-${eaten?'eat':'remove'}]`).click()};
  window.mealSnapshot=()=>({day:data.daily.find(d=>d.day===data.today),points:JSON.parse(document.querySelector('.interactive-progress')?.dataset.points||'[]'),bars:[...document.querySelectorAll('.stat-projection-bar')].map(e=>e.getAttribute('aria-label')),balance:weeklyTdeeDifference(data,'2026-11-16'),projection:todayProjection(data,data.daily.find(d=>d.day===data.today)||{}),status:data.plans[0].meals[0].status});
  resetMeal();
 });
 // Delayed save: source data, visible graph points and progress bars change in the click itself.
 const snap=await page.evaluate(()=>{beginSwipe(true);return mealSnapshot()});
 assert.equal(snap.day.calories,1150);assert.equal(snap.day.protein_g,80);assert.equal(snap.day.sleep_hours,8);assert.equal(snap.day.weight_lb,152);
 assert.equal(snap.points.at(-1).calories,1150);assert.equal(snap.points.at(-1).protein,80);assert.match(snap.bars[0],/1,150/);assert.match(snap.bars[1],/80/);
 assert.equal(snap.balance.difference,-1250);assert.equal(snap.projection,null);assert.equal(snap.status,'cooked');
 assert.equal(await page.evaluate(()=>calls[0].args.expected_plan.status),'planned');
 // Another tap while the same row is still present cannot submit twice.
 await page.evaluate(()=>document.querySelector('[data-action=planned-eat]')?.click());assert.equal(await page.evaluate(()=>calls.length),1);
 await page.waitForSelector('.today-meals',{state:'detached'});assert.equal(await page.evaluate(()=>busy),true);
 // Server acknowledgement wins; failed follow-up refresh must not undo a confirmed save.
 await page.evaluate(()=>saveOK({event_id:calls[0].args.event_id,daily_totals:{calories:1250,protein_g:85}}));await page.waitForFunction(()=>!busy);
 assert.equal(await page.evaluate(()=>mealSnapshot().points.at(-1).calories),1250);
 assert.equal(await page.evaluate(()=>mealSnapshot().points.at(-1).protein),85);
 // Rejected save restores the complete original day and plan.
 await page.evaluate(()=>{resetMeal();beginSwipe(true)});await page.waitForSelector('.today-meals',{state:'detached'});
 await page.evaluate(()=>saveFail(Error('Could not save')));await page.waitForFunction(()=>!busy);
 assert.deepEqual(await page.evaluate(()=>data.daily),await page.evaluate(()=>before.daily));assert.deepEqual(await page.evaluate(()=>data.plans),await page.evaluate(()=>before.plans));
 assert.equal(await page.locator('.today-meals .swipe-row').count(),1);assert.equal(await page.evaluate(()=>mealSnapshot().points.at(-1).calories),400);
 // A first meal creates graph points immediately, including protein.
 const first=await page.evaluate(()=>{resetMeal({blank:true});beginSwipe(true);return mealSnapshot()});assert.equal(first.points.length,1);assert.equal(first.points[0].calories,750);assert.equal(first.points[0].protein,60);
 await page.evaluate(()=>saveFail(Error('Could not save')));await page.waitForFunction(()=>!busy);assert.equal(await page.locator('.interactive-progress').count(),0);
 // Removing a planned meal affects the forecast only, and rollback restores the forecast.
 const removed=await page.evaluate(()=>{resetMeal();beginSwipe(false);return mealSnapshot()});assert.equal(removed.day.calories,400);assert.equal(removed.projection,null);assert.equal(removed.status,'skipped');
 await page.evaluate(()=>saveFail(Error('Could not save')));await page.waitForFunction(()=>!busy);
 assert.equal(await page.evaluate(()=>mealSnapshot().projection.calories),1150);assert.equal(await page.evaluate(()=>mealSnapshot().projection.protein_g),80);
 await page.evaluate(()=>{beginSwipe(false);const plan=structuredClone(before.plans[0]);plan.meals[0].status='skipped';saveOK(plan)});await page.waitForFunction(()=>!busy);
 assert.equal(await page.evaluate(()=>mealSnapshot().day.calories),400);assert.equal(await page.locator('.today-meals').count(),0);
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': instant graph/bar totals, variation portions, weekly balance, duplicate prevention, acknowledgement and rollback passed');
}})().catch(e=>{console.error(e);process.exit(1)});
