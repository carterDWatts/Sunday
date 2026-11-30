const {saveProgram}=require('./cardio_browser_helpers.cjs');
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base='http://127.0.0.1:18803';
(async()=>{
 for(const engine of [chromium,webkit]){
  const b=await engine.launch(),c=await b.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await c.newPage();p.setDefaultTimeout(12000);
  try{
   await p.goto(base+'/__test/start');await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.locator('.endurance-next').waitFor();
   await saveProgram(p,{kind:'custom',name:'Intervals',weekdays:[0,2,4],workouts:[{name:'Easy intervals',intensity:'easy',steps:[{kind:'walk',seconds:300},{kind:'run',seconds:120},{kind:'walk',seconds:300}]}],goals:[{title:'One minute',metric:'continuous_seconds',target:60}]});
   assert.equal(await p.evaluate(()=>data.endurance.active.plan.workouts[0].steps[1].seconds),120);
   await p.locator('.endurance-next').tap();await p.locator('.endurance-breakdown summary').tap();assert.match(await p.locator('.endurance-intervals').innerText(),/Run/);await p.locator('#modal [data-action=close]').tap();
   await p.getByRole('button',{name:'Train',exact:true}).tap();assert.equal(await p.locator('.endurance-home').count(),0);assert.equal(await p.getByRole('heading',{name:'Start workout',exact:true}).count(),1);
   console.log(engine.name()+': agent-created custom intervals, compact preview and lifting separation passed');
  }finally{await b.close()}
 }
 const b=await chromium.launch(),c=await b.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true}),p=await c.newPage();p.setDefaultTimeout(15000);
 try{
  await p.goto(base+'/__test/start?active=1');await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.evaluate(()=>navigator.serviceWorker.ready);await p.reload();await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.waitForFunction(()=>!!navigator.serviceWorker.controller);
  await c.setOffline(true);await p.reload();await p.locator('.endurance-home').waitFor();await p.getByRole('button',{name:'+ Log',exact:true}).tap();await p.getByLabel('Distance (km)').fill('2');await p.getByLabel('Moving time (min)').fill('30');await p.locator('#modal .btn').tap();await p.getByRole('button',{name:'1 pending save',exact:true}).waitFor();const before=await p.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id))[0].id);
  await p.reload();await p.getByRole('button',{name:'1 pending save',exact:true}).waitFor();assert.equal(await p.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id))[0].id),before);
  // After reconnecting, switching accounts cannot display the previous account’s runs.
  await c.setOffline(false);await p.waitForFunction(()=>data.endurance.activities.length===1,{},{timeout:30000});await p.goto(base+'/__test/start');await p.getByRole('button',{name:'Cardio',exact:true}).tap();assert.equal(await p.evaluate(()=>data.endurance.activities.length),0);await p.locator('.endurance-next').waitFor();assert.equal(await p.evaluate(()=>data.endurance.plans.length),1);assert.equal(await p.evaluate(()=>data.endurance.active.plan.name),'Beginner 5K');
  console.log('chromium: cold offline Cardio restore, durable outbox, reconnect and separate accounts passed');
 }catch(e){console.error(await p.evaluate(()=>({online:navigator.onLine,queue:localStorage.getItem('sunday-endurance-outbox:'+data.account.id),runs:data.endurance.activities,view})));throw e}finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)});
