const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();
 for(const theme of ['sunday','evil-winter']){
  const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:18767/__test/start?timed=1&sunday=1&volume=1&theme=${theme}`);
  await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
  for(let pass=0;pass<2;pass++){
   await page.getByRole('button',{name:'Train',exact:true}).click();await page.locator('.program-current').click();
   await page.locator('.program-volume > summary').click();
   const volume=page.locator('.program-volume');
   assert.equal(await volume.locator('dd').first().innerText(),'4 / 3');
   assert.ok((await volume.innerText()).includes('Chest'));
   assert.ok(!(await volume.innerText()).includes('without set logs'));
   if(pass===0){await page.screenshot({path:`/tmp/sunday-program-volume-${engine.name()}-${theme}.png`});await page.reload();await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);}
  }
  assert.deepEqual(errors,[]);await page.close();
 }
 await browser.close();console.log(engine.name()+': imported sets, warm-up exclusion, both themes and reload passed');
}})().catch(e=>{console.error(e);process.exit(1)});
