const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.SUNDAY_TEST_ORIGIN||'http://127.0.0.1:18799';
(async()=>{
 for(const engine of [chromium,webkit]){
  const browser=await engine.launch();
  try{
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
   const errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
   const fixture='sql-review-'+engine.name()+'-'+Date.now();
   await page.goto(base+'/__test/start?theme='+(engine===webkit?'evil-winter':'sunday')+'&test='+fixture);
   const tap=name=>page.getByRole('button',{name,exact:true}).tap();
   await page.locator('#chat-message').fill('Fix my split');
   await tap('Send message');
   await tap('Review 1 change');
   const modal=page.locator('#modal[open]');
   await modal.locator('.account-change').waitFor();
   assert.match(await modal.textContent(),/Seconds42 → 40/);
   assert.equal(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
   await page.touchscreen.tap(15,30);
   await modal.waitFor({state:'hidden'});
   await tap('Review 1 change');
   await tap('Apply changes');
   await tap('Undo changes');
   await modal.locator('.account-change').waitFor();
   assert.match(await modal.textContent(),/Seconds40 → 42/);
   await modal.getByRole('button',{name:'Undo changes',exact:true}).tap();
   await page.getByText('Undone',{exact:true}).waitFor();
   await page.reload();
   await page.getByText('Undone',{exact:true}).waitFor();
   assert.deepEqual(errors,[]);
   console.log(engine.name()+': change preview, dismiss, apply, undo and reload passed');
  }finally{await browser.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
