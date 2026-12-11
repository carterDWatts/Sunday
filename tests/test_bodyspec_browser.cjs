const assert = require('node:assert/strict');
const { chromium, webkit } = require('playwright');

(async () => {
 for (const [engine, theme] of [[chromium,'sunday'],[webkit,'evil-winter']]) {
  const browser = await engine.launch();
  try {
   const page = await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true});
   await page.goto('http://127.0.0.1:18851/__test/start?theme='+theme);
   await page.locator('#chat-message').fill('Can you import my new body scan?');
   await page.getByRole('button',{name:'Send message'}).click();
   await page.getByRole('button',{name:'Connect BodySpec'}).click();
   await page.getByRole('link',{name:'Allow fixture scan access'}).click();
   await page.getByRole('button',{name:'Import latest scan'}).click();
   await page.getByText('Imported your 2026-11-14 BodySpec scan.', {exact:true}).waitFor();
   await page.locator('#chat-message').fill('Import my latest DXA again');
   await page.getByRole('button',{name:'Send message'}).click();
   await page.getByText(/scan is already in Sunday/).waitFor();
   const state = await page.evaluate(async () => (await fetch('/api/state')).json());
   assert.equal(state.bodyspec.connected,true);
   assert.equal(state.scans.length,1);
   assert.equal(state.scans[0].total_mass_lb,160);
   await page.locator('#chat-message').fill('What was my left leg lean mass?');
   await page.getByRole('button',{name:'Send message'}).click();
   await page.getByText('Left leg lean mass was 7.12345 kg.',{exact:true}).waitFor();
   await page.getByRole('button',{name:'Account',exact:true}).click();
   await page.getByRole('button',{name:/BodySpec Connected/}).click();
   await page.getByRole('button',{name:'Disconnect BodySpec'}).click();
   await page.locator('[data-bodyspec=connect]').waitFor();
   assert.equal(await page.evaluate(async () => (await (await fetch('/api/state')).json()).bodyspec.connected),false);
   console.log(engine.name(),theme,'linked, imported, deduplicated and disconnected');
  } finally { await browser.close(); }
 }
})().catch(error=>{console.error(error);process.exit(1)});
