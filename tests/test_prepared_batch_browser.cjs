const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { webkit, chromium } = require('playwright');

(async () => {
 for (const engine of [webkit, chromium]) {
  const browser = await engine.launch();
  try {
   const page = await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,serviceWorkers:'block'});
   await page.goto('http://127.0.0.1:18769/__test/start?batch=1&case='+randomUUID());
   await page.getByRole('button',{name:'Today',exact:true}).click();
   const ready = page.locator('.ready-food');
   await ready.getByRole('button',{name:/5 of 6 servings left/}).click();
   const dialog = page.getByRole('dialog');
   await dialog.getByLabel('Servings eaten').fill('1.5');
   assert.match(await dialog.locator('output').innerText(),/480 cal · 27 g protein · 3.5 servings left/);
   await dialog.getByRole('button',{name:'Log serving'}).click();
   await ready.getByRole('button',{name:/3.5 of 6 servings left/}).waitFor();
   // Planning another serving uses the same pot. Undo returns it to the pot and to Today.
   await page.evaluate(async()=>{
    await action('plan_slot',{date:data.today,slot:'lunch',recipe_id:'88',servings:1});
    await refresh();
   });
   await page.locator('.today-meals').getByRole('button',{name:/^Bean soup/}).click();
   await dialog.getByRole('button',{name:'Just ate this'}).click();
   await ready.getByRole('button',{name:/2.5 of 6 servings left/}).waitFor();
   await page.getByRole('button',{name:'Undo',exact:true}).click();
   await ready.getByRole('button',{name:/3.5 of 6 servings left/}).waitFor();
   await page.locator('.today-meals').getByRole('button',{name:/^Bean soup/}).click();
   await dialog.getByRole('button',{name:'Log batch'}).click();
   assert.equal(await dialog.getByLabel('Servings made').inputValue(),'6');
   await dialog.getByLabel('Servings eaten').fill('0');
   assert.match(await dialog.locator('output').innerText(),/6 servings left/);
   const before=await page.evaluate(()=>data.nutrition.length);
   await dialog.getByRole('button',{name:'Save batch'}).click();
   await ready.getByRole('button',{name:/6 of 6 servings left/}).waitFor();
   assert.equal(await page.evaluate(()=>data.nutrition.length),before);
   assert.equal(await ready.locator('.prepared-batch-row').count(),2);
   await page.evaluate(async()=>{
    await action('plan_slot',{date:data.today,slot:'snack',recipe_id:'88',servings:1});
    await refresh();
   });
   await page.locator('.today-meals').getByRole('button',{name:/^Bean soup/}).click();
   await dialog.getByRole('button',{name:'Just ate this'}).click();
   await dialog.getByRole('button',{name:/3.5 of 6/}).click();
   await ready.getByRole('button',{name:/2.5 of 6/}).waitFor();
   await page.waitForFunction(()=>!busy);
   await page.getByRole('button',{name:'Account',exact:true}).click();
   await page.getByRole('button',{name:/Meals & groceries/}).click();
   await page.locator('.recipe-entry').filter({hasText:'Bean soup'}).getByRole('button',{name:'Ate 1 serving'}).click();
   await dialog.getByRole('button',{name:/6 of 6/}).click();
   await dialog.getByRole('button',{name:'Log serving'}).click();
   await page.waitForFunction(()=>!busy);
   await page.getByRole('button',{name:'Today',exact:true}).click();
   await ready.getByRole('button',{name:/Bean soup 5 of 6/}).waitFor();
   console.log(engine.name()+': fractional servings, planned serving, undo and cook-only batch passed.');
  } finally { await browser.close() }
 }
})().catch(e=>{console.error(e);process.exitCode=1});
