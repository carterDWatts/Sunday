const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const source=fs.readFileSync('web/app.js','utf8'),c=vm.createContext({shiftDay:(d,n)=>new Date(Date.parse(d)+n*86400000).toISOString().slice(0,10)});
for(const name of ['workoutEstimate','workoutExercises','workoutBest','strengthSeries','strengthPointText'])vm.runInContext(source.split('\n').find(l=>l.startsWith('function '+name+'(')),c);
const set=(weight=100,reps=6,extra={})=>({exercise:'Bench',weight,reps,weight_unit:'lb',...extra});
assert.equal(c.workoutEstimate(set()),120);assert.equal(c.workoutEstimate(set(100,1)),100);
assert.ok(Math.abs(c.workoutEstimate(set(100,6,{weight_unit:'kg'}))-264.5547)<.001);
for(const s of [set(null),set(0),set(100,20),set(100,6,{set_type:'warmup'}),set(100,6,{exercise:'Assisted pullup'}),set(100,6,{weight_unit:null})])assert.equal(c.workoutEstimate(s),null);
const w=(day,sets)=>({day,sets});const sourceData={today:'2026-11-16',workouts:[w('2026-11-01',[set(),set(90)]),w('2026-11-15',[set(110)]),w('2026-11-15',[set(120)]),w('2026-11-16',[set(0,12,{exercise:'Crunch'})])]};
const series=c.strengthSeries(sourceData);assert.equal(series.length,1);assert.equal(series[0].points.length,2);assert.equal(series[0].points[1].value,144);
assert.equal(c.strengthSeries({today:'2026-11-16',workouts:[w('2026-11-15',[set()])]}).length,1);
assert.equal(c.strengthSeries({today:'2027-11-16',workouts:sourceData.workouts}).length,0);
assert.equal(c.workoutBest([set(100,6,{set_type:'warmup'}),set(80,6)]).weight,80);
assert.equal(c.workoutBest([set(null,15),set(0,9),set(0,12)]).reps,12);
assert.equal(c.workoutBest([set(5,6),set(0,12)]).weight,5);
console.log('Strength estimates, exclusions, daily aggregation and automatic selection passed');

const all=c.strengthSeries({today:'2026-11-16',workouts:[w('2026-11-12',Array.from({length:9},(_,i)=>set(100,6,{exercise:'Exercise '+i})))]});assert.equal(all.length,9);assert.ok(all.every(g=>g.points.length===1));
console.log('All recent weighted exercises included, including first-session baselines');
c.E=String;c.num=String;c.metricUnits=()=>false;c.weightUnit=()=> 'lb';vm.runInContext(source.split('\n').find(l=>l.startsWith('function weightValue(')),c);vm.runInContext(source.split('\n').find(l=>l.startsWith('const weightText=')),c);vm.runInContext(source.split('\n').find(l=>l.startsWith('function strengthChart(')),c);const single=c.strengthChart(all[0]);assert.ok(single.includes('cx="142"'));assert.ok(single.includes('1 recorded day'));assert.ok(!single.includes('NaN'));assert.equal((single.match(/>Nov 12<\/text>/g)||[]).length,1);

assert.equal(series[0].points[1].source_set.weight,120);
assert.equal(series[0].points[1].source_set.reps,6);
const kg=c.strengthSeries({today:'2026-11-16',workouts:[{id:'kg-session',day:'2026-11-16',sets:[set(99,1,{set_type:'warmup'}),set(31.25,8,{weight_unit:'kg',set_number:2})]}]})[0].points[0];
assert.equal(kg.source_set.session_id,'kg-session');assert.equal(kg.source_set.set_number,2);assert.equal(kg.source_set.weight_unit,'kg');
assert.ok(c.strengthPointText(kg).includes(c.weightValue(31.25,'kg')+' lb × 8 reps · Set 2'));
c.metricUnits=()=>true;c.weightUnit=()=> 'kg';assert.ok(c.strengthPointText(kg).includes('31.25 kg × 8 reps · Set 2'));
const tie=c.strengthSeries({today:'2026-11-16',workouts:[{id:'first',day:'2026-11-16',sets:[set(120,1)]},{id:'second',day:'2026-11-16',sets:[set(100,6)]}]}).at(0).points[0];
assert.equal(tie.source_set.session_id,'first');assert.equal(tie.source_set.weight,120);
console.log('Best-set provenance, units, fractional weights and ties passed');
