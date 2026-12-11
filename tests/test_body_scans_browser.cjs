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
    const charts=page.locator('.scan-chart');
    assert.ok(await charts.count()>=8);
    const first=await charts.nth(0).boundingBox(),second=await charts.nth(1).boundingBox();
    assert.equal(first.y,second.y);
    assert.ok(first.height<149,'Charts should stay compact on a phone');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    const shot='/tmp/sunday54-body-'+engine.name()+'-'+theme;
    await page.screenshot({path:shot+'.png'});
    const limbsButton=page.getByRole('button',{name:'Limbs',exact:true});
    await limbsButton.click();
    const limbCharts=page.locator('.limb-trends .scan-chart');
    const limbMetric=page.getByRole('combobox',{name:'Limb measurement'});
    assert.deepEqual(await limbCharts.locator('h2').allTextContents(),['Left arm','Right arm','Left leg','Right leg']);
    const values=()=>limbCharts.locator('output span:first-child').allTextContents();
    await limbMetric.selectOption('total_mass_lb');
    assert.deepEqual((await values()).slice(0,3),['10 lb','10 lb','17 lb']);
    await limbMetric.selectOption('fat_mass_lb');
    assert.deepEqual((await values()).slice(0,3),['2 lb','1.5 lb','0 lb']);
    await limbMetric.selectOption('body_fat_fraction');
    assert.deepEqual(await values(),['20%','15%','0%','18.3%']);
    await page.screenshot({path:'/tmp/sunday-limbs-'+engine.name()+'-'+theme+'.png'});
    await limbMetric.selectOption('lean_mass_fraction');
    assert.deepEqual((await values()).slice(0,2),['70%','75%']);
    await limbMetric.selectOption('tissue_fat_pct');
    assert.deepEqual(await values(),['22.2%']);
    await page.evaluate(()=>{data.settings.unit_system='metric';render()});
    await limbMetric.selectOption('total_mass_lb');
    assert.deepEqual((await values()).slice(0,2),['4.54 kg','4.54 kg']);
    await page.evaluate(()=>{data.settings.unit_system='imperial';render()});
    await page.getByRole('button',{name:'Overview',exact:true}).click();
    const group=page.getByRole('combobox',{name:'Chart region or measurement group'});
    await group.selectOption('left_leg');
    assert.match(await charts.allTextContents().then(lines=>lines.join(' ')),/15.7 lb/);
    await page.evaluate(()=>{data.settings.unit_system='metric';render()});
    assert.match(await charts.allTextContents().then(lines=>lines.join(' ')),/7.12 kg/);
    await group.selectOption('rmr');
    assert.equal(await charts.count(),3);
    assert.match(await charts.allTextContents().then(lines=>lines.join(' ')),/1,525 cal\/day/);
    await group.selectOption('head');assert.equal(await charts.count(),1);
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
     data.scans=data.scans.filter(s=>s.dxa);scanGroup='total';comparisonMetric='lean_mass_lb';render();
     document.querySelector('.main').scrollTop=0;
    });
    assert.ok(await page.locator('.body-measurements > .body-regions + .body-trends').count());
    await page.screenshot({path:shot+'-single.png'});
    await page.locator('[data-scan-region=left_leg]').click();
    assert.equal(await group.inputValue(),'left_leg');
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
    await limbsButton.click();
    await limbMetric.selectOption('lean_mass_lb');
    const [left,right]=await limbCharts.locator('svg').evaluateAll(svgs=>svgs.map(svg=>({
     points:JSON.parse(svg.dataset.points),lines:svg.querySelectorAll('polyline').length
    })));
    assert.equal(left.lines,2);assert.equal(right.lines,2);
    assert.deepEqual(left.points.map(p=>p.x),[right.points[0].x,right.points[2].x]);
    assert.equal(left.points[1].y,right.points[2].y);
    await limbCharts.first().locator('svg').press('Home');
    assert.deepEqual(await values(),['5 lb','8 lb']);
    await page.evaluate(()=>{data.scans=[{id:'legacy',day:'2026-08-01',lean_mass_lb:122}];render()});
    assert.equal(await limbsButton.count(),0);
    assert.match(await charts.first().innerText(),/122 lb/);
    assert.deepEqual(errors,[]);
    await other.close();await page.close();
    console.log(engine.name(),theme,'limb mass and percentage trends, paired axes, missing data, scan reports and account isolation passed');
   }
  }finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
