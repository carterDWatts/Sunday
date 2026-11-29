const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start');await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
 await page.evaluate(()=>{view='chat';data.settings.chat_auto_save=false;chatState.enabled=true;
 chatState.turns=[{id:'training-preview',seq:1,status:'complete',user:'Make a push and pull cycle with a rest day.',assistant:'Your three-day cycle is ready.',proposal:{action:'batch_update',args:{changes:[
 {action:'routine_save',args:{id:'new-pull',name:'Cable pull',sets:[{exercise:'Seated Row (Cable)',weight:null,weight_unit:'lb',reps:8}],coaching_notes:'Build reps before increasing the load.'}},
 {action:'program_save',args:{id:'new-program',name:'Push and pull',mode:'cycle',steps:[{routine_id:'push'},{routine_id:'new-pull'},{routine_id:null}],coaching_notes:'Rest after two sessions.'}},
 {action:'program_activate',args:{program_id:'new-program',start_index:0}}]}}}];render();});
 assert.equal(await page.locator('.batch-change details').count(),2);
 assert.equal(await page.locator('.batch-change details[open]').count(),0);
 assert.ok(!(await page.locator('.chat-assistant').innerText()).includes('new-program'));
 await page.locator('.batch-change summary').nth(1).click();
 assert.deepEqual(await page.locator('.batch-change ol li').allTextContents(),['Push','Cable pull','Rest']);
 await page.locator('.batch-change summary').first().click();assert.ok((await page.locator('.batch-change').first().innerText()).includes('Build reps'));
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.screenshot({path:'/tmp/sunday-chat-training-'+engine.name()+'.png'});
 await page.evaluate(()=>{data.settings.chat_auto_save=true;chatState.turns[0].saved=true;render();});
 assert.equal(await page.locator('.batch-change').count(),0);assert.ok((await page.locator('.chat-markdown').innerText()).includes('cycle is ready'));
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': training chat review and saved presentation passed');
}})().catch(e=>{console.error(e);process.exit(1)});
