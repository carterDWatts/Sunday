const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {webkit} = require('playwright');

(async () => {
 const browser = await webkit.launch();
 try {
  const page = await browser.newPage({viewport:{width:320,height:568},isMobile:true,hasTouch:true,serviceWorkers:'block'});
  const fixture=fs.readFileSync('tests/fixtures/native_workout.js','utf8');
  await page.addInitScript({content:fixture+`
   window.weeklyTargetFixture=nativeState;
   nativeState.today='2026-12-30';
   const allowance={dates:['2027-01-01','2027-01-03'],label:'Weekend drinks',calories:900};
   nativeState.nutrition_targets={plans:[{id:'a',shared_allowance:allowance}],days:{
    '2026-12-29':{protein_goal_g:137,plan_id:'a'},
    '2027-01-01':{food_budget_cal:1675,calorie_goal:null,shared_allowance:allowance,plan_id:'a'},
    '2027-01-02':{food_budget_cal:1400,calorie_goal:1900,plan_id:'b'},
    '2027-01-03':{food_budget_cal:1750,calorie_goal:null,shared_allowance:allowance,plan_id:'a'}}};`});
  await page.route('http://sunday.test/**',async route=>{
   const name=new URL(route.request().url()).pathname.slice(1)||'index.html';
   const file=path.join('web',name);
   if(!fs.existsSync(file))return route.abort();
   await route.fulfill({path:file});
  });
  await page.goto('http://sunday.test/');
  await page.getByRole('button',{name:'Today',exact:true}).click();
  await page.getByRole('button',{name:/Weekly targets/}).click();
  const dialog=page.getByRole('dialog'), rows=dialog.locator('tbody tr');
  assert.equal(await rows.count(),7);
  const text=i=>rows.nth(i).innerText();
  assert.match(await text(0),/Sun 27/);
  assert.match(await text(2),/137 g/);
  assert.match(await text(3),/Today/);
  assert.match(await text(3),/2,200/);
  assert.match(await text(5),/1,675 food only/);
  assert.doesNotMatch(await text(5),/2,200/);
  assert.match(await text(6),/1,900/);
  assert.match(await text(6),/1,400 food/);
  assert.equal(await dialog.locator('.target-week-pool').count(),1);
  assert.match(await dialog.locator('.target-week-pool').innerText(),/Fri, Jan 1, Sun, Jan 3/);
  assert.equal(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth),true);
  await dialog.getByRole('button',{name:'Next week'}).click();
  assert.match(await text(0),/Sun 3/);
  assert.match(await text(0),/1,750 food only/);
  await dialog.getByRole('button',{name:'Next week'}).click();
  assert.equal(await dialog.locator('.target-week-pool').count(),0);
  assert.equal(await dialog.locator('[data-target-legend]').isVisible(),false);
  await dialog.getByRole('button',{name:'Set dates in chat'}).click();
  assert.match(await page.locator('#chat-message').inputValue(),/Jan 10.*16, 2027/);
  // Older offline snapshots contain only the usual targets.
  await page.evaluate(()=>{delete weeklyTargetFixture.nutrition_targets;weeklyTargetFixture.settings.protein_goal_g=null;adoptState(weeklyTargetFixture,true);navigate('more')});
  await page.getByText('Daily targets',{exact:true}).click();
  await page.getByRole('button',{name:'Weekly targets'}).click();
  assert.match(await text(0),/2,200/);
  assert.match(await text(0),/—/);
  await dialog.getByRole('button',{name:'Previous week'}).click();
  assert.match(await text(0),/Sun 20/);
  await page.evaluate(()=>{weeklyTargetFixture.settings.protein_goal_g=150;adoptState(weeklyTargetFixture)});
  assert.match(await text(0),/150 g/);
  assert.match(await text(0),/Sun 20/);
  await page.evaluate(()=>adoptState({...weeklyTargetFixture,account:{id:'second-account'}}));
  assert.equal(await dialog.isVisible(),false);
  console.log('Weekly targets: baseline day entry, partial overrides, food budgets, shared dates across weeks/years, chat date scope and offline Account access passed.');
 } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1});
