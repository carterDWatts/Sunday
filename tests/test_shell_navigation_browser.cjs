const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const b=await engine.launch(),p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 try{
  const cardioRequests=[];
  p.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/endurance'))cardioRequests.push(r.url())});
  await p.goto('http://127.0.0.1:18768/__test/start?test=nav-'+require("node:crypto").randomUUID());await p.locator('#chat-message').fill('Keep my draft through the update');await p.getByRole('button',{name:'Hide keyboard'}).tap();
  for(const [label,id] of [['Today','today'],['Train','train'],['Stats','stats']]){
   await p.getByRole('button',{name:label,exact:true}).tap();await p.reload();await p.locator('.page-tabs [aria-current=page]').waitFor();
   assert.equal(await p.locator('.page-tabs [aria-current=page]').getAttribute('data-id'),id);
  }
  await p.getByRole('button',{name:'Chat',exact:true}).tap();assert.equal(await p.locator('#chat-message').inputValue(),'Keep my draft through the update');
  await p.evaluate(()=>sessionStorage.setItem('sunday-view','not-a-page'));await p.reload();await p.locator('#chat-message').waitFor();assert.equal(await p.locator('.page-tabs [aria-current=page]').getAttribute('data-id'),'chat');
  await p.evaluate(()=>sessionStorage.setItem('sunday-view','endurance'));
  await p.reload();
  await p.locator('.page-tabs [data-id=today][aria-current=page]').waitFor();
  await p.goto('http://127.0.0.1:18768/?view=endurance');
  await p.locator('.day-stats').waitFor();
  assert.equal(new URL(p.url()).searchParams.get('view'),'today');
  await p.evaluate(()=>{
   data.endurance.activities=[{id:'run',name:'Recorded run',date:data.today,distance_m:1609,moving_seconds:600}];
   navigate('endurance');
  });
  assert.equal(await p.evaluate(()=>view),'today');
  assert.equal(await p.evaluate(()=>window.sundayEndurance.todaySummary()),null);
  assert.equal(await p.locator('.today-endurance,.endurance-home,[data-id=endurance]').count(),0);
  assert.deepEqual(cardioRequests,[]);
  console.log(engine.name()+': primary tabs and chat draft survive reload; old Cardio routes open Today without creating a plan');
 }finally{await b.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
