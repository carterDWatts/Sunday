const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const ctx=vm.createContext({document:{addEventListener(){}},console});
for(const file of ['web/strength-benchmarks-data.js','web/strength-benchmarks.js'])vm.runInContext(fs.readFileSync(file,'utf8'),ctx);
const cells=vm.runInContext('STRENGTH_BENCHMARK_DATA.cells',ctx);assert.equal(cells.length,180);
for(const row of cells){assert.ok(row.n>=100);assert.equal(row.thresholds_kg.length,5);assert.ok(row.thresholds_kg.every((n,i,a)=>n>0&&(!i||n>a[i-1])))}
for(const [name,lift] of [['Bench Press (Barbell)','bench'],['  BARBELL BENCH PRESS  ','bench'],['Squat (Barbell)','squat'],['Deadlift','deadlift'],['Sumo Deadlift (Barbell)','deadlift']])assert.equal(ctx.benchmarkLift(name),lift);
for(const name of ['Iso-Lateral Bench Press (Machine)','Incline Bench Press (Barbell)','Bench Press (Dumbbell)','Smith Machine Squat','Front Squat','Romanian Deadlift','Cable Row','Decline Crunch'])assert.equal(ctx.benchmarkLift(name),null,name);
const cell=ctx.benchmarkCell('bench','M','18-39',69);assert.equal(cell.weight_min_kg,60);assert.equal(ctx.benchmarkCell('bench','M','18-39',70).weight_min_kg,70);
for(const value of [NaN,0,29.9,200,500])assert.equal(ctx.benchmarkCell('bench','M','18-39',value),null);
assert.equal(ctx.benchmarkCell('bench','','18-39',69),null);assert.equal(ctx.benchmarkCell('bench','M','12-17',69),null);
assert.equal(ctx.benchmarkPosition(0,cell.thresholds_kg).position,0);assert.equal(ctx.benchmarkPosition(999,cell.thresholds_kg).position,1);
cell.thresholds_kg.forEach((v,i)=>{const r=ctx.benchmarkPosition(v,cell.thresholds_kg);assert.equal(r.level,i);assert.ok(Math.abs(r.position-(.1+i*.2))<1e-9)});
assert.equal(ctx.benchmarkPosition(-1,cell.thresholds_kg),null);assert.equal(ctx.benchmarkPosition(100,[1,2,2,4,5]),null);
const source={daily:[{day:'2026-11-10',weight_lb:150},{day:'2026-11-20',weight_lb:170}],scans:[{day:'2026-11-12',total_mass_lb:152}]};
assert.equal(ctx.benchmarkBodyweight(source,'2026-11-15').value,152);assert.equal(ctx.benchmarkBodyweight(source,'2026-11-21').value,170);assert.equal(ctx.benchmarkBodyweight(source,'2026-11-01'),null);
console.log('Strength benchmarks: dataset cells, exact aliases, exclusions, bodyweight boundaries, missing groups, dial bounds and historical weight passed');
