const {webkit}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await webkit.launch();
 try{
  for(const theme of ['sunday','evil-winter']){
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
   const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:18767/__test/start?theme='+theme);
   await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
   for(const units of ['imperial','metric']){
    const result=await page.evaluate(units=>{
     data.settings.unit_system=units;
     const samples={lean_mass_lb:[120,121],total_mass_lb:[151,152],fat_mass_lb:[25,26],body_fat_fraction:[19,20],bone_mass_lb:[5,5.1],visceral_fat_lb:[.3,.4]};
     const ranges=Object.entries(samples).flatMap(([key,vals])=>[vals,[vals[0]],[0],[0,1000]].map(raw=>{
      const values=raw.map(v=>key==='body_fat_fraction'?v:weightValue(v));return {key,values,...scanChartScale(values,key)};
     }));
     data.scans=[{day:'2026-11-01',lean_mass_lb:120,body_fat_fraction:.19},{day:'2026-11-19',lean_mass_lb:121,body_fat_fraction:.20}];
     statsTab='body';navigate('stats');
     const svg=document.querySelector('.scan-chart svg');
     const color=getComputedStyle(svg.querySelector('polyline')).stroke;
     const overflow=document.documentElement.scrollWidth>innerWidth;
     const probe=document.createElement('div');probe.innerHTML=strengthChart({name:'Bench press',points:[{day:'2026-11-01',value:120,weight:100,reps:6},{day:'2026-11-19',value:125,weight:105,reps:6}]});document.body.append(probe);
     inspectStrength(probe.querySelector('svg'),0,1);
     const selectedColor=getComputedStyle(probe.querySelectorAll('circle')[1]).fill;probe.remove();
     return {ranges,color,selectedColor,overflow};
    },units);
    for(const scale of result.ranges){
     assert.ok(scale.min>=0);assert.ok(scale.max>scale.min);assert.ok(scale.min<=Math.min(...scale.values));assert.ok(scale.max>=Math.max(...scale.values));
     const minimum={lean_mass_lb:20,total_mass_lb:20,fat_mass_lb:10,body_fat_fraction:10,bone_mass_lb:5,visceral_fat_lb:5}[scale.key]/(units==='metric'&&scale.key!=='body_fat_fraction'?2.2046226218488:1);
     assert.ok(scale.max-scale.min>=minimum-1e-8,JSON.stringify(scale));
    }
    assert.equal(result.overflow,false);
    assert.equal(result.color,theme==='sunday'?'rgb(240, 200, 75)':'rgb(179, 224, 241)');
    assert.equal(result.selectedColor,result.color);
    await page.screenshot({path:`/tmp/charts-${theme}-${units}.png`,fullPage:true});
   }
   assert.deepEqual(errors,[]);await page.close();console.log(theme+': ranges, units, colors and selected points passed');
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
