const {webkit}=require('playwright');
const assert=require('node:assert/strict');
async function checkTodayTargets(page,theme){
 const render=opts=>page.evaluate(opts=>{
  const {calorieGoal=2000,proteinGoal=140,overrideCalories=1650,overrideProtein=150,peakCalories=2600,peakProtein=160}=opts;
  data.settings.calorie_goal=calorieGoal;
  data.settings.protein_goal_g=proteinGoal;
  data.nutrition_targets={days:{[data.today]:{calorie_goal:overrideCalories,protein_goal_g:overrideProtein}}};
  data.daily=[[1000,75],[2000,150],[peakCalories,peakProtein]].map(([calories,protein_g],i)=>({
   day:shiftDay(data.today,i-2),weight_lb:150+i,calories,protein_g
  }));
  navigate('today');
  const chart=document.querySelector('.today-page svg[data-chart=progress]');
  const axis=name=>[...chart.querySelectorAll(`[data-metric="${name}"] text`)].map(t=>[t.textContent,Number(t.getAttribute('y'))]);
  return {
   calories:axis('calories'),protein:axis('protein'),weight:axis('weight'),
   guide:chart.querySelector('.progress-goal line')?.getAttribute('y1')??null,
   points:data.daily.map(d=>[...chart.querySelectorAll(`circle[data-day="${d.day}"]`)].map(c=>Number(c.getAttribute('cy')))),
   label:chart.getAttribute('aria-label')
  };
 },opts);
 const base=await render({});
 assert.equal(base.label,'Daily weight, calories and protein. Targets: 2,000 cal and 150 g protein.');
 const guide=Number(base.guide);
 assert.equal(base.calories.find(([text])=>text==='2,000')[1],guide+4);
 assert.equal(base.protein.find(([text])=>text==='150')[1],guide+4);
 assert.equal(base.points[0][1],base.points[0][2],'half of either target plots at the same height');
 assert.equal(base.points[1][1],guide);
 assert.equal(base.points[1][2],guide);
 assert.ok(base.points[2][1]<guide);
 assert.deepEqual(await render({overrideCalories:3000}),base);
 await page.locator('.today-page .lifetime').screenshot({path:`/tmp/today-targets-${theme}.png`});
 for(const opts of [{peakCalories:12500},{peakProtein:980}]){
  const outlier=await render(opts);
  assert.deepEqual(outlier.weight,base.weight);
  assert.deepEqual(outlier.points.map(p=>p[0]),base.points.map(p=>p[0]));
  assert.equal(outlier.points[1][1],outlier.points[1][2]);
  assert.ok(outlier.points.flat().every(y=>Number.isFinite(y)&&y>=55&&y<=250));
 }
 const noCalories=await render({calorieGoal:null});
 assert.ok(noCalories.label.includes('Targets: 150 g protein.'));
 assert.equal(noCalories.points[1][2],Number(noCalories.guide));
 const noProtein=await render({proteinGoal:null,overrideProtein:null});
 assert.ok(noProtein.label.includes('Targets: 2,000 cal.'));
 const noGoals=await render({calorieGoal:null,proteinGoal:null,overrideProtein:null});
 assert.equal(noGoals.guide,null);
 assert.ok(noGoals.points.flat().every(Number.isFinite));
}
(async()=>{
 const browser=await webkit.launch();
 try{
  for(const theme of ['sunday','evil-winter']){
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
   const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:18767/__test/start?theme='+theme);
   await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
   for(const units of ['imperial','metric']){
    const result=await page.evaluate(units=>{
     data.settings.unit_system=units;
     const samples={lean_mass_lb:[120,121],total_mass_lb:[151,152],fat_mass_lb:[25,26],body_fat_fraction:[19,20],bone_mass_lb:[5,5.1],visceral_fat_lb:[.3,.4]};
     const ranges=Object.entries(samples).flatMap(([key,vals])=>[vals,[vals[0]],[0],[0,1000]].map(raw=>{
      const values=raw.map(v=>key==='body_fat_fraction'?v:weightValue(v));return {key,values,...scanChartScale(values,key)};
     }));
     data.scans=[{day:'2026-11-01',lean_mass_lb:120,body_fat_fraction:.19},{day:'2026-11-19',lean_mass_lb:121,body_fat_fraction:.20}];
     statsTab='body';navigate('stats');
     const svg=document.querySelector('.scan-chart svg');
     const color=getComputedStyle(svg.querySelector('polyline')).stroke;
     const overflow=document.documentElement.scrollWidth>innerWidth;
     const probe=document.createElement('div');probe.innerHTML=strengthChart({name:'Bench press',points:[{day:'2026-11-01',value:120,weight:100,reps:6},{day:'2026-11-19',value:125,weight:105,reps:6}]});document.body.append(probe);
     const strength=probe.querySelector('svg[data-chart="strength"]');
     inspectStrength(strength,0,1);
     const selectedColor=getComputedStyle(strength.querySelectorAll('circle')[1]).fill;probe.remove();
     return {ranges,color,selectedColor,overflow};
    },units);
    for(const scale of result.ranges){
     assert.ok(scale.min>=0);assert.ok(scale.max>scale.min);assert.ok(scale.min<=Math.min(...scale.values));assert.ok(scale.max>=Math.max(...scale.values));
     const minimum={lean_mass_lb:20,total_mass_lb:20,fat_mass_lb:10,body_fat_fraction:10,bone_mass_lb:5,visceral_fat_lb:5}[scale.key]/(units==='metric'&&scale.key!=='body_fat_fraction'?2.2046226218488:1);
     assert.ok(scale.max-scale.min>=minimum-1e-8,JSON.stringify(scale));
    }
    assert.equal(result.overflow,false);
    assert.equal(result.color,theme==='sunday'?'rgb(240, 200, 75)':'rgb(179, 224, 241)');
    assert.equal(result.selectedColor,result.color);
    await page.screenshot({path:`/tmp/charts-${theme}-${units}.png`,fullPage:true});
   }
   await checkTodayTargets(page,theme);
   assert.deepEqual(errors,[]);await page.close();console.log(theme+': chart scales, Today targets and selected points passed');
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
