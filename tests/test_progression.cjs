const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const ctx=vm.createContext({document:{addEventListener(){}},structuredClone});vm.runInContext(fs.readFileSync('web/progression.js','utf8'),ctx);
const config={min:8,max:12,increment:5,unit:'lb'},row=()=>({exercise:'Bench',exercise_group:'bench',tracking_type:'weight_reps',weight:100,weight_unit:'lb',reps:12,completed:false,rep_range:structuredClone(config)});
const workout=()=>({sets:Array.from({length:3},row),progression_previous:Array.from({length:3},()=>({...row(),exercise_key:'bench',completed:true})),progression_decisions:{}});
const group=w=>({id:'bench',sets:w.sets.map((row,index)=>({row,index}))}),suggest=w=>ctx.progressionSuggestion(w,group(w));
let cases=0;function check(name,fn){fn();cases++;console.log(name)}
check('all 12: offer 105 × 8 without mutating defaults',()=>{const w=workout(),before=JSON.stringify(w),s=suggest(w);assert.equal(s.weight,105);assert.equal(s.reps,8);assert.equal(JSON.stringify(w),before)});
check('zero added weight can progress to the first increment',()=>{
 const w=workout();
 for(const s of [...w.sets,...w.progression_previous])s.weight=0;
 assert.equal(suggest(w).weight,5);
 w.progression_previous[1].weight=null;
 assert.equal(suggest(w),null);
});
check('Apply explicit, no completion, no reoffer',()=>{const w=workout();ctx.applyProgression(w,group(w),true);assert.deepEqual(w.sets.map(s=>s.weight),[105,105,105]);assert.deepEqual(w.sets.map(s=>s.reps),[8,8,8]);assert.ok(w.sets.every(s=>!s.completed));assert.equal(suggest(w),null)});
check('Dismiss survives serialization with unchanged loads',()=>{let w=workout();ctx.applyProgression(w,group(w),false);w=JSON.parse(JSON.stringify(w));assert.equal(suggest(w),null);assert.equal(w.sets[0].weight,100)});
for(const reps of [[12,12,11],[12,8,12],[11,12,12]])check('no increase '+reps,()=>{const w=workout();reps.forEach((r,i)=>w.progression_previous[i].reps=r);assert.equal(suggest(w),null)});
for(const count of [0,1,2,4])check('incomplete/different set count '+count,()=>{const w=workout();w.progression_previous=Array.from({length:count},()=>({...row(),exercise_key:'bench',completed:true}));assert.equal(suggest(w),null)});
check('mixed weights, wrong movement, edited weight, no range',()=>{for(const change of [w=>w.progression_previous[0].weight=90,w=>w.progression_previous[0].exercise_key='other',w=>w.sets[0].weight=110,w=>w.sets.forEach(r=>delete r.rep_range)]){const w=workout();change(w);assert.equal(suggest(w),null)}});
check('second set 7: adjust third only, completed sets immutable',()=>{const w=workout();w.sets[0].completed=w.sets[1].completed=true;w.sets[1].reps=7;const before=JSON.stringify(w.sets.slice(0,2)),s=suggest(w);assert.equal(s.weight,95);assert.equal(s.targets.join(','),'2');ctx.applyProgression(w,group(w),true);assert.equal(JSON.stringify(w.sets.slice(0,2)),before);assert.equal(w.sets[2].weight,95);assert.equal(suggest(w),null)});
check('no lower after valid/last set, never overwrite manually changed next set',()=>{for(const change of [w=>w.sets[1].reps=8,w=>w.sets[2].completed=true,w=>w.sets[2].weight=90]){const w=workout();w.sets[0].completed=w.sets[1].completed=true;w.sets[1].reps=7;change(w);assert.equal(suggest(w),null)}});
check('earlier unfinished sets not targeted when completing out of order',()=>{const w=workout();w.sets[1].completed=true;w.sets[1].reps=7;assert.equal(suggest(w).targets.join(','),'2')});
check('dismiss higher then allow later backoff',()=>{const w=workout();ctx.applyProgression(w,group(w),false);w.sets[0].completed=true;w.sets[0].reps=7;assert.equal(suggest(w).weight,95)});
check('kg with converted last history',()=>{const w=workout();for(const s of w.sets){s.weight=100/2.2046226218488;s.weight_unit='kg';s.rep_range={min:8,max:12,increment:2.5,unit:'kg'}}assert.equal(suggest(w).weight,47.8592)});
check('assistance reversed, zero floor and bodyweight',()=>{let w=workout();w.sets.forEach(s=>s.tracking_type='assisted_reps');assert.equal(suggest(w).weight,95);w.sets[0].completed=true;w.sets[0].reps=7;assert.equal(suggest(w).weight,105);w=workout();w.sets.forEach(s=>s.weight=0);w.sets[0].completed=true;w.sets[0].reps=7;assert.equal(suggest(w),null);w=workout();w.sets.forEach(s=>s.tracking_type='reps');assert.equal(suggest(w),null)});
console.log(cases+' progression permutations passed');
