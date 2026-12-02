const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const {saveProgram}=require('./cardio_browser_helpers.cjs');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[],sends=[];
 page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/api/chat/send'))sends.push(r.url())});
 const cardio=()=>page.getByRole('button',{name:'Cardio',exact:true}).tap();
 try{
  for(const units of ['imperial','metric']){
   await page.goto(base+`/__test/start?pace=1&units=${units}&theme=${theme}`);await cardio();await page.locator('.endurance-next').waitFor();
   let a=await page.evaluate(()=>data.endurance.active);
   assert.equal(a.plan.name,'Beginner 5K');assert.equal(a.plan.starting_point.mode,'new');assert.equal(a.plan.distance_units,units);assert.deepEqual(a.plan.weekdays,[0,2,4]);
   assert.match(await page.locator('.endurance-next').innerText(),/Run 1 min × 8/);
   assert.equal(await page.locator('[data-endurance-form=goal],[data-endurance=new]').count(),0);
   assert.equal(await page.getByRole('button',{name:'Set goal',exact:true}).count(),0);
   const oldId=a.id;
   await page.getByRole('button',{name:'Adjust in chat',exact:true}).tap();
   const input=page.getByLabel('Message Sunday',{exact:true});assert.equal(await input.inputValue(),'');assert.equal(await page.evaluate(()=>chatDraftContext.kind),'running_program');assert.equal(await input.evaluate(el=>document.activeElement===el),true);
   await input.fill('I can run two miles comfortably and want to work toward a 10K.');await cardio();await page.getByRole('button',{name:'Adjust in chat',exact:true}).tap();
   assert.equal(await input.inputValue(),'I can run two miles comfortably and want to work toward a 10K.');assert.deepEqual(sends,[],'Opening chat never sends on the user’s behalf');
   // A saved agent plan is immediately reflected without reopening an onboarding flow.
   await saveProgram(page,{kind:'goal',goal_type:'10k',distance_units:units,starting_point:{mode:'distance',distance_m:3218.688},weekdays:[1,3,5]});
   await cardio();a=await page.evaluate(()=>data.endurance.active);
   assert.equal(a.plan.name,'10K');assert.notEqual(a.id,oldId);assert.equal(await page.evaluate(()=>data.endurance.plans.length),2);
   assert.match(await page.locator('.endurance-next').innerText(),units==='imperial'?/min\/mi/:/min\/km/);
   assert.equal(await page.evaluate(()=>data.endurance.activities.length),1);
   await page.reload();await cardio();assert.equal(await page.evaluate(()=>data.endurance.active.id),a.id);assert.equal(await page.evaluate(()=>data.endurance.plans.length),2);
   await page.screenshot({path:`/tmp/sunday-chat-program-${engine.name()}-${theme}-${units}.png`});
   // Existing edits and attachments survive the handoff too.
   await page.evaluate(()=>{chatDraft='Correct my earlier message';chatEditing={id:'test-edit',draft:'unsent draft',photos:[]};chatPhotos=['test-photo'];persistChatDraft()});
   await page.getByRole('button',{name:'Adjust in chat',exact:true}).tap();
   assert.equal(await input.inputValue(),'Correct my earlier message');assert.deepEqual(await page.evaluate(()=>chatPhotos),['test-photo']);assert.equal(await page.evaluate(()=>chatEditing.id),'test-edit');
  }
  // The silent initializer survives interrupted requests and replays exactly once.
  await page.route('**/api/endurance/action',route=>route.abort('internetdisconnected'));
  await page.goto(base+`/__test/start?units=imperial&theme=${theme}`);await cardio();await page.getByRole('button',{name:'1 pending save',exact:true}).waitFor();
  const pending=await page.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id)));
  assert.equal(pending.length,1);assert.equal(pending[0].body.action,'endurance_beginner');
  await page.evaluate(async()=>{await sundayEndurance.sync();await sundayEndurance.sync()});
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('sunday-endurance-outbox:'+data.account.id)).length),1);
  await page.unroute('**/api/endurance/action');await page.evaluate(()=>sundayEndurance.sync());await page.locator('.endurance-next').waitFor();assert.equal(await page.evaluate(()=>data.endurance.plans.length),1);
  // Deleting is intentional: no automatic resurrection on reload.
  await page.getByRole('button',{name:'Running plan actions',exact:true}).tap();await page.getByRole('button',{name:'Delete program',exact:true}).tap();await page.getByRole('button',{name:'Delete program',exact:true}).tap();
  await page.getByRole('button',{name:'Plan in chat',exact:true}).waitFor();await page.reload();await cardio();await page.getByRole('button',{name:'Plan in chat',exact:true}).waitFor();assert.equal(await page.evaluate(()=>data.endurance.plans.length),0);
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,': automatic beginner, units, chat handoff, draft preservation, tailored program, retry and deletion passed');
 }catch(e){await page.screenshot({path:'/tmp/sunday-chat-program-failure.png'});throw e}finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
