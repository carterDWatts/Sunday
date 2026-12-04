const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();
 try{for(const theme of ['sunday','evil-winter']){
  const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:18767/__test/start?theme=${theme}`);
  await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
  await page.evaluate(()=>{
   data.today='2026-11-19';data.settings.calorie_goal=2000;data.settings.tdee=2350;
   data.daily=[1745,1935,1970,1970,1990].map((calories,i)=>({day:shiftDay('2026-11-15',i),calories,protein_g:150}));
   data.workouts=[];statsTab='nutrition';navigate('stats');
  });
  const summary=page.locator('.weekly-tdee');
  assert.ok((await summary.innerText()).includes('−380 cal vs day targets'));
  assert.ok((await summary.innerText()).includes('−1,780 cal vs current TDEE'));
  assert.ok((await summary.innerText()).includes('4 logged days through Wed'));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.screenshot({path:`/tmp/sunday-calorie-balance-${engine.name()}-${theme}.png`,fullPage:true});
  await page.evaluate(()=>{data.settings.calorie_goal=1800;render()});
  assert.ok((await page.locator('.weekly-tdee').innerText()).includes('+420 cal vs day targets'));
  const bars=()=>page.locator('.weekly-chart rect').evaluateAll(rows=>rows.map(el=>[el.getAttribute('y'),el.getAttribute('height')]));
  const before=await bars();
  await page.evaluate(()=>{
   data.nutrition_targets={days:{'2026-11-21':{calorie_goal:4055,protein_goal_g:500},'2026-11-20':{calorie_goal:1650}}};
   render();
  });
  assert.deepEqual(await bars(),before);
  const calories=page.locator('.trend-card').first(),protein=page.locator('.trend-card').nth(1);
  const target=card=>card.locator('.weekly-guide-legend .weekly-guide-target');
  const targetY=card=>card.locator('line.weekly-guide-target').getAttribute('y1');
  assert.equal(await target(calories).innerText(),'Usual target 1,800 cal');
  const beforeY=await targetY(calories);
  assert.doesNotMatch(await calories.innerText(),/4,055/);
  await page.evaluate(()=>{
   data.settings.protein_goal_g=125;
   for(let i=0;i<7;i++)data.nutrition_targets.days[shiftDay('2026-11-15',i)]={calorie_goal:6000,protein_goal_g:500};
   render();
  });
  assert.deepEqual(await bars(),before);
  assert.equal(await targetY(calories),beforeY);
  assert.equal(await target(protein).innerText(),'Usual target 125 g');
  const legend=await calories.locator('.weekly-guide-legend').boundingBox(),plot=await calories.locator('svg').boundingBox();
  assert.ok(legend.y+legend.height<=plot.y+1,'labels sit outside the plot');
  await page.evaluate(()=>{
   data.today='2026-11-20';
   data.daily.push({day:'2026-11-20',calories:480,protein_g:48});
   data.nutrition_targets.days[data.today]={calorie_goal:1650,rolling_plan_id:'budget'};
   data.nutrition_targets.plans=[{id:'budget'}];render();
  });
  const avg=calories.locator('.weekly-guide-legend .weekly-guide-average');
  assert.equal(await avg.innerText(),'Avg 1,920 cal');
  assert.equal(await calories.locator('.weekly-partial title').textContent(),'2026-11-20 so far: 480 cal');
  assert.match(await summary.innerText(),/5 logged days through Thu/);
  await page.evaluate(()=>{data.nutrition_targets.plans[0].finished_date=data.today;render()});
  assert.equal(await avg.innerText(),'Avg 1,680 cal');
  assert.equal(await calories.locator('.weekly-partial').count(),0);
  assert.match(await summary.innerText(),/6 logged days through Fri/);
  await page.evaluate(()=>{delete data.nutrition_targets.plans[0].finished_date;render()});
  assert.equal(await avg.innerText(),'Avg 1,920 cal');
  await page.evaluate(()=>{delete data.settings.calorie_goal;render()});
  assert.equal(await target(calories).count(),0);
  assert.deepEqual(errors,[]);await page.close();
 }}finally{await browser.close()}
 console.log(engine.name()+': target and TDEE totals, goal changes, mobile layout, both themes passed');
}})().catch(e=>{console.error(e);process.exit(1)});
