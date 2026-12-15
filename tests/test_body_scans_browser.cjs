const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');

(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try {
   for(const theme of ['sunday','evil-winter']){
    const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true});
    const errors=[];
    page.on('pageerror',err=>errors.push(err.message));
    await page.goto('http://127.0.0.1:18851/__test/start?body=1&theme='+theme);
    await page.getByRole('button',{name:'Stats',exact:true}).click();
    await page.getByRole('button',{name:'Body',exact:true}).click();
    const charts=page.locator('.body-measurements .scan-chart');
    assert.equal(await charts.count(),4);
    const first=await charts.nth(0).boundingBox(),second=await charts.nth(1).boundingBox();
    assert.equal(first.y,second.y);
    assert.ok(first.height<149,'Charts should stay compact on a phone');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    const shot='/tmp/sunday-body-'+engine.name()+'-'+theme;
    await page.screenshot({path:shot+'.png'});
    const edit=page.getByRole('button',{name:'Edit charts',exact:true});
    const picker=page.locator('#modal .scan-editor');
    const done=page.getByRole('button',{name:'Done',exact:true});
    const check=name=>picker.getByRole('checkbox',{name,exact:true});
    const titles=()=>charts.locator('h2').allTextContents();
    const defaults=await titles();
    await edit.click();
    const sections=picker.getByRole('table',{name:'Sections'});
    assert.deepEqual(await sections.locator('thead th').allTextContents(),['Sections','Lean mass','Fat mass','Body fat %']);
    for(const section of ['Torso','Left arm','Right arm','Left leg','Right leg']){
     for(const metric of ['lean mass','fat mass','body fat %']){
      assert.equal(await check(section+' '+metric).count(),1);
     }
    }
    assert.equal(await picker.getByRole('checkbox').count(),19);
    assert.equal(await check('Left arm lean mass').isChecked(),false);
    assert.ok((await picker.boundingBox()).height<510,'The basic chart picker fits in a small overlay');
    assert.ok(await picker.locator('.scan-editor-options').evaluate(el=>el.scrollHeight<=el.clientHeight+1&&el.scrollWidth<=el.clientWidth+1));
    await check('Left arm lean mass').check();await check('Right leg lean mass').check();
    await page.screenshot({path:shot+'-picker.png'});
    await done.click();
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    assert.equal(await page.locator('[data-body-chart-view]').count(),0);
    await edit.click();
    for(const key of ['Torso lean mass','Torso fat mass','Torso body fat %','Right arm body fat %','Left leg fat mass']){
     await check(key).check();
    }
    await done.click();
    assert.deepEqual((await titles()).slice(-5),['Torso lean mass','Torso fat mass','Torso body fat %','Right arm body fat %','Left leg fat mass']);
    const readings=()=>charts.locator('output span:first-child').allTextContents();
    assert.deepEqual((await readings()).slice(-5),['53.25 lb','13.75 lb','20%','15%','0 lb']);
    await page.reload();
    await page.getByRole('button',{name:'Body',exact:true}).click();
    assert.deepEqual((await readings()).slice(-5),['53.25 lb','13.75 lb','20%','15%','0 lb']);
    await page.evaluate(()=>{data.settings.unit_system='metric';render()});
    assert.deepEqual((await readings()).slice(-5),['24.15 kg','6.24 kg','20%','15%','0 kg']);
    await page.evaluate(()=>{data.settings.unit_system='imperial';render()});
    await edit.click();
    for(const key of ['Torso lean mass','Torso fat mass','Torso body fat %','Right arm body fat %','Left leg fat mass']){
     assert.equal(await check(key).isChecked(),true);
     await check(key).uncheck();
    }
    await done.click();
    await page.evaluate(()=>{window.originalScanAccount=data.account;data.account={...data.account,id:'second-display-fixture'};render()});
    assert.deepEqual(await titles(),defaults);
    await edit.click();
    for (const field of await sections.getByRole('checkbox').all()) await field.check();
    await done.click();
    assert.deepEqual((await readings()).slice(defaults.length),[
     '53.25 lb','13.75 lb','20%', '7 lb','2 lb','20%', '7.5 lb','1.5 lb','15%',
     '15.7 lb','0 lb','0%', '18.19 lb','4.41 lb','18.3%'
    ]);
    await page.evaluate(()=>{data.account=window.originalScanAccount;render()});
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    await edit.click();await check('Right leg lean mass').uncheck();await page.keyboard.press('Escape');
    await edit.click();assert.equal(await check('Right leg lean mass').isChecked(),true);
    await check('Right arm lean mass').check();
    const box=await picker.boundingBox();await page.touchscreen.tap(4,Math.max(8,box.y-8));
    await picker.waitFor({state:'hidden'});
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    await page.reload();
    await page.getByRole('button',{name:'Stats',exact:true}).click();
    await page.getByRole('button',{name:'Body',exact:true}).click();
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    await edit.click();await check('Left arm lean mass').uncheck();await check('Left leg lean mass').check();
    await picker.locator('summary').click();
    const group=picker.getByRole('combobox',{name:'Measurement group'});
    await group.selectOption('rmr');await check('Report estimate').check();
    await group.selectOption('head');await check('Bone density').check();
    await done.click();
    assert.match((await titles()).join(' '),/Left leg lean mass/);
    assert.match(await charts.allTextContents().then(lines=>lines.join(' ')),/1,525 cal\/day/);
    assert.match(await charts.allTextContents().then(lines=>lines.join(' ')),/15.7 lb/);
    await page.evaluate(()=>{data.settings.unit_system='metric';render()});
    assert.match(await charts.allTextContents().then(lines=>lines.join(' ')),/7.12 kg/);
    await page.locator('.body-regions > summary').click();
    const compare=page.getByRole('combobox',{name:'Section measurement',exact:true});
    await compare.selectOption({label:'Body fat %'});
    assert.match(await page.locator('.body-regions li').filter({hasText:'Left leg'}).innerText(),/0%/);
    assert.match(await page.locator('.body-regions li').filter({hasText:'Right leg'}).innerText(),/18.3%/);
    await page.locator('[data-scan-region=trunk]').click();
    assert.equal(await page.locator('#modal-title').innerText(),'Torso');
    assert.match(await page.locator('.scan-preview output').innerText(),/20%/);
    await page.getByRole('button',{name:'Close',exact:true}).click();
    const widths=await page.locator('.body-regions li svg rect:last-child').evaluateAll(bars=>bars.map(b=>b.getBoundingClientRect().width));
    assert.ok(widths.includes(0) && Math.max(...widths)>100);
    await page.getByRole('button',{name:/Scan records/}).click();
    const scan=page.locator('.body-scan').first();
    await scan.locator(':scope > summary').click();
    const report=scan.getByRole('button',{name:/Original report/});
    await report.click();
    const img=page.locator('.report-page-image img');
    await page.waitForFunction(()=>document.querySelector('.report-page-image img')?.naturalWidth>0);
    await page.getByRole('button',{name:'Next page'}).click();
    await page.waitForFunction(()=>document.querySelector('.report-page-image img')?.src.endsWith('page=2')&&document.querySelector('.report-page-image img').naturalWidth>0);
    await page.getByRole('button',{name:'Zoom in'}).click();
    assert.equal(await page.getByRole('button',{name:'Zoom out'}).getAttribute('aria-pressed'),'true');
    await page.getByRole('button',{name:'Previous page'}).click();
    const src=await img.getAttribute('src');
    await page.getByRole('button',{name:'Close',exact:true}).click();
    assert.equal(await report.isVisible(),true);
    await scan.locator('summary').filter({hasText:'Scan information'}).click();
    await scan.getByText('Patient intake',{exact:true}).first().click();
    assert.match(await scan.innerText(),/Height cm/);
    const older=page.locator('.body-scan').last();
    await older.locator('summary').click();
    await older.getByText('Earlier summary',{exact:true}).waitFor();
    await page.evaluate(()=>{
     data.scans=data.scans.filter(s=>s.dxa);comparisonMetric='lean_mass_lb';render();
     document.querySelector('.main').scrollTop=0;
    });
    assert.ok(await page.locator('.body-measurements > .body-trends + .body-regions').count());
    await page.screenshot({path:shot+'-single.png'});
    await page.locator('.body-regions > summary').click();
    await page.locator('[data-scan-region=left_leg]').click();
    assert.match(await page.locator('.scan-preview output').innerText(),/7.12 kg/);
    await page.getByRole('button',{name:'Close',exact:true}).click();
    const other=await browser.newPage();
    assert.equal((await other.request.get('http://127.0.0.1:18851'+src)).status(),401);
    await other.goto('http://127.0.0.1:18851/__test/start');
    assert.equal((await other.request.get('http://127.0.0.1:18851'+src)).status(),404);
    await page.evaluate(()=>{
     data.settings.unit_system='imperial';
     const sample=(day,regs)=>({id:day,day,dxa:{mcp:{composition:regs}}});
     const arm=lean=>({lean_mass:{lb:lean}});
     data.scans=[sample('2026-08-01',{l_arm:arm(5),r_arm:arm(6)}),
                 sample('2026-09-01',{r_arm:arm(7)}),
                 sample('2026-09-15',{l_leg:{fat_mass:{lb:4}}}),
                 sample('2026-10-01',{l_arm:arm(8),r_arm:arm(8)})];render();
    });
    await edit.click();await check('Left arm lean mass').check();await check('Right arm lean mass').check();
    await done.click();
    const [left,right]=await charts.locator('svg').evaluateAll(svgs=>svgs.map(svg=>({
     points:JSON.parse(svg.dataset.points),lines:svg.querySelectorAll('polyline').length
    })));
    assert.equal(left.lines,2);assert.equal(right.lines,2);
    assert.deepEqual(left.points.map(p=>p.x),[right.points[0].x,right.points[2].x]);
    assert.equal(left.points[1].y,right.points[2].y);
    await charts.first().locator('svg').press('Home');
    assert.deepEqual(await charts.locator('output span:first-child').allTextContents(),['5 lb','8 lb']);
    await page.evaluate(()=>{
     data.scans=[
      {day:'2026-04-01',dxa:{api:{composition:{regions:{trunk:{lean_mass_kg:20,fat_mass_kg:4,region_fat_pct:16}}}}}},
      {day:'2026-05-01',dxa:{mcp:{composition:{l_arm:{lean_mass:{lb:7}}}}}},
      {day:'2026-06-01',dxa:{mcp:{composition:{torso:{lean_mass:{lb:45},region_fat_pct:15}}}}}
     ];
     localStorage.setItem(scanChartPreferenceKey(),JSON.stringify(['total/lean_mass_lb','trunk/fat_mass_lb','trunk/body_fat_fraction','torso/lean_mass_lb']));
     render();
    });
    assert.deepEqual(await titles(),['Torso fat mass','Torso body fat %','Torso lean mass']);
    assert.deepEqual(await readings(),['8.82 lb','15%','45 lb']);
    assert.equal(await charts.nth(1).locator('polyline').count(),2,'Missing torso readings break the series');
    await edit.click();
    assert.equal(await check('Left arm fat mass').count(),0);
    assert.equal(await check('Torso body fat %').isChecked(),true);
    await done.click();
    await page.evaluate(()=>{data.scans=[{id:'legacy',day:'2026-08-01',lean_mass_lb:122}];render()});
    await edit.click();assert.equal(await check('Left arm lean mass').count(),0);await done.click();
    assert.match(await charts.first().innerText(),/122 lb/);
    await page.evaluate(()=>{data.account={...data.account,id:'fresh-fixture'};render()});
    await edit.click();assert.equal(await check('Lean mass').isChecked(),true);await done.click();
    assert.deepEqual(await titles(),['Lean mass']);
    assert.deepEqual(errors,[]);
    await other.close();await page.close();
    console.log(engine.name(),theme,'main chart selection, cancellation, persistence, regional history and report access passed');
   }
  }finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
