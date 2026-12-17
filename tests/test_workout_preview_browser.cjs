// Run with tests/serve_program_preview.py and disposable accounts only.
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_BASE||'http://127.0.0.1:18767';

(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try{
   for(const [theme,width] of [['sunday',393],['evil-winter',320]]){
    const context=await browser.newContext({viewport:{width,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
    const page=await context.newPage(),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(base+'/__test/start?preview=1&theme='+theme);
    await page.getByRole('button',{name:'Train',exact:true}).click();
    const tile=page.locator('.workout-template-main[data-id=push]');
    const lines=page.locator('.workout-preview p');
    await tile.tap();
    await page.locator('.preview-start').waitFor();
    assert.deepEqual(await lines.allTextContents(),[
     '3 sets · 135 lb × 10 / 9 / 8',
     '3 sets · 120 lb × 12 · 110 lb × 11 · 100 lb × 10',
     '3 sets · 16.25 lb × 10',
     '1 set · 0 lb × 12'
    ]);
    assert.ok(await lines.evaluateAll(els=>els.every(el=>el.scrollWidth<=el.clientWidth)));
    if(width===393)assert.ok(await lines.evaluateAll(els=>els.every(el=>el.offsetHeight<=parseFloat(getComputedStyle(el).lineHeight)+1)));
    await page.touchscreen.tap(5,5);
    await page.locator('#modal[open]').waitFor({state:'hidden'});
    assert.ok(await page.evaluate(()=>!liveWorkout()&&!workoutOutbox().length));

    await page.evaluate(()=>{data.settings.unit_system='metric'});
    await tile.tap();
    assert.equal(await lines.first().textContent(),'3 sets · 61.23 kg × 10 / 9 / 8');
    assert.equal(await lines.last().textContent(),'1 set · 0 kg × 12');
    assert.ok(await lines.evaluateAll(els=>els.every(el=>el.scrollWidth<=el.clientWidth)));
    await page.locator('#modal [aria-label=Close]').tap();

    await context.setOffline(true);
    await page.evaluate(()=>{
     data.settings.unit_system='imperial';
     const workout=offlineStartWorkout('push');
     Object.assign(workout.sets[0],{weight:137.5,reps:11,completed:true});
     queueOfflineEnd(workout,'finish');
    });
    await tile.tap();
    assert.equal(await lines.first().textContent(),'3 sets · 137.5 lb × 11 · 135 lb × 9 · 135 lb × 8');
    await page.locator('.preview-start').tap();
    await page.waitForSelector('#workout-sheet[open]');
    assert.deepEqual(await page.evaluate(()=>liveWorkout().sets.slice(0,3).map(s=>[s.weight,s.reps])),[[137.5,11],[135,9],[135,8]]);
    const examples=await page.evaluate(()=>[
     [{reps:10},{reps:8}], [{},{}], [{},{weight:0,reps:12}], [{weight:20}], [{weight:15,reps:12},{weight:15}]
    ].map(rows=>workoutPreviewDetails(rows.map(row=>({row}))).replace(/<\/?span>/g,'')));
    assert.deepEqual(examples,['2 sets · 10 / 8 reps','2 sets','2 sets · — · 0 lb × 12','1 set · 20 lb','2 sets · 15 lb × 12 / —']);
    assert.deepEqual(errors,[]);
    console.log(engine.name(),theme,width,'compact preview, metric, dismiss, offline finish and restart passed');
    await context.close();
   }
  }finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exitCode=1});
