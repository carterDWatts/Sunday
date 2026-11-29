const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');const s=fs.readFileSync('web/app.js','utf8'),c=vm.createContext({});for(const name of ['shiftDay','foodNumber','weeklyCalorieDifference','weeklyCalorieBlurb'])vm.runInContext(s.split('\n').find(l=>l.startsWith('function '+name+'(')),c);
const base={today:'2026-11-17',settings:{tdee:2500,calorie_goal:2150},daily:[{day:'2026-11-14',calories:3000},{day:'2026-11-15',calories:2200},{day:'2026-11-16',calories:1935},{day:'2026-11-17',calories:null},{day:'2026-11-18',calories:2000}]};
let r=c.weeklyCalorieDifference(base,'2026-11-15','tdee');assert.equal(r.difference,-865);assert.equal(r.days,2);assert.equal(r.includesToday,false);
base.daily[3].calories=0;r=c.weeklyCalorieDifference(base,'2026-11-15','tdee');assert.equal(r.difference,-3365);assert.equal(r.days,3);assert.equal(r.includesToday,true);
assert.equal(c.weeklyCalorieDifference({...base,settings:{calorie_goal:2150}},'2026-11-15','tdee'),null);assert.equal(c.weeklyCalorieDifference(base,'2026-11-22','tdee'),null);
assert.equal(c.weeklyCalorieDifference(base,'2026-11-08','tdee').difference,500);
console.log('Weekly TDEE: Sunday boundaries, cumulative balance, true zero, missing/future days and missing TDEE passed');

base.daily[3].calories=null;
assert.equal(c.weeklyCalorieDifference(base,'2026-11-15','calorie_goal').difference,-165);
c.data=base;
let html=c.weeklyCalorieBlurb('2026-11-15');assert.ok(html.includes('−165 cal vs target'));assert.ok(html.includes('−865 cal vs current TDEE'));assert.ok(html.includes('2 logged days'));
c.data={...base,settings:{calorie_goal:2000}};html=c.weeklyCalorieBlurb('2026-11-15');assert.ok(html.includes('+135 cal vs target'));assert.ok(!html.includes('TDEE'));
c.data={...base,settings:{calorie_goal:2067.5}};assert.ok(c.weeklyCalorieBlurb('2026-11-15').includes('0 cal vs target'));
c.data={...base,settings:{calorie_goal:2067}};assert.ok(c.weeklyCalorieBlurb('2026-11-15').includes('0 cal vs target'));
c.data={...base,settings:{calorie_goal:NaN,tdee:2500}};assert.ok(!c.weeklyCalorieBlurb('2026-11-15').includes('vs target'));
assert.equal(c.weeklyCalorieBlurb('2026-11-22'),'');
console.log('Target comparison: shared logged days, both signs, five-calorie rounding, zero, missing target/TDEE passed');
