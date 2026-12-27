const assert = require('node:assert/strict');
const {chromium, webkit} = require('playwright');

(async () => {
  for (const engine of [chromium, webkit]) {
    const browser = await engine.launch();
    try {
      const page = await browser.newPage({viewport:{width:1440,height:900}, serviceWorkers:'block'});
      const nav = label => page.getByRole('navigation', {name:'Main navigation'}).getByRole('button', {name:label});
      await page.goto('http://127.0.0.1:18768/__test/start');
      await page.locator('#chat-message').fill('Unsent draft');
      const aligned = async selector => {
        const brand = await page.locator('.app-header .brand').boundingBox();
        const content = await page.locator(selector).boundingBox();
        assert.ok(Math.abs(brand.x - content.x) < 2, 'The header aligns with the page content');
        assert.ok(Math.abs(content.x * 2 + content.width - 1440) < 2, 'The content is centered');
      };
      await aligned('.chat-compose');
      assert.equal(await nav('Train').locator('.tab-label').isVisible(), true);
      await nav('Today').click();
      await aligned('.today-head');
      await nav('Train').click();
      assert.equal(new URL(page.url()).searchParams.get('view'), 'train');
      await page.reload();
      await page.getByRole('heading', {name:'Start workout'}).waitFor();
      await page.goBack();
      await page.getByRole('heading', {name:'Today',exact:true}).waitFor();
      await page.goBack();
      assert.equal(await page.locator('#chat-message').inputValue(), 'Unsent draft');
      await page.goForward();
      await page.getByRole('heading', {name:'Today',exact:true}).waitFor();
      await page.setViewportSize({width:393,height:852});
      assert.equal(await nav('Train').locator('.tab-label').isVisible(), false);
      assert.equal(await nav('Train').isVisible(), true);
      if(engine===chromium){
        const context=await browser.newContext({serviceWorkers:'allow'});
        const offline=await context.newPage();
        await offline.goto('http://127.0.0.1:18768/__test/start');
        await offline.getByRole('button',{name:'Today',exact:true}).click();
        await offline.waitForFunction(()=>navigator.serviceWorker.controller!==null);
        await offline.evaluate(()=>{
          history.replaceState({sundayPage:'endurance'},'', '/?view=endurance');
          sessionStorage.setItem('sunday-view','endurance');
        });
        await context.setOffline(true);
        await offline.reload({waitUntil:'domcontentloaded'});
        await offline.getByRole('heading',{name:'Today',exact:true}).waitFor();
        await offline.getByText('You’re offline.',{exact:true}).waitFor();
        assert.equal(new URL(offline.url()).searchParams.get('view'),'today');
        assert.equal(await offline.locator('.page-tabs button').count(),4);
        await context.close();
      }
      console.log(engine.name()+': desktop alignment, browser history, refresh, draft and narrow navigation passed');
    } finally { await browser.close(); }
  }
})().catch(err=>{console.error(err);process.exitCode=1});
