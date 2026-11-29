const {webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{const browser=await webkit.launch();try{
 const page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>window.setInterval=()=>0);
 await page.goto('http://127.0.0.1:18767/__test/start?theme=evil-winter');await page.waitForSelector('#chat-message');
 for(const theme of ['evil-winter','sunday']){
  await page.evaluate(theme=>{data.settings.theme=theme;chatState={enabled:true,turns:[{id:'motion',seq:1,user:'Hello',status:'pending'}]};render()},theme);
  await page.waitForFunction(()=>sunnyLife.visible);
  assert.equal(await page.locator('.sunny-footer .sunny').count(),1);
  const thinking=await page.locator('.sunny-body').evaluate(e=>getComputedStyle(e).animationName);
  assert.equal(thinking,theme==='evil-winter'?'moon-drift':'sunny-ponder');
  await page.evaluate(()=>{playSunnyIdle();if(sunnyGestureClasses.some(c=>sunnyLife.node.classList.contains(c)))throw Error('Idle gesture during thinking');chatState.turns[0]={...chatState.turns[0],status:'complete',assistant:'Ready.'};render()});
  assert.equal(await page.locator('.sunny-arriving').count(),1);
  await page.locator('.sunny-body').evaluate(e=>e.dispatchEvent(new AnimationEvent('animationend',{bubbles:true})));
  assert.equal(await page.locator('.sunny-arriving').count(),1,'Child animation does not cancel reply cleanup');
  await page.waitForFunction(()=>!document.querySelector('.sunny-arriving'));
  await page.waitForFunction(()=>sunnyLife.visible);
  const names=theme==='evil-winter'?['moon-nod','moon-side-eye','moon-doze']:['sunny-wave','sunny-adjust'];
  await page.evaluate(()=>{stopSunnyMotion();sunnyLife.idleMove=0});
  for(const name of names){
   await page.evaluate(()=>playSunnyIdle());assert.equal(await page.locator('.sunny.'+name).count(),1);
   assert.notEqual(await page.locator('.sunny-body').evaluate(e=>getComputedStyle(e).animationName),'none');
   if(theme==='evil-winter')assert.notEqual(await page.locator('.moon-star').evaluate(e=>getComputedStyle(e).animationName),'moon-companion-bob');
   await page.screenshot({path:'/tmp/character-'+name+'.png'});
   await page.evaluate(()=>sunnyActivity());assert.equal(await page.locator('.sunny.'+name).count(),0);
  }
  await page.evaluate(()=>nudgeSunny(100));await page.waitForFunction(()=>sunnyLife.animation!==null);
  assert.equal(await page.evaluate(()=>sunnyLife.animation.effect.getTiming().duration),theme==='evil-winter'?900:700);
  await page.waitForFunction(()=>!document.querySelector('.sunny[data-motion]'));
  const geometry=theme==='evil-winter'?await page.evaluate(()=>['.moon-pose','.moon-face','.moon-companion-placement'].map(s=>{const m=document.querySelector(s).getCTM();return [m.a,m.b,m.c,m.d,m.e,m.f]})):null;
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.evaluate(()=>{playSunnyIdle();nudgeSunny(100)});
  assert.equal(await page.evaluate(()=>sunnyLife.animation),null);
  assert.equal(await page.evaluate(()=>sunnyGestureClasses.some(c=>sunnyLife.node.classList.contains(c))),false);
  assert.equal(await page.locator('.sunny-body').evaluate(e=>getComputedStyle(e).animationName),'none');
  if(theme==='evil-winter')assert.equal(await page.locator('.moon-star').evaluate(e=>getComputedStyle(e).animationName),'none');
  if(geometry){const reduced=await page.evaluate(()=>['.moon-pose','.moon-face','.moon-companion-placement'].map(s=>{const m=document.querySelector(s).getCTM();return [m.a,m.b,m.c,m.d,m.e,m.f]}));geometry.forEach((matrix,i)=>matrix.forEach((v,j)=>assert.ok(Math.abs(v-reduced[i][j])<.01,'Reduced motion preserves character layout')))}
  await page.emulateMedia({reducedMotion:'no-preference'});
  console.log(theme+': thinking, reply cleanup, idle gestures, movement, reduced motion passed');
 }
 assert.deepEqual(errors,[]);
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
