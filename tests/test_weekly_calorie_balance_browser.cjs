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
  assert.ok((await summary.innerText()).includes('−390 cal vs target'));
  assert.ok((await summary.innerText()).includes('−2,140 cal vs current TDEE'));
  assert.ok((await summary.innerText()).includes('5 logged days · so far'));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.screenshot({path:`/tmp/sunday-calorie-balance-${engine.name()}-${theme}.png`,fullPage:true});
  await page.evaluate(()=>{data.settings.calorie_goal=1800;render()});
  assert.ok((await page.locator('.weekly-tdee').innerText()).includes('+610 cal vs target'));
  const bars=()=>page.locator('.weekly-chart rect').evaluateAll(rows=>rows.map(el=>[el.getAttribute('y'),el.getAttribute('height')]));
  const before=await bars();
  await page.evaluate(()=>{
   data.nutrition_targets={days:{'2026-11-21':{calorie_goal:4055,protein_goal_g:500},'2026-11-20':{calorie_goal:1650}}};
   render();
  });
  assert.deepEqual(await bars(),before);
  const chart=page.locator('.weekly-chart').first();
  assert.match(await chart.textContent(),/↑ 4,055/);
  assert.ok((await chart.locator('line title').allTextContents()).includes('2026-11-20 target: 1,650 cal'));
  await page.evaluate(()=>{
   for(let i=0;i<7;i++)data.nutrition_targets.days[shiftDay('2026-11-15',i)]={calorie_goal:6000};
   render();
  });
  assert.deepEqual(await bars(),before);
  assert.match(await chart.textContent(),/↑ Target 6,000 cal/);
  assert.deepEqual(errors,[]);await page.close();
 }}finally{await browser.close()}
 console.log(engine.name()+': target and TDEE totals, goal changes, mobile layout, both themes passed');
}})().catch(e=>{console.error(e);process.exit(1)});
