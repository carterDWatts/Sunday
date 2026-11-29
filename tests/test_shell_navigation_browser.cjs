const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const b=await engine.launch(),p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 try{
  await p.goto('http://127.0.0.1:18803/__test/start?active=1');await p.locator('#chat-message').fill('Keep my draft through the update');await p.getByRole('button',{name:'Hide keyboard'}).tap();
  for(const [label,id] of [['Today','today'],['Train','train'],['Cardio','endurance'],['Stats','stats']]){
   await p.getByRole('button',{name:label,exact:true}).tap();await p.reload();await p.locator('.page-tabs [aria-current=page]').waitFor();
   assert.equal(await p.locator('.page-tabs [aria-current=page]').getAttribute('data-id'),id);
  }
  await p.getByRole('button',{name:'Chat',exact:true}).tap();assert.equal(await p.locator('#chat-message').inputValue(),'Keep my draft through the update');
  await p.evaluate(()=>sessionStorage.setItem('sunday-view','not-a-page'));await p.reload();await p.locator('#chat-message').waitFor();assert.equal(await p.locator('.page-tabs [aria-current=page]').getAttribute('data-id'),'chat');
  console.log(engine.name()+': online refresh preserves all primary pages and chat draft; invalid saved page falls back safely');
 }finally{await b.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
