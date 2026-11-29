const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base='http://127.0.0.1:18803';
(async()=>{
 for(const engine of [chromium,webkit]){
  const b=await engine.launch(),c=await b.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),p=await c.newPage();p.setDefaultTimeout(12000);
  try{
   await p.goto(base+'/__test/start');await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.locator('[data-endurance=new]').first().tap();await p.getByRole('button',{name:'Custom sessions',exact:true}).tap();await p.getByLabel('Name',{exact:true}).fill('Intervals');await p.getByLabel('Milestone (min continuous)').fill('1');await p.getByRole('button',{name:'+ Run',exact:true}).tap();await p.getByLabel('Name',{exact:true}).fill('Easy intervals');
   const input=p.locator('[name=step_value]').nth(1);assert.equal(await input.inputValue(),'');assert.equal(await input.getAttribute('placeholder'),'1');await input.fill('2');await p.locator('#modal .btn').tap();
   assert.equal(await p.getByLabel('Name',{exact:true}).inputValue(),'Intervals');await p.getByRole('button',{name:'Save plan',exact:true}).tap();await p.waitForFunction(()=>data.endurance.plans.length===1);assert.equal(await p.evaluate(()=>data.endurance.plans[0].workouts[0].steps[1].seconds),120);
   // A failed validation retains the form but does not poison the outbox.
   await p.locator('[data-endurance=new]').first().tap();await p.getByRole('button',{name:'Next',exact:true}).tap();await p.getByLabel('Starting point',{exact:true}).selectOption('new');await p.getByRole('button',{name:'Next',exact:true}).tap();for(let i=0;i<7;i++){const box=p.locator(`[name=weekdays][value="${i}"]`);await box.setChecked(i===0||i===1)}await p.getByRole('button',{name:'Start goal',exact:true}).tap();await p.getByText('Leave a rest day between runs',{exact:true}).waitFor();assert.equal(await p.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id)).length),0);
   await p.locator('[name=weekdays][value="1"]').uncheck();await p.locator('[name=weekdays][value="2"]').check();await p.getByRole('button',{name:'Start goal',exact:true}).tap();await p.waitForFunction(()=>data.endurance.plans.length===2);
   await p.getByRole('button',{name:'Train',exact:true}).tap();assert.equal(await p.locator('.endurance-home').count(),0);assert.equal(await p.getByRole('heading',{name:'Start workout',exact:true}).count(),1);
   console.log(engine.name()+': custom intervals, replacement placeholders, correction after validation, lifting separation passed');
  }finally{await b.close()}
 }
 const b=await chromium.launch(),c=await b.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true}),p=await c.newPage();p.setDefaultTimeout(15000);
 try{
  await p.goto(base+'/__test/start?active=1');await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.evaluate(()=>navigator.serviceWorker.ready);await p.reload();await p.getByRole('button',{name:'Cardio',exact:true}).tap();await p.waitForFunction(()=>!!navigator.serviceWorker.controller);
  await c.setOffline(true);await p.reload();await p.locator('.endurance-home').waitFor();await p.getByRole('button',{name:'+ Log',exact:true}).tap();await p.getByLabel('Distance (km)').fill('2');await p.getByLabel('Moving time (min)').fill('30');await p.locator('#modal .btn').tap();await p.getByRole('button',{name:'1 pending save',exact:true}).waitFor();const before=await p.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id))[0].id);
  await p.reload();await p.getByRole('button',{name:'1 pending save',exact:true}).waitFor();assert.equal(await p.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id))[0].id),before);
  // After reconnecting, switching accounts cannot display the previous account’s runs.
  await c.setOffline(false);await p.waitForFunction(()=>data.endurance.activities.length===1,{},{timeout:30000});await p.goto(base+'/__test/start');await p.getByRole('button',{name:'Cardio',exact:true}).tap();assert.equal(await p.evaluate(()=>data.endurance.activities.length),0);assert.equal(await p.evaluate(()=>data.endurance.plans.length),0);
  console.log('chromium: cold offline Cardio restore, durable outbox, reconnect and separate accounts passed');
 }catch(e){console.error(await p.evaluate(()=>({online:navigator.onLine,queue:localStorage.getItem('sunday-endurance-outbox:'+data.account.id),runs:data.endurance.activities,view})));throw e}finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)});
