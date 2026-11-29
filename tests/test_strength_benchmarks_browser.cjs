const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();
 try{for(const theme of ['sunday','evil-winter']){
  const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:18767/__test/start?theme=${theme}&strength=1`);
  await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
  await page.evaluate(()=>{statsTab='strength';navigate('stats')});
  assert.equal(await page.locator('[data-strength-info]').count(),3);
  assert.equal(await page.locator('.strength-card').count(),6);
  for(const name of ['Iso-Lateral Bench Press (Machine)','Incline Bench Press (Barbell)','Lateral Raise (Cable)'])assert.equal(await page.getByRole('button',{name:'Strength comparison for '+name,exact:true}).count(),0);
  const info=page.getByRole('button',{name:'Strength comparison for Bench Press (Barbell)',exact:true}),dialog=page.locator('#strength-benchmark-dialog');
  await info.tap();assert.equal(await dialog.locator('.benchmark-result').innerText(),'');
  assert.equal(await dialog.locator('.benchmark-dial').count(),0);
  await dialog.locator('[name=benchmark-sex]').selectOption('M');await dialog.locator('[name=benchmark-age]').selectOption('18-39');
  assert.equal(await dialog.locator('.benchmark-standing strong').innerText(),'Intermediate');
  assert.ok((await dialog.innerText()).includes('264.55 lb estimated 1RM'));
  assert.equal(await dialog.locator('.benchmark-thresholds div').count(),5);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.screenshot({path:`/tmp/sunday-strength-dial-${engine.name()}-${theme}.png`});
  await dialog.locator('[name=benchmark-weight]').fill('999');assert.equal(await dialog.locator('.benchmark-dial').count(),0);assert.ok((await dialog.innerText()).includes('Insufficient data'));
  await dialog.locator('[name=benchmark-weight]').fill('150');assert.equal(await dialog.locator('.benchmark-dial').count(),1);
  await dialog.locator('summary').tap();assert.ok((await dialog.innerText()).includes('Height is not recorded'));assert.equal(await dialog.locator('a').getAttribute('href'),'https://openpowerlifting.gitlab.io/opl-csv/');
  await page.getByRole('button',{name:'Close strength comparison'}).tap();
  // Selected history points use their own estimated max, not the latest or all-time best.
  await page.evaluate(()=>{const svg=[...document.querySelectorAll('.strength-card')].find(c=>c.querySelector('h3').textContent==='Bench Press (Barbell)').querySelector('svg.interactive-strength');inspectStrength(svg,0,0)});
  await info.tap();assert.ok((await dialog.innerText()).includes('238.1 lb estimated 1RM'));
  await page.keyboard.press('Escape');assert.equal(await dialog.evaluate(d=>d.open),false);
  await page.evaluate(()=>{data.settings.unit_system='metric';render()});await info.tap();
  assert.equal(await dialog.locator('[name=benchmark-weight]').inputValue(),'68.039');assert.ok((await dialog.innerText()).includes('120 kg estimated 1RM'));
  await page.touchscreen.tap(5,5);assert.equal(await dialog.evaluate(d=>d.open),false);
  await page.context().setOffline(true);await info.tap();assert.equal(await dialog.locator('.benchmark-dial').count(),1);await page.getByRole('button',{name:'Close strength comparison'}).tap();
  assert.equal(await page.evaluate(()=>view),'stats');
  // Preferences are account-scoped and a missing weigh-in does not fabricate a rank.
  await page.evaluate(()=>{data.account={id:'different-fixture'};data.daily=[];data.scans=[];render()});await info.tap();
  assert.equal(await dialog.locator('[name=benchmark-sex]').inputValue(),'');assert.equal(await dialog.locator('[name=benchmark-weight]').inputValue(),'');
  assert.equal(await dialog.locator('.benchmark-dial').count(),0);
  assert.deepEqual(errors,[]);await page.close();
 }}finally{await browser.close()}
 console.log(engine.name()+': supported-only icons, dial, history selection, units, missing data, account isolation, dismissals and themes passed');
}})().catch(e=>{console.error(e);process.exit(1)});
