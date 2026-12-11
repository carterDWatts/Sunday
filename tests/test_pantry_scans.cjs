const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');const source=fs.readFileSync('web/app.js','utf8');
const c=vm.createContext({E:String,quantityText:(v,u)=>v+" "+u,num:v=>v==null?'—':String(v),dateLabel:String,metricUnits:()=>false,weightValue:v=>v,weightUnit:()=>"lb",document:{addEventListener(){}},data:{inventory:[{name:'Rice',quantity:2,unit:'cup',state:'dry',location:'Pantry'},{name:'Missing',quantity:0},{name:'Unknown',quantity:null},{name:'Salt',quantity:0,pantry_available:true}],scans:[{id:'one',day:'2026-11-01',body_fat_fraction:null},{id:'two',day:'2026-11-01',body_fat_fraction:.2}]}});
vm.runInContext(fs.readFileSync('web/body-scans.js','utf8'),c);
for(const name of ['groceryView','healthView'])vm.runInContext(source.split('\n').find(l=>l.startsWith('function '+name+'(')),c);
const pantry=c.groceryView();assert.ok(pantry.includes('Rice'));assert.ok(pantry.includes('Salt'));assert.ok(!pantry.includes('Missing'));assert.ok(!pantry.includes('Unknown'));assert.ok(!pantry.includes('Start today'));
const scans=c.healthView();assert.equal((scans.match(/class="body-scan"/g)||[]).length,2);assert.ok(!scans.includes('health-week'));assert.ok(!scans.includes('Nutrition'));assert.ok(!scans.includes('<strong>0%</strong>'));assert.ok(scans.includes('Body scans'));
console.log('Pantry-only view and individual body scans: passed');
