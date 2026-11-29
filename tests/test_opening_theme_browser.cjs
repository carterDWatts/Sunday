const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch();try{
  for(const theme of ['sunday','evil-winter']){
   const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:18767/__test/start?theme='+theme);await page.waitForSelector('#chat-message');
   assert.equal(await page.evaluate(()=>localStorage.getItem('sunday-theme')),theme);
   let release;const blocked=new Promise(r=>release=r);
   await page.route('**/api/state',async route=>{await blocked;await route.continue()});
   await page.reload({waitUntil:'domcontentloaded'});
   await page.waitForSelector('.loading .sunny');
   assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
   assert.equal(await page.locator('.loading .sunny-moon').count(),theme==='evil-winter'?1:0);
   assert.equal(await page.locator('.loading img').count(),0);
   assert.equal(await page.evaluate(()=>getComputedStyle(document.body).backgroundColor==='rgba(0, 0, 0, 0)'?getComputedStyle(document.documentElement).backgroundColor:getComputedStyle(document.body).backgroundColor),theme==='evil-winter'?'rgb(8, 14, 20)':'rgb(255, 255, 255)');
   assert.equal(await page.locator('meta[name=theme-color]').getAttribute('content'),theme==='evil-winter'?'#080e14':'#ffffff');
   if(theme==='evil-winter'){
    assert.equal(await page.locator('.moon-star').count(),1);
    assert.match(await page.locator('.moon-silhouette').getAttribute('d'),/^M31 2C/);
    assert.equal(await page.locator('.moon-face').getAttribute('transform'),'translate(-2 -9.6) rotate(-5 15 34)');
   }
   await page.screenshot({path:`/tmp/opening-${theme}-${engine.name()}.png`});release();
   await page.waitForSelector('#chat-message');assert.deepEqual(errors,[]);
   await page.close();console.log(engine.name(),theme,'saved theme and shared character shown before account response');
  }
 }finally{await browser.close()}
}})().catch(e=>{console.error(e);process.exit(1)});
