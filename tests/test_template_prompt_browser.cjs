// Use the disposable account in tests/serve_program_preview.py.
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18767';
(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try{
   for(const theme of ['sunday','evil-winter']){
    const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
    const page=await context.newPage(),errors=[],saves=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(r.url().endsWith('/api/action')&&r.postDataJSON()?.args?.source_workout_id)saves.push(r.postDataJSON().args)});
    const train=()=>page.getByRole('button',{name:'Train',exact:true}).tap();
    const notices=page.locator('.workout-library [data-template-update=open]');
    async function ready(){
     await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training&&!offlineFlush&&!workoutOutbox().length);
     await page.waitForLoadState('networkidle');
    }
    const stored=()=>page.evaluate(()=>readLocalJSON(templateUpdateKey(data.account.id),[]));
    await page.goto(base+'/__test/start?theme='+theme);await ready();
    // A previous version stored a new entry for every dismissal and every Watch finish.
    await page.evaluate(()=>{
     const legacy=['A','E2','A','C','B','A'].map((name,i)=>({id:'old-'+i,name,choice:i<4?'ask':i===4?'keep':'saved',changes:['Set count']}));
     localStorage.setItem(templateUpdateKey(data.account.id),JSON.stringify(legacy));
     localStorage.setItem(templateUpdateKey('another-account'),JSON.stringify(legacy));
    });
    await page.reload();await ready();await train();
    assert.equal(await notices.count(),0,'Old prompts stacked above the workout library');
    assert.deepEqual(await stored(),[]);
    assert.equal(await page.evaluate(()=>readLocalJSON(templateUpdateKey('another-account')).length),6);
    const baseline=await page.evaluate(()=>data.training.routines.find(r=>r.id==='push').revision);
    for(const change of ['weight','reps','layout','offline']){
     await page.locator('.workout-template-main[data-id=push]').tap();
     await page.getByRole('button',{name:'Start workout',exact:true}).tap();
     await page.waitForFunction(()=>!trainingSyncRunning&&liveWorkout()?.revision>0);
     const edited=change==='layout'||change==='offline';
     if(edited)await page.locator('[data-training=add-set]').first().tap();
     if(change==='reps')await page.locator('[data-live-set="0"][data-key=reps]').fill('9');
     else await page.locator('[data-live-set="0"][data-key=weight]').fill('110');
     await page.locator('[data-training=complete-set][data-id="0"]').tap();
     if(change==='offline'){await ready();await context.setOffline(true)}
     const finish=page.getByRole('button',{name:'Finish',exact:true});
     await finish.tap();
     if(edited){
      const choose=page.locator('#action-sheet[open] [data-template-update=values]');
      await choose.waitFor();
      assert.equal(await page.getByText('Decide later',{exact:true}).count(),0);
      await page.touchscreen.tap(4,4);
      await page.keyboard.press('Escape');
      assert.ok(await choose.isVisible());
      assert.ok(await page.evaluate(()=>liveWorkout()&&!workoutOutbox().length));
      await page.getByRole('button',{name:'Back to workout'}).tap();
      assert.equal(await page.locator('#action-sheet[open]').count(),0);
      if(change==='layout'){
       await ready();await page.reload();await ready();await train();
       if(!await finish.isVisible())await page.getByRole('button',{name:'Resume workout',exact:true}).first().tap();
      }
      await finish.tap();
      await page.locator('#action-sheet[open] [data-template-update=keep]').tap();
     }
     await page.locator('[data-workout-finish=done]').tap();
     assert.equal(await page.locator('#action-sheet[open] [data-template-update]').count(),0);
     assert.deepEqual(await stored(),[]);
     if(change==='offline'){
      await train();assert.equal(await notices.count(),0);
      assert.equal(await page.locator('[data-offline-sync]').count(),1);
      await context.setOffline(false);
     }
     await ready();await page.reload();await ready();await train();
     assert.equal(await notices.count(),0);
     assert.deepEqual(await stored(),[]);
     const next=await page.evaluate(()=>offlineStartWorkout('push').sets);
     assert.equal(next.length,1);
     assert.equal(next[0].weight,110);
     assert.equal(next[0].reps,change==='weight'?8:9);
    }
    assert.equal(saves.length,0);
    assert.deepEqual(await page.evaluate(()=>[data.workouts.length,data.training.routines.find(r=>r.id==='push').revision]),[4,baseline]);
    // Real sync errors are actionable but occupy at most one line on Train.
    await page.evaluate(()=>{
     const legacy=['ask','conflict','keep','update','conflict','saved'].map((choice,i)=>({id:'old-'+i,name:'Push',choice,changes:[],error:'Template changed'}));
     localStorage.setItem(templateUpdateKey(data.account.id),JSON.stringify(legacy));
     redrawTraining();
    });
    assert.deepEqual((await stored()).map(o=>o.choice),['conflict','update','conflict']);
    for(let i=0;i<2;i++){
     assert.equal(await notices.count(),1);
     await notices.tap();
     await page.locator('[data-template-update=keep]').tap();
    }
    assert.equal(await notices.count(),1);
    assert.deepEqual((await stored()).map(o=>o.choice),['update']);
    assert.deepEqual(errors,[]);
    await context.close();
    console.log(engine.name(),theme,'automatic values, mandatory choice, legacy cleanup, reload, offline replay, history and pending saves passed');
   }
  }finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
