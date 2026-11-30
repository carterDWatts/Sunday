/* Program hierarchy, verified growth and status permutations in both browser engines. */
const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18803';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),page=await context.newPage(),errors=[];
 page.setDefaultTimeout(12000);page.on('pageerror',e=>errors.push(e.message));
 const tap=a=>page.locator(`[data-endurance="${a}"]:visible`).first().tap();
 const next=()=>page.getByRole('button',{name:'Next',exact:true}).tap();
 const close=()=>page.locator('#modal [data-action=close]').tap();
 try{
  await page.goto(base+`/__test/start?units=imperial&theme=${theme}`);await page.getByRole('button',{name:'Cardio',exact:true}).tap();
  await page.getByRole('button',{name:'10K',exact:true}).tap();assert.equal(await page.getByLabel('Goal distance').inputValue(),'10k');await close();
  assert.equal(await page.evaluate(()=>data.endurance.active),null,'Quick choices do not save a program');
  await tap('new');await next();await page.getByLabel('Starting point').selectOption('distance');await page.getByLabel('Distance (mi)',{exact:true}).fill('1');await next();
  const day=await page.evaluate(()=>(new Date(data.today+'T12:00:00').getDay()+6)%7);
  for(let i=0;i<7;i++)await page.locator(`[name=weekdays][value="${i}"]`).setChecked([day,(day+2)%7,(day+4)%7].includes(i));
  await page.getByRole('button',{name:'Start goal',exact:true}).tap();await page.locator('.endurance-route').waitFor();
  assert.match(await page.locator('.endurance-program').innerText(),/Starting point.*\n1 mi continuous/);
  assert.match(await page.locator('.endurance-stage').innerText(),/Building distance/);
  assert.equal(await page.locator('.endurance-growth').count(),0,'No fabricated growth before recorded runs');
  assert.deepEqual(await page.locator('.endurance-route-goal .endurance-route-link>span:first-child>span').allTextContents(),['2 miles','5K']);
  assert.equal(await page.locator('.endurance-target').evaluate(el=>getComputedStyle(el).fontWeight),'400');
  const before=await page.evaluate(()=>JSON.stringify(data.endurance.active));
  await tap('session');await page.getByRole('button',{name:'Log run',exact:true}).tap();assert.equal(await page.getByLabel('Distance (mi)',{exact:true}).inputValue(),'');await close();
  assert.equal(await page.evaluate(()=>JSON.stringify(data.endurance.active)),before);
  // A recorded run needs explicit continuity/review before it becomes measured growth.
  await tap('log');await page.getByLabel('Distance (mi)',{exact:true}).fill('1.5');await page.getByLabel('Moving time (min)',{exact:true}).fill('18');await page.locator('#modal .btn').tap();await page.locator('.review-run').waitFor();
  assert.equal(await page.locator('.endurance-growth').count(),0);
  await tap('review');await page.getByText('As planned',{exact:true}).tap();await page.getByText('Kinda easy',{exact:true}).tap();await page.getByText('No walking in the recorded activity',{exact:true}).tap();await page.locator('#modal .btn').tap();
  await page.locator('.endurance-growth').waitFor();assert.match(await page.locator('.endurance-growth').innerText(),/1.5 mi/);assert.match(await page.locator('.endurance-growth').innerText(),/\+0.5 mi/);
  assert.equal(await page.locator('.endurance-growth progress').getAttribute('max'),'5000');
  assert.ok(Math.abs(Number(await page.locator('.endurance-growth progress').getAttribute('value'))-2414.016)<.001);
  const valid=await page.evaluate(()=>structuredClone(data.endurance.active));
  for(const width of [320,375,414,768]){
   await page.setViewportSize({width,height:900});await page.evaluate(()=>window.scrollTo(0,0));
   const over=await page.evaluate(()=>[...document.querySelectorAll('.endurance-home button,.endurance-route')].filter(el=>{const r=el.getBoundingClientRect();return r.left<0||r.right>innerWidth+1}).map(el=>el.className));assert.deepEqual(over,[],`${width}px overflow`);
   await page.screenshot({path:`/tmp/sunday-program-${engine.name()}-${theme}-${width}.png`});
  }
  await page.setViewportSize({width:393,height:852});
  await page.locator('.endurance-route-link').last().tap();const box=await page.locator('#modal').boundingBox();assert.ok(box.width<=361&&box.x>=12);await page.touchscreen.tap(2,200);assert.equal(await page.locator('#modal').evaluate(el=>el.open),false);
  await tap('week');assert.match(await page.locator('.endurance-calendar h2').innerText(),/Last week/);
  await page.locator('[data-endurance=week][data-eid="1"]').tap();assert.equal(await page.locator('.endurance-calendar h2').innerText(),'This week');
  // Display permutations retain actions and never label pending/pain/interval runs as continuous growth.
  for(const change of ['pain','continuous','completion']){
   await page.evaluate(({valid,change})=>{data.endurance.active=structuredClone(valid);const r=data.endurance.active.attempts[0];r[change]=change==='pain'?true:change==='continuous'?false:null;render()},{valid,change});
   assert.equal(await page.locator('.endurance-growth').count(),0,change);
  }
  await page.evaluate(valid=>{data.endurance.active=structuredClone(valid);data.endurance.active.paused=true;data.endurance.active.schedule=[];render()},valid);
  assert.equal(await page.getByRole('button',{name:'Resume',exact:true}).count(),1);assert.equal(await page.locator('.endurance-next').count(),0);
  await page.evaluate(valid=>{data.endurance.active=structuredClone(valid);Object.assign(data.endurance.active,{complete:true,needs_distance:true,schedule:[]});render()},valid);
  assert.equal(await page.getByRole('button',{name:'Set current distance',exact:true}).count(),1);assert.equal(await page.getByRole('button',{name:'Next goal',exact:true}).count(),0);
  await page.evaluate(valid=>{data.endurance.active=structuredClone(valid);Object.assign(data.endurance.active,{complete:true,goal_reached:data.today,schedule:[]});render()},valid);
  assert.equal(await page.getByRole('button',{name:'Next goal',exact:true}).count(),1);assert.match(await page.locator('.endurance-stage').innerText(),/Complete/);
  assert.deepEqual(errors,[]);console.log(engine.name(),theme,': route, choices, recorded growth, widths, overlays, calendar and paused/completed states passed');
 }catch(e){await page.screenshot({path:'/tmp/sunday-program-failure.png'});throw e}finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
