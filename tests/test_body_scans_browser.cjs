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
    const shot='/tmp/sunday56-body-'+engine.name()+'-'+theme;
    await page.screenshot({path:shot+'.png'});
    const edit=page.getByRole('button',{name:'Edit charts',exact:true});
    const picker=page.locator('#modal .scan-editor');
    const done=page.getByRole('button',{name:'Done',exact:true});
    const check=name=>picker.getByRole('checkbox',{name,exact:true});
    const titles=()=>charts.locator('h2').allTextContents();
    const defaults=await titles();
    await edit.click();
    assert.equal(await picker.getByRole('checkbox').count(),8);
    assert.equal(await check('Left arm').isChecked(),false);
    assert.ok((await picker.boundingBox()).height<360,'The basic chart picker fits in a small overlay');
    await check('Left arm').check();await check('Right leg').check();
    await page.screenshot({path:shot+'-picker.png'});
    await done.click();
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    assert.equal(await page.locator('[data-body-chart-view]').count(),0);
    await page.evaluate(()=>{window.originalScanAccount=data.account;data.account={...data.account,id:'second-display-fixture'};render()});
    assert.deepEqual(await titles(),defaults);
    await page.evaluate(()=>{data.account=window.originalScanAccount;render()});
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    await edit.click();await check('Right leg').uncheck();await page.keyboard.press('Escape');
    await edit.click();assert.equal(await check('Right leg').isChecked(),true);
    await check('Right arm').check();
    const box=await picker.boundingBox();await page.touchscreen.tap(4,Math.max(8,box.y-8));
    await picker.waitFor({state:'hidden'});
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    await page.reload();
    await page.getByRole('button',{name:'Stats',exact:true}).click();
    await page.getByRole('button',{name:'Body',exact:true}).click();
    assert.deepEqual(await titles(),[...defaults,'Left arm lean mass','Right leg lean mass']);
    await edit.click();await check('Left arm').uncheck();await check('Left leg').check();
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
    const compare=page.getByRole('combobox',{name:'Regional measurement',exact:true});
    await compare.selectOption('body_fat_fraction');
    assert.match(await page.locator('.body-regions li').filter({hasText:'Left leg'}).innerText(),/0%/);
    assert.match(await page.locator('.body-regions li').filter({hasText:'Right leg'}).innerText(),/18.3%/);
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
    await edit.click();await check('Left arm').check();await check('Right arm').check();
    await done.click();
    const [left,right]=await charts.locator('svg').evaluateAll(svgs=>svgs.map(svg=>({
     points:JSON.parse(svg.dataset.points),lines:svg.querySelectorAll('polyline').length
    })));
    assert.equal(left.lines,2);assert.equal(right.lines,2);
    assert.deepEqual(left.points.map(p=>p.x),[right.points[0].x,right.points[2].x]);
    assert.equal(left.points[1].y,right.points[2].y);
    await charts.first().locator('svg').press('Home');
    assert.deepEqual(await charts.locator('output span:first-child').allTextContents(),['5 lb','8 lb']);
    await page.evaluate(()=>{data.scans=[{id:'legacy',day:'2026-08-01',lean_mass_lb:122}];render()});
    await edit.click();assert.equal(await check('Left arm').count(),0);await done.click();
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
