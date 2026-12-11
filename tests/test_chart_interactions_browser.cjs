const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
async function select(page,chart,index){
 const target=await chart.evaluate((svg,index)=>{const p=JSON.parse(svg.dataset.points)[index],r=svg.getBoundingClientRect();return {x:r.x+p.x/svg.viewBox.baseVal.width*r.width,y:r.y+svg.viewBox.baseVal.height/2/svg.viewBox.baseVal.height*r.height}},index);
 await page.touchscreen.tap(target.x,target.y);
 assert.equal(await chart.getAttribute('data-selected'),String(index));
 assert.equal(await chart.evaluate(svg=>getComputedStyle(svg).outlineStyle),'none','Touch selection has no blue focus box');
}
(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try{for(const theme of ['sunday','evil-winter']){
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:18767/__test/start?theme='+theme);
   await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
   for(const units of ['imperial','metric']){
    await page.evaluate(units=>{
     data.settings.unit_system=units;
     data.scans=['2026-11-01','2026-11-10','2026-11-19'].map((day,i)=>({day,lean_mass_lb:120+i,total_mass_lb:150+i,fat_mass_lb:25+i,body_fat_fraction:.19+i*.01,bone_mass_lb:5+i*.1,visceral_fat_lb:.3+i*.1}));
     localStorage.setItem(scanChartPreferenceKey(),JSON.stringify(scanMetrics.map(m=>'total/'+m[0])));statsTab='body';navigate('stats');
    },units);
    for(let i=0;i<6;i++){
     const chart=page.locator('svg[data-chart=scan]').nth(i);
     await chart.scrollIntoViewIfNeeded();
     const before=await page.locator('.scan-readout').allTextContents();
     await select(page,chart,0);
     const after=await page.locator('.scan-readout').allTextContents();
     assert.match(after[i],/Sun, Nov 1, 2026/);
     for(let j=0;j<6;j++)if(i!==j)assert.equal(before[j],after[j]);
     assert.equal(await chart.locator('circle').first().getAttribute('r'),'6');
     await select(page,chart,2);assert.match((await page.locator('.scan-readout').allTextContents())[i],/Thu, Nov 19, 2026/);
     await chart.focus();await page.keyboard.press('Home');assert.equal(await chart.getAttribute('data-selected'),'0');
     await page.keyboard.press('ArrowRight');assert.equal(await chart.getAttribute('data-selected'),'1');
     await page.keyboard.press('End');await page.keyboard.press('ArrowRight');assert.equal(await chart.getAttribute('data-selected'),'2');
     // Horizontal scrubbing uses the same delegated pointer handlers.
     const r=await chart.boundingBox();await page.mouse.move(r.x+20,r.y+r.height/2);await page.mouse.down();await page.mouse.move(r.x+r.width-5,r.y+r.height/2,{steps:4});await page.mouse.up();
     assert.equal(await chart.getAttribute('data-selected'),'2');
    }
   }
   // Existing weight and progress charts continue through the same interaction entry point.
   await page.evaluate(()=>{
    document.querySelector('main').innerHTML=strengthChart({name:'Test press',points:[{day:'2026-11-01',value:120,weight:100,reps:6},{day:'2026-11-19',value:125,weight:105,reps:6}]})+lifetimeView([{start:'2026-11-01',weight:150,calories:2000,protein:120,logged:true},{start:'2026-11-19',weight:151,calories:2100,protein:130,logged:true}]);
   });
   for(const type of ['strength','progress']){
    const chart=page.locator(`svg[data-chart=${type}]`);await chart.scrollIntoViewIfNeeded();await select(page,chart,0);await select(page,chart,1);
    await chart.focus();await page.keyboard.press('Home');assert.equal(await chart.getAttribute('data-selected'),'0');
   }
   await page.evaluate(()=>{data.scans=[{day:'2026-11-19',lean_mass_lb:120}];document.querySelector('main').innerHTML=scanMetricChart(scanMetrics[0])+scanMetricChart(scanMetrics[3])});
   const single=page.locator('svg[data-chart=scan]');await single.scrollIntoViewIfNeeded();await select(page,single,0);await single.focus();await page.keyboard.press('ArrowRight');assert.equal(await single.getAttribute('data-selected'),'0');
   assert.match(await page.locator('.scan-chart').last().innerText(),/No measurements yet/);
   assert.deepEqual(errors,[]);console.log(engine.name(),theme,'tap, drag, keyboard, isolated readouts, units, single/empty passed');await page.close();
  }}finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
