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
   nativeState.daily=[
    {day:'2026-12-27',calories:2036},{day:'2026-12-28',calories:0},{day:'2026-12-29',weight_lb:152},
    {day:'2026-12-30',calories:1412},{day:'2027-01-01',calories:340}];
   const allowance={dates:['2027-01-01','2027-01-03'],label:'Weekend drinks',calories:900};
   nativeState.nutrition_targets={plans:[{id:'a',shared_allowance:allowance}],days:{
    '2026-12-27':{calorie_goal:1650,plan_id:'a'},
    '2026-12-29':{protein_goal_g:137,plan_id:'a'},
    '2027-01-01':{food_budget_cal:1675,calorie_goal:null,shared_allowance:allowance,plan_id:'a'},
    '2027-01-02':{food_budget_cal:1400,calorie_goal:1900,plan_id:'b'},
    '2027-01-03':{food_budget_cal:1750,calorie_goal:null,shared_allowance:allowance,plan_id:'a'}}};`});
  await page.route('https://sunday.test/**',async route=>{
   const name=new URL(route.request().url()).pathname.slice(1)||'index.html';
   const file=path.join('web',name);
   if(!fs.existsSync(file))return route.abort();
   await route.fulfill({path:file});
  });
  await page.goto('https://sunday.test/');
  await page.getByRole('button',{name:'Today',exact:true}).click();
  const calorieSection=page.locator('.day-stats').getByRole('button',{name:/Calories.*weekly targets/i});
  assert.equal(await page.locator('[data-action="target-plan"]:visible').count(),1);
  await calorieSection.click();
  const dialog=page.getByRole('dialog'), rows=dialog.locator('tbody tr');
  assert.equal(await rows.count(),7);
  const text=i=>rows.nth(i).innerText();
  const calories=i=>rows.nth(i).locator('td').first().innerText();
  assert.match(await text(0),/Sun 27/);
  assert.equal(await calories(0),'Logged 2,035');
  assert.equal(await calories(1),'Logged 0');
  assert.equal(await calories(2),'No log');
  assert.equal(await rows.nth(0).locator('.target-week-override').count(),0);
  assert.match(await text(2),/137 g/);
  assert.match(await text(3),/Today/);
  assert.match(await text(3),/2,200/);
  assert.match(await text(5),/2,125/);
  assert.doesNotMatch(await text(5),/2,200/);
  assert.match(await text(6),/1,900/);
  assert.doesNotMatch(await text(6),/1,400/);
  assert.doesNotMatch(await dialog.innerText(),/food|drink|shared|allowance/i);
  assert.equal(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth),true);
  const proposal=await page.evaluate(()=>targetPlanRows({
   days:[{date:'2027-01-01',food_budget_cal:1400},{date:'2027-01-03'}],
   shared_allowance:weeklyTargetFixture.nutrition_targets.plans[0].shared_allowance
  }));
  assert.match(proposal,/1,850 cal/);
  assert.match(proposal,/450 cal/);
  assert.doesNotMatch(proposal,/food|drink|allowance|shared|1,400/i);
  await page.evaluate(()=>{
   weeklyTargetFixture.nutrition_targets.days['2027-01-01']={base_calories:null,calorie_goal:null,shared_allowance:weeklyTargetFixture.nutrition_targets.plans[0].shared_allowance};
   adoptState(weeklyTargetFixture);
  });
  assert.match(await text(5),/450/);
  assert.doesNotMatch(await text(5),/1,675|2,200/);
  await page.evaluate(()=>{
   const plan={id:'rolling',revision:1,weekly_calories:14350,rolling:{week_start:'2026-12-27',daily_offset:-350,priority_date:'2027-01-02'}};
   weeklyTargetFixture.nutrition_targets.plans.push(plan);
   weeklyTargetFixture.nutrition_targets.days['2026-12-27']={rolling_plan_id:'rolling',calorie_goal:1650,carry_calories:200};
   weeklyTargetFixture.daily[0].calories=2061;
   weeklyTargetFixture.nutrition_targets.days['2026-12-30']={rolling_plan_id:'rolling',calorie_goal:1650};
   weeklyTargetFixture.nutrition_targets.days['2027-01-02']={rolling_plan_id:'rolling',calorie_goal:3450,carry_calories:150};
   adoptState(weeklyTargetFixture);
  });
  assert.equal(await calories(0),'Logged 2,060');
  assert.match(await calories(3),/1,650/);
  assert.match(await text(6),/3,450/);
  assert.match(await text(6),/\+150 rollover/);
  assert.match(await dialog.innerText(),/350 cal\/day below maintenance/);
  assert.match(await dialog.innerText(),/14,350 cal/);
  assert.equal(await dialog.getByRole('button',{name:'Finish calorie log'}).isVisible(),true);
  const preview=await page.evaluate(()=>targetPlanRows({rolling:weeklyTargetFixture.nutrition_targets.plans.at(-1).rolling,
   day_status:{date:'2026-12-30',finished:true}}));
  assert.match(preview,/Rollover to Sat/);
  assert.match(preview,/Finish calorie log/);
  await page.evaluate(()=>{
   weeklyTargetFixture.nutrition_targets.plans.at(-1).finished_date=weeklyTargetFixture.today;
   adoptState(weeklyTargetFixture);
  });
  assert.equal(await calories(3),'Logged 1,410');
  await page.evaluate(()=>{
   delete weeklyTargetFixture.nutrition_targets.plans.at(-1).finished_date;
   adoptState(weeklyTargetFixture);
  });
  assert.match(await calories(3),/1,650/);
  await dialog.getByRole('button',{name:'Next week'}).click();
  assert.match(await text(0),/Sun 3/);
  assert.match(await text(0),/2,200/);
  await dialog.getByRole('button',{name:'Next week'}).click();
  assert.equal(await dialog.locator('[data-target-legend]').isVisible(),false);
  await dialog.getByRole('button',{name:'Set dates in chat'}).click();
  const input=page.getByRole('textbox',{name:'Message Sunday'});
  assert.equal(await input.inputValue(),'');
  const context={kind:'nutrition_targets',week_start:'2027-01-10'};
  assert.deepEqual(await page.evaluate(()=>chatDraftContext),context);
  await page.evaluate(()=>{
   chatState.enabled=true;render();
   const original=window.fetch;
   window.fetch=async(url,options)=>{
    if(String(url).endsWith('/api/chat/send')){
     window.sentChat=JSON.parse(options.body);
     return new Response(JSON.stringify({id:sentChat.request_id,accepted:true,status:'queued'}));
    }
    return original(url,options);
   };
  });
  await input.fill('Make Saturday 2,000.');
  await page.getByRole('button',{name:'Send message'}).click();
  await page.waitForFunction(()=>window.sentChat);
  assert.equal(await page.evaluate(()=>sentChat.message),'Make Saturday 2,000.');
  assert.deepEqual(await page.evaluate(()=>sentChat.chat_context),context);
  assert.equal(await page.locator('.chat-user .chat-text').last().innerText(),'Make Saturday 2,000.');
  assert.equal(await page.evaluate(()=>chatDraftContext),null);
  // Older offline snapshots contain only the usual targets.
  await page.evaluate(()=>{delete weeklyTargetFixture.nutrition_targets;weeklyTargetFixture.settings.protein_goal_g=null;adoptState(weeklyTargetFixture,true);navigate('more')});
  await page.getByText('Daily targets',{exact:true}).click();
  await page.getByRole('button',{name:'Weekly targets'}).click();
  assert.equal(await calories(0),'Logged 2,060');
  assert.match(await text(0),/—/);
  await dialog.getByRole('button',{name:'Previous week'}).click();
  assert.match(await text(0),/Sun 20/);
  assert.equal(await calories(0),'No log');
  await page.evaluate(()=>{weeklyTargetFixture.settings.protein_goal_g=150;adoptState(weeklyTargetFixture)});
  assert.match(await text(0),/150 g/);
  assert.match(await text(0),/Sun 20/);
  await page.evaluate(()=>adoptState({...weeklyTargetFixture,account:{id:'second-account'}}));
  assert.equal(await dialog.isVisible(),false);
  console.log('Weekly targets: baseline day entry, partial overrides, unified calories, dated limits across weeks and years, chat date scope and offline Account access passed.');
 } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1});
