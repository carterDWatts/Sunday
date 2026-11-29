const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('web/app.js','utf8');
const context=vm.createContext({});
for(const name of ['shiftDay','weekStart','progressWeeks']){const start=source.indexOf('function '+name+'('),end=source.indexOf('\nfunction ',start+1);vm.runInContext(source.slice(start,end),context)}
const weeks=context.progressWeeks({today:'2026-11-15',daily:[{day:'2026-11-01',weight_lb:180,calories:2000,workout_code:'A'},{day:'2026-11-02',weight_lb:182,calories:0},{day:'2026-11-03',calories:null},{day:'2026-11-15',weight_lb:179}],workouts:[{day:'2026-11-01',id:'one'},{day:'2026-11-01',id:'two'}]});
assert.equal(weeks.length,3);assert.equal(weeks[0].start,'2026-11-01');assert.equal(weeks[0].weight,181);assert.equal(weeks[0].calories,1000);assert.equal(weeks[0].workouts,2);assert.equal(weeks[1].logged,false);assert.equal(weeks[1].weight,null);assert.equal(weeks[2].calories,null);
assert.equal(context.progressWeeks({today:'2026-11-15',daily:[],workouts:[]}).length,0);
assert.equal(context.weekStart('2027-01-01'),'2026-12-27');
console.log('Progress aggregation: passed');

{const start=source.indexOf('function progressDays('),end=source.indexOf('\nfunction ',start+1);vm.runInContext(source.slice(start,end),context)}
const days=context.progressDays({today:'2026-11-15',daily:[{day:'2026-11-03',weight_lb:153,calories:2200,workout_code:'A'},{day:'2026-11-05',weight_lb:152,calories:0},{day:'2027-01-31',weight_lb:null,calories:null}],workouts:[{day:'2026-11-03'}]});
assert.equal(days.length,3);assert.equal(days[0].start,'2026-11-03');assert.equal(days[2].start,'2026-11-05');assert.equal(days[0].calories,2200);assert.equal(days[1].logged,false);assert.equal(days[1].calories,null);assert.equal(days[2].calories,0);
assert.equal(context.progressDays({today:'2026-11-15',daily:[],workouts:[]}).length,0);
console.log('Daily progress range and missing values: passed');

context.num=String;context.weightUnit=()=> 'lb';vm.runInContext(source.split('\n').find(l=>l.startsWith('function progressPointText(')),context);
assert.ok(context.progressPointText({start:'2026-11-16',weight:151.1,calories:1935}).includes('151.1 lb · 1935 cal'));
assert.ok(context.progressPointText({start:'2026-11-16',weight:null,calories:0}).endsWith(' · 0 cal'));
assert.ok(!context.progressPointText({start:'2026-11-16',weight:151.1,calories:null}).includes('cal'));
console.log('Progress readout preserves zero and omits missing values');

const proteinDays=context.progressDays({today:'2026-11-18',daily:[{day:'2026-11-16',protein_g:120},{day:'2026-11-18',protein_g:0}]});
assert.equal(proteinDays.length,3);assert.equal(proteinDays[0].protein,120);assert.equal(proteinDays[1].protein,null);assert.equal(proteinDays[2].protein,0);
assert.ok(context.progressPointText({start:'2026-11-18',protein:0}).endsWith('0 g protein'));
assert.ok(context.progressPointText({start:'2026-11-18',weight:151,calories:2000,protein:125}).endsWith('151 lb · 2000 cal · 125 g protein'));
