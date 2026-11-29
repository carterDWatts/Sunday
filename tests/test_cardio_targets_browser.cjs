const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18803';
const run=seconds=>({kind:'run',seconds}),walk=seconds=>({kind:'walk',seconds});
const cases=[
 {title:'Run 20 min',steps:[walk(300),run(1200),walk(300)],pace:'Easy pace'},
 {title:'Run 3 km',steps:[walk(300),{kind:'run',distance_m:3000},walk(300)],pace:'Easy pace'},
 {title:'Run 1 mi',unit:'imperial',steps:[{kind:'run',distance_m:1609.344}],pace:'Steady pace',intensity:'steady'},
 {title:'Run 1 min × 8',steps:[walk(300),...Array.from({length:7},()=>[run(60),walk(90)]).flat(),run(60),walk(300)],pace:'Easy pace',recovery:'90 sec walk between runs'},
 {title:'Run 9 min in 4 intervals',steps:[walk(300),run(90),walk(90),run(180),walk(180),run(90),walk(90),run(180),walk(300)],pace:'Easy pace'},
 {title:'2 run intervals',steps:[run(60),walk(90),{kind:'run',distance_m:500}],pace:'Hard effort',intensity:'hard'},
 {title:'Run 0.4 km × 3',steps:[{kind:'run',distance_m:400},{kind:'walk',distance_m:100},{kind:'run',distance_m:400},{kind:'walk',distance_m:100},{kind:'run',distance_m:400}],pace:'Steady pace',intensity:'steady',recovery:'0.1 km walk between runs'},
];
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const b=await engine.launch(),p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 p.on('pageerror',e=>errors.push(e.message));await p.addInitScript(()=>window.setInterval=()=>0);
 try{
  await p.goto(base+'/__test/start?active=1&lifting=1&theme='+theme);await p.getByRole('button',{name:'Cardio',exact:true}).tap();
  for(const sample of cases){
   await p.evaluate(sample=>{data.settings.unit_system=sample.unit||'metric';const next=data.endurance.active.schedule[0];next.prescription={name:'Generic name',steps:sample.steps,intensity:sample.intensity||'easy'};navigate('endurance')},sample);
   assert.equal(await p.locator('.endurance-target').innerText(),sample.title);assert.equal(await p.locator('.endurance-next .interval-track').count(),0);
   assert.match(await p.locator('.endurance-next').innerText(),new RegExp(sample.pace));if(sample.recovery)assert.ok((await p.locator('.endurance-next').innerText()).includes(sample.recovery));
   await p.getByRole('button',{name:'Today',exact:true}).tap();assert.equal(await p.locator('.today-endurance strong').innerText(),sample.title);assert.equal(await p.locator('.today-workout + .today-endurance').count(),1);
   await p.locator('.endurance-today-entry').tap();assert.equal(await p.locator('.endurance-breakdown').getAttribute('open'),null);assert.equal(await p.locator('.endurance-intervals').isVisible(),false);
   assert.equal(await p.locator('.endurance-target-info>span').first().innerText(),sample.pace);
   const box=await p.locator('#modal').boundingBox();assert.ok(box.width<=361&&box.height<360,'A run preview stays compact');
   if(sample.title==='Run 1 min × 8')await p.screenshot({path:`/tmp/sunday-simple-run-${engine.name()}-${theme}.png`});
   await p.locator('.endurance-breakdown summary').tap();assert.equal(await p.locator('.endurance-intervals').isVisible(),true);
   if(sample.steps[0].kind==='walk')assert.match(await p.locator('.endurance-intervals').innerText(),/Warm-up walk\s*5 min/);
   await p.touchscreen.tap(2,200);assert.equal(await p.locator('#modal').evaluate(el=>el.open),false);
  }
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,': timed/distance targets, units, repeats, mixed intervals, effort, Details and backdrop passed');
 }finally{await b.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
