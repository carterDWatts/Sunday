const {chromium,webkit}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript({path:'tests/fixtures/native_workout.js'});
 await page.route('https://sunday.test/**',route=>{const name=new URL(route.request().url()).pathname.slice(1)||'index.html',file=path.join('web',name);if(name.includes('..')||!fs.existsSync(file))return route.abort();return route.fulfill({body:fs.readFileSync(file),contentType:name.endsWith('.js')?'application/javascript':name.endsWith('.css')?'text/css':name.endsWith('.html')?'text/html':'image/svg+xml'})});
 await page.goto('https://sunday.test/');await page.waitForSelector('#chat-message');
 await page.evaluate(()=>{
  data.recipes=[{recipe_id:'9',name:'Chicken Parmesan sub',calories:746.67,protein:56.67,yield:1,ingredients:[{name:'Mozzarella',quantity:.25,unit:'cup'},{name:'Marinara',quantity:.25,unit:'cup'},{name:'Seasoning',quantity:.5,unit:'tsp'}],instructions:'Use 1/4 cup mozzarella and 1/4 cup marinara.'}];
  chatState.turns=[{id:'food-format',seq:1,status:'complete',user:'Save my sub',assistant:'Saved [Chicken Parmesan sub](recipe:9).'}];view='chat';render();
 });
 assert.match(await page.locator('.meal-mention').innerText(),/745 cal · 57g protein/);
 await page.locator('.meal-mention').click();await page.locator('#modal .recipe-details summary').filter({hasText:'Ingredients'}).click();const content=await page.locator('#modal').innerText();assert.match(content,/1\/4 cup Mozzarella/);assert.match(content,/1\/4 cup Marinara/);assert.match(content,/1\/2 tsp/);assert.doesNotMatch(content,/0\.3 cup|746\.7|56\.7/);
 await page.screenshot({path:`/tmp/sunday-food-measures-${engine.name()}.png`});await page.locator('#modal [data-action=close]').click();
 await page.evaluate(()=>{data.settings.calorie_goal=2000;data.settings.protein_goal_g=120;data.daily=[{day:data.today,calories:100.1,protein_g:1.1}];data.plans=[{meals:[{date:data.today,slot:'dinner',status:'planned',recipe_id:'9',servings:2}]}];view='today';render()});
 const totals=await page.locator('.day-stats').innerText();assert.match(totals,/1,595 projected/);assert.match(totals,/114 g projected/);assert.match(totals,/405 cal left/);assert.match(totals,/6 g short/);
 assert.doesNotMatch(await page.locator('.progress-readout').innerText(),/100\.1|1\.1/);assert.equal(await page.evaluate(()=>data.recipes[0].calories),746.67);assert.equal(await page.evaluate(()=>data.recipes[0].ingredients[0].quantity),.25);
 await page.locator('[data-action=planned-detail]').first().click();assert.match(await page.locator('#modal').innerText(),/1,495 cal · 113 g protein/);await page.locator('#modal [data-action=close]').click();
 await page.evaluate(()=>{data.nutrition=[{day:data.today,description:'Meal one',calories:746.67,protein_g:56.67},{day:data.today,description:'Meal two',calories:746.67,protein_g:56.67}];view='food';render()});
 assert.match(await page.locator('.food-history-day header').innerText(),/1,495 cal · 113 g protein/);assert.match(await page.locator('.food-history-entry').first().innerText(),/745 cal · 57 g protein/);
 const weekly=await page.evaluate(()=>{data.daily[0].day=shiftDay(data.today,-1);return weeklyTrend(data.daily[0].day)});assert.doesNotMatch(weekly,/>100\.1|>1\.1/);assert.match(weekly,/Avg 100/);assert.match(weekly,/Avg 1 /);
 await page.screenshot({path:`/tmp/sunday-food-projection-${engine.name()}.png`});assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': chat chip, kitchen measures in recipe popup, rounded Today projection and unchanged stored values passed');
}})().catch(e=>{console.error(e);process.exit(1)});
