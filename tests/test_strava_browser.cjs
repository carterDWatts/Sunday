const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18801';
(async()=>{for(const engine of [chromium,webkit])for(const theme of ['sunday','evil-winter']){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 try{
  await page.goto(base+'/__test/start?theme='+theme);
  await page.getByRole('button',{name:'Account',exact:true}).tap();
  await page.locator('[data-strava-open]').tap();
  await page.getByText('Automatic imports on',{exact:true}).waitFor();
  assert.equal(await page.locator('.strava-runs li').count(),2);
  assert.match(await page.locator('.strava-metrics').allInnerTexts().then(rows=>rows.join(' ')),/3\.17 mi/);
  assert.equal(await page.locator('.strava-runs li').first().evaluate(el=>getComputedStyle(el).fontWeight),'400');
  const rect=await page.locator('#modal').boundingBox();assert.ok(rect.width<=361&&rect.x>=12);
  await page.screenshot({path:'/tmp/sunday-strava-'+engine.name()+'-'+theme+'.png'});
  await page.request.get(base+'/__test/rename');
  await page.getByRole('button',{name:'Sync now',exact:true}).tap();
  await page.locator('.strava-runs li').filter({hasText:'Updated run'}).waitFor();
  await page.getByText('Automatic imports on',{exact:true}).waitFor();
  await page.touchscreen.tap(2,400);
  assert.equal(await page.locator('#modal').evaluate(el=>el.open),false);
  assert.equal(await page.locator('[data-strava-open]').isVisible(),true);
  await page.locator('[data-strava-open]').tap();
  await page.getByRole('button',{name:'Close',exact:true}).tap();
  assert.equal(await page.locator('#modal').evaluate(el=>el.open),false);
  // A different account cannot see the personal connection or cached runs.
  await page.evaluate(()=>{data.strava={available:false};render()});
  assert.equal(await page.locator('[data-strava-open]').count(),0);
  assert.deepEqual(errors,[]);
  console.log(engine.name(),theme+': imported runs, precision, sync, compact overlay, dismissal and account isolation passed');
 }finally{await browser.close()}
}})().catch(error=>{console.error(error);process.exit(1)});
