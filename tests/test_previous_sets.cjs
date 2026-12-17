// Exercise history stays global, but each ordinal has its own best performance.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('web/templates.js','utf8');
const context=vm.createContext({data:{today:'2026-11-20',workouts:[]},movementCatalogue:[]});
vm.runInContext(source.slice(source.indexOf('const workoutExerciseKey='),source.indexOf('function refreshTemplatePrevious(')),context);
const set=(weight,reps=8,extra={})=>({exercise:'Bench',weight,reps,weight_unit:'lb',...extra});
const group=(count=3,extra={})=>({name:'Bench',sets:Array.from({length:count},(_,i)=>({index:i+7,row:set(null,8,{tracking_type:'weight_reps',...extra})}))});
const run=(sets,day='2026-11-19')=>({day,sets});
const values=rows=>Array.from(rows,s=>s?[s.weight,s.reps]:null);
const best=g=>values(context.previousTemplateSets(g||group()));

context.data.workouts=[run([set(200,8),set(170,7),set(160,10)],'2026-11-01'),run([set(180,7),set(180,9),set(150,7)]),run([set(120,12),set(110,11),set(100,10)])];
assert.deepEqual(best(),[[200,8],[180,9],[160,10]]);
assert.deepEqual(values([context.previousGroupSet(group(),8)]),[[180,9]],'Global row index maps to local slot 2');
assert.deepEqual(best(group(4)),[[200,8],[180,9],[160,10],null],'Never fill an unrecorded slot from another slot');
context.data.workouts.push(run([set(999),set(999),set(999)],'2026-11-21'));
assert.deepEqual(best(),[[200,8],[180,9],[160,10]],'Future entries are excluded');

// Explicit zero is a load. Keep the higher reps for tied zeroes and prefer a positive working weight.
context.data.workouts=[run([set(0,8),set(0,12),set(null,14)]),run([set(0,12),set(0,9),set(null,12)])];
assert.deepEqual(best(),[[0,12],[0,12],null]);
context.data.workouts.push(run([set(5,6),set(0,20,{completed:false}),set(0,0)]));
assert.deepEqual(best(),[[5,6],[0,12],null]);

// Sparse explicit numbers and older live-run metadata must not collapse slots.
context.data.workouts=[run([set(150,8,{set_number:1}),set(140,7,{set_number:3})]),run([set(145,9,{set_number:1,exercise_set_index:1})])];
assert.deepEqual(best(),[[150,8],[145,9],[140,7]]);
context.data.workouts=[run([set(999,8,{set_type:'warmup'}),set(140,7),set(130,6,{set_type:'drop'})])];
assert.deepEqual(best(),[[140,7],[130,6],null],'A warm-up never shifts working records');
const mixed=group(4);mixed.sets[1].row.set_type='warmup';
assert.deepEqual(best(mixed),[[140,7],null,[130,6],null],'Adding a warm-up to the current workout preserves its working records');
context.data.workouts=[run([set(100,5,{set_number:1,set_type:'warmup'}),set(180,8,{set_number:2}),set(150,6,{set_number:4})]),run([set(185,9),set(165,7),set(135,6)])];
assert.deepEqual(best(),[[185,9],[165,7],[150,6]],'Warm-ups and skipped work slots in historical and current workouts');
context.data.workouts=[run([set(90,5,{set_number:1,set_type:'Warm-up'}),set(180,8,{set_number:1}),set(150,6,{set_number:3})])];
assert.deepEqual(best(),[[180,8],null,[150,6]],'Imported working numbers can restart at one after a warm-up');
context.data.workouts=[run([set(180,8,{set_number:2,performance_set_index:0}),set(150,6,{set_number:4,performance_set_index:2})])];
assert.deepEqual(best(),[[180,8],null,[150,6]],'Unfinished warm-up recovered from the saved session layout');
assert.deepEqual(best(group(3,{set_type:'warmup'})),[null,null,null]);
context.data.workouts=[run([set(150,8,{completed:false}),set(140,7),set(130,6)])];
assert.deepEqual(best(),[null,[140,7],[130,6]]);

// Interleaved exercises and two occurrences of one exercise keep local ordinals.
context.data.workouts=[run([set(200,8,{exercise_group:'a'}),set(70,8,{exercise:'Row'}),set(100,8,{exercise_group:'b'}),set(180,7,{exercise_group:'a'}),set(60,8,{exercise:'Row'}),set(190,9,{exercise_group:'b'})])];
assert.deepEqual(best(),[[200,8],[190,9],null]);

// Compare in consistent units, preserve the winning weight AND reps unchanged.
context.data.workouts=[run([set(200,8),set(150,8),set(100,8)]),run([set(100,8,{weight_unit:'kg'}),set(70,8,{weight_unit:'kg'}),set(45,8,{weight_unit:'kg'})])];
assert.deepEqual(best(),[[100,8],[70,8],[100,8]]);
context.movementCatalogue=[{id:'bench',aliases:['Old bench name']}];
context.data.workouts=[run([set(200,8,{exercise:'Old bench name'}),set(180,9,{exercise:'Renamed bench',movement_id:'bench',set_number:2}),set(999,8,{movement_id:'different'})])];
assert.deepEqual(best(group(3,{movement_id:'bench'})),[[200,8],[180,9],null]);

for(const [kind,history,expected] of [
 ['assisted_reps',[[set(40,8),set(50,6)],[set(30,7),set(50,9)]],[[30,7],[50,9],null]],
 ['reps',[[set(null,12),set(null,8)],[set(null,10),set(null,9)]],[[null,12],[null,9],null]],
]){context.data.workouts=history.map(sets=>run(sets));assert.deepEqual(best(group(3,{tracking_type:kind})),expected,kind)}
context.data.workouts=[run([set(null,null,{duration_seconds:60}),set(null,null,{duration_seconds:30})]),run([set(null,null,{duration_seconds:45}),set(null,null,{duration_seconds:50})])];
assert.deepEqual(Array.from(context.previousTemplateSets(group(3,{tracking_type:'duration'})),s=>s?.duration_seconds??null),[60,50,null]);
context.data.workouts=[run([set(null,null,{distance:1,distance_unit:'mi',duration_seconds:600}),set(null,null,{distance:2,distance_unit:'km',duration_seconds:700})]),run([set(null,null,{distance:1.5,distance_unit:'km',duration_seconds:650}),set(null,null,{distance:1,distance_unit:'mi',duration_seconds:800})])];
assert.deepEqual(Array.from(context.previousTemplateSets(group(3,{tracking_type:'distance_duration'})),s=>s?[s.distance,s.distance_unit,s.duration_seconds]:null),[[1,'mi',600],[2,'km',700],null]);
console.log('Previous: independent slot records, sparse/legacy positions, groups, warm-ups, units, aliases and all tracking types passed');
