const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const b=await engine.launch(),p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.addInitScript(()=>window.setInterval=()=>0);await p.goto(process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18767/__test/start?precision=1');await p.waitForSelector('#chat-message');
 assert.equal(await p.locator('.page-tabs button').count(),5);assert.deepEqual(await p.locator('.page-tabs button').evaluateAll(es=>es.map(e=>e.getAttribute('aria-label'))),['Chat','Today','Train','Cardio','Stats']);
 assert.equal(await p.locator('.page-tabs').innerText(),'');assert.equal(await p.locator('[data-action=menu]').count(),0);assert.equal(await p.locator('.header-tools [data-action=meal-reference]').count(),0);
 await p.locator('#chat-message').fill('Keep this draft across all five pages');assert.equal(await p.locator('.page-tabs').isVisible(),true); // Headless focus has no software keyboard or viewport resize.
 await p.locator('.keyboard-dismiss').click();await p.locator('.page-tabs').waitFor({state:'visible'});assert.equal(await p.locator('.page-tabs').isVisible(),true);
 const nav=p.locator('.page-tabs');
 await nav.getByRole('button',{name:'Today',exact:true}).click();assert.equal(await p.locator('.day-stats').count(),1);assert.equal(await p.locator('.lifetime').count(),1);assert.equal(await p.locator('.trends').count(),0);
 await nav.getByRole('button',{name:'Train',exact:true}).click();assert.equal(await p.locator('.template-grid').count(),1);assert.equal(await p.locator('.strength-grid,.workout-history,.log-tabs').count(),0);
 await nav.getByRole('button',{name:'Cardio',exact:true}).click();assert.equal(await p.locator('.endurance-home').count(),1);assert.equal(await p.locator('.training-content').count(),0);
 await nav.getByRole('button',{name:'Stats',exact:true}).click();assert.equal(await p.locator('.weekly-slider').count(),1);assert.equal(await p.locator('.lifetime').count(),0);assert.deepEqual(await p.locator('[data-action=stats-tab]').allTextContents(),['Nutrition','Body','Weights']);await p.getByRole('button',{name:'Weights',exact:true}).click();assert.equal(await p.locator('.workout-history').count(),1);
 await p.getByRole('button',{name:'Body',exact:true}).click();assert.equal(await p.locator('.body-scans').count(),1);
 await p.getByRole('button',{name:'Nutrition',exact:true}).click();assert.equal(await p.locator('.weekly-slider').count(),1);assert.equal(await p.locator('.lifetime').count(),0);
 await nav.getByRole('button',{name:'Chat',exact:true}).click();assert.equal(await p.locator('#chat-message').inputValue(),'Keep this draft across all five pages');
 // Background refresh must leave the input node intact with the new header/nav.
 assert.ok(await p.evaluate(()=>{const input=document.querySelector('#chat-message');render();return input===document.querySelector('#chat-message')}));
 await p.getByRole('button',{name:'Account',exact:true}).click();await p.getByRole('button',{name:'Body goals',exact:true}).click();assert.equal(await p.locator('.goals-list').count(),1);
 await p.getByRole('button',{name:'Account',exact:true}).click();await p.getByRole('button',{name:'Meals & groceries',exact:true}).click();assert.equal(await p.locator('.log-content').count(),1);
 // Swiping is restricted to the bottom bar; row and chart gestures keep their own meaning.
 await p.locator('.page-tabs [data-id=chat]').click();const box=await nav.boundingBox();await p.mouse.move(box.x+box.width*.7,box.y+20);await p.mouse.down();await p.mouse.move(box.x+box.width*.3,box.y+20,{steps:6});await p.mouse.up();assert.equal(await p.evaluate(()=>view),'today');
 for(const theme of ['sunday','evil-winter']){
  await p.evaluate(t=>{data.settings.theme=t;applyTheme(t)},theme);
  for(const width of [320,393,1100]){await p.setViewportSize({width,height:852});for(const id of ['chat','today','train','endurance','stats']){await p.evaluate(id=>navigate(id),id);assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));const rect=await nav.boundingBox();assert.ok(rect.height>=44&&rect.height<=85);assert.ok(rect.y+rect.height<=852.5);if(id==='chat'){const compose=await p.locator('.chat-compose').boundingBox();assert.ok(compose.y+compose.height<=rect.y+1)}assert.equal(await nav.locator('[aria-current=page]').getAttribute('data-id'),id);}}
  await p.setViewportSize({width:393,height:852});await p.evaluate(()=>navigate('chat'));await p.screenshot({path:`/tmp/sunday-navigation-${theme}-${engine.name()}.png`});
 }
 assert.deepEqual(errors,[]);await b.close();console.log(engine.name()+': five icon tabs, secondary destinations, chart/history split, draft retention, safe swipe, theme/viewport layout passed');
}})().catch(e=>{console.error(e);process.exit(1)});
