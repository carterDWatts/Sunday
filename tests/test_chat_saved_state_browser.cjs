const {chromium,webkit}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>window.setInterval=()=>0);
 await page.addInitScript({path:'tests/fixtures/native_workout.js'});
 await page.route('http://sunday.test/**',route=>{const name=new URL(route.request().url()).pathname.slice(1)||'index.html',file=path.join('web',name);if(name.includes('..')||!fs.existsSync(file))return route.abort();return route.fulfill({body:fs.readFileSync(file),contentType:name.endsWith('.js')?'application/javascript':name.endsWith('.css')?'text/css':name.endsWith('.html')?'text/html':'image/svg+xml'})});
 await page.goto('http://sunday.test/');await page.waitForSelector('#chat-message');
 await page.evaluate(()=>{
  window.serverState=structuredClone(data);serverState.daily=[{day:data.today,calories:400,protein_g:20}];
  serverState.recipes=[{recipe_id:'9',name:'Sandwich',calories:746.67,protein:56.67,yield:1,ingredients:[],instructions:''}];
  serverState.plans=[{meals:[{date:data.today,slot:'lunch',recipe_id:'9',servings:1,status:'planned'}]}];
  adoptState(structuredClone(serverState));window.serverChat=structuredClone(chatState);
  window.stateReads=0;window.holdState=false;window.failState=false;window.releases=[];
  window.fetch=async url=>{
   if(url==='/api/chat')return {ok:true,json:async()=>structuredClone(serverChat)};
   if(url==='/api/state'){
    stateReads++;const snapshot=structuredClone(serverState);
    if(holdState)await new Promise(r=>releases.push(r));
    if(failState)throw Error('Connection interrupted');
    return {ok:true,json:async()=>snapshot};
   }throw Error('Unexpected request '+url);
  };
  window.newReceipt=(n,saved=true)=>{serverChat.turns.push({id:'saved-'+n,seq:n+1,user:'Save my meal',status:saved?'complete':'pending',assistant:saved?'Saved.':'',saved});};
  newReceipt(1);serverState.daily[0].calories=1173.33;serverState.daily[0].protein_g=79.33;serverState.plans[0].meals[0].status='cooked';holdState=true;window.poll=syncChat();
 });
 await page.waitForFunction(()=>releases.length>0);
 // Real navigation while the saved receipt's state read is in flight.
 await page.locator('.page-tabs [data-id=today]').click();
 await page.evaluate(()=>{holdState=false;releases.splice(0).forEach(r=>r())});await page.evaluate(()=>poll);
 assert.equal(await page.locator('.today-meals').count(),0);assert.match(await page.locator('.day-stats').innerText(),/1,175/);
 assert.equal(await page.evaluate(()=>JSON.parse(document.querySelector('.interactive-progress').dataset.points).at(-1).calories),1173.33);
 assert.equal(await page.evaluate(()=>chatStateNeedsRefresh),false);
 // Failed state fetch must remain dirty after the saved receipt has been adopted.
 await page.evaluate(()=>{view='chat';render();newReceipt(2);serverState.daily[0].calories=1205;failState=true;});await page.evaluate(()=>syncChat());
 assert.equal(await page.evaluate(()=>chatStateNeedsRefresh),true);assert.equal(await page.evaluate(()=>data.daily[0].calories),1173.33);
 await page.evaluate(()=>{failState=false;view='today';render()});await page.evaluate(()=>syncChat());assert.equal(await page.evaluate(()=>data.daily[0].calories),1205);
 // Pending replies continue to synchronize while Today is visible.
 await page.evaluate(()=>{newReceipt(3,false);adoptChatHistory(structuredClone(serverChat),++chatReadSequence);serverChat.turns.at(-1).status='complete';serverChat.turns.at(-1).saved=true;serverState.daily[0].protein_g=90;});await page.evaluate(()=>syncChat());
 assert.match(await page.locator('.day-stats').innerText(),/90/);assert.equal(await page.evaluate(()=>data.daily[0].protein_g),90);
 // A new save invalidates an older, unrelated navigation snapshot.
 await page.evaluate(()=>{view='chat';render();stateLoadedAt=0;holdState=true;window.oldNav=refreshNavigation()});await page.waitForFunction(()=>releases.length>0);
 await page.evaluate(()=>{serverState.daily[0].calories=1300;newReceipt(4);window.latest=syncChat()});await page.waitForFunction(()=>releases.length>=2);
 await page.evaluate(()=>{holdState=false;releases.splice(0).forEach(r=>r())});await page.evaluate(()=>Promise.all([oldNav,latest]));assert.equal(await page.evaluate(()=>data.daily[0].calories),1300);
 // An account change must discard an outstanding response.
 await page.evaluate(()=>{newReceipt(5);holdState=true;window.lastPoll=syncChat()});await page.waitForFunction(()=>releases.length>0);
 await page.evaluate(()=>{adoptState({...structuredClone(serverState),account:{id:'other'}});holdState=false;releases.splice(0).forEach(r=>r())});await page.evaluate(()=>lastPoll);
 assert.equal(await page.evaluate(()=>data.account.id),'other');assert.deepEqual(errors,[]);
 console.log(engine.name()+': saved meal removal, graph refresh across navigation, failed-read retry, background completion, stale reads and account isolation passed');
 }finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
