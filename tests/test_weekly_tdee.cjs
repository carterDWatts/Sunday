const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');const s=fs.readFileSync('web/app.js','utf8'),c=vm.createContext({});vm.runInContext(require('./app_functions.cjs')('shiftDay','foodNumber','dateTarget','targetsOn','nutritionDayClosed'),c);vm.runInContext(s.slice(s.indexOf('function weeklyCalorieDifference('),s.indexOf('function weeklyNutritionChart(')),c);
const base={today:'2026-11-17',settings:{tdee:2500,calorie_goal:2150},daily:[{day:'2026-11-14',calories:3000},{day:'2026-11-15',calories:2200},{day:'2026-11-16',calories:1935},{day:'2026-11-17',calories:null},{day:'2026-11-18',calories:2000}]};
let r=c.weeklyCalorieDifference(base,'2026-11-15','tdee');assert.equal(r.difference,-865);assert.equal(r.days,2);assert.equal(r.through,'2026-11-16');
base.daily[3].calories=0;r=c.weeklyCalorieDifference(base,'2026-11-15','tdee');assert.equal(r.difference,-865);assert.equal(r.days,2);
base.nutrition_targets={days:{'2026-11-17':{rolling_plan_id:'week'}},plans:[{id:'week',finished_date:'2026-11-17'}]};
r=c.weeklyCalorieDifference(base,'2026-11-15','tdee');assert.equal(r.difference,-3365);assert.equal(r.days,3);assert.equal(r.through,'2026-11-17');
assert.equal(c.weeklyCalorieDifference({...base,settings:{calorie_goal:2150}},'2026-11-15','tdee'),null);assert.equal(c.weeklyCalorieDifference(base,'2026-11-22','tdee'),null);
assert.equal(c.weeklyCalorieDifference(base,'2026-11-08','tdee').difference,500);
console.log('Weekly TDEE: Sunday boundaries, cumulative balance, true zero, missing/future days and missing TDEE passed');

base.daily[3].calories=null;
assert.equal(c.weeklyCalorieDifference(base,'2026-11-15','calorie_goal').difference,-165);
c.data=base;
let html=c.weeklyCalorieBlurb('2026-11-15');assert.ok(html.includes('−165 cal vs day targets'));assert.ok(html.includes('−865 cal vs current TDEE'));assert.ok(html.includes('2 logged days'));
c.data={...base,settings:{calorie_goal:2000}};html=c.weeklyCalorieBlurb('2026-11-15');assert.ok(html.includes('+135 cal vs day targets'));assert.ok(!html.includes('TDEE'));
c.data={...base,settings:{calorie_goal:2067.5}};assert.ok(c.weeklyCalorieBlurb('2026-11-15').includes('0 cal vs day targets'));
c.data={...base,settings:{calorie_goal:2067}};assert.ok(c.weeklyCalorieBlurb('2026-11-15').includes('0 cal vs day targets'));
c.data={...base,settings:{calorie_goal:NaN,tdee:2500}};assert.ok(!c.weeklyCalorieBlurb('2026-11-15').includes('vs target'));
assert.equal(c.weeklyCalorieBlurb('2026-11-22'),'');
console.log('Target comparison: shared logged days, both signs, five-calorie rounding, zero, missing target/TDEE passed');

const shared={dates:['2026-11-20','2026-11-21'],calories:900,label:'Drinks'};
const days={'2026-11-19':{calorie_goal:1850},...Object.fromEntries(shared.dates.map(date=>[date,{plan_id:'week',calorie_goal:null,food_budget_cal:1600,shared_allowance:shared}]))};
const budget={today:'2026-11-22',settings:{calorie_goal:2100,tdee:2400},nutrition_targets:{days},daily:[{day:'2026-11-19',calories:1800},{day:'2026-11-20',calories:1950},{day:'2026-11-21',calories:2150}]};
assert.equal(c.weeklyCalorieDifference(budget,'2026-11-15','calorie_goal').difference,-50);
assert.equal(c.weeklyCalorieDifference(budget,'2026-11-15','tdee').difference,-1300);
budget.daily.pop();
const partial=c.weeklyCalorieDifference(budget,'2026-11-15','calorie_goal');
assert.equal(partial.days,2);assert.equal(partial.difference,-150);

// Rollover changes when calories can be spent, not the total weekly budget.
const rollingWeek={today:'2026-12-06',settings:{calorie_goal:2100},nutrition_targets:{days:{
 '2026-12-02':{calorie_goal:1650,base_calorie_goal:1650},
 '2026-12-05':{calorie_goal:3600,base_calorie_goal:3450}
}},daily:[{day:'2026-12-02',calories:1500},{day:'2026-12-05',calories:3600}]};
assert.equal(c.weeklyCalorieDifference(rollingWeek,'2026-11-29','calorie_goal').difference,0);
