const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18767/__test/start');await page.waitForFunction(()=>typeof data!=='undefined'&&data?.training);
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.getByRole('button',{name:'Manage',exact:true}).click();
 await page.locator('.program-list button').filter({hasText:'Flexible training'}).click();await page.getByRole('button',{name:'Edit',exact:true}).click();
 await page.locator('[name=reset_days]').fill('7');
 assert.ok((await page.locator('[name=reset_days]').locator('..').innerText()).includes('Restart at workout 1'));
 assert.equal(await page.locator('.program-weekly-target').count(),0);
 // One click from the focused number field must save, without a blur-induced rerender stealing it.
 await page.getByRole('button',{name:'Save program',exact:true}).click();await page.waitForSelector('[data-program=activate-form]');
 assert.ok((await page.locator('#program-sheet').innerText()).includes('3 workouts every 7 days'));
 await page.getByRole('button',{name:'Use program',exact:true}).click();await page.locator('[name=reset_kind]').selectOption('custom');await page.locator('[name=reset_anchor_date]').fill(await page.evaluate(()=>data.today));await page.locator('[name=start_index]').selectOption('1');await page.getByRole('button',{name:'Make active',exact:true}).click();
 await page.waitForFunction(()=>!document.querySelector('#program-sheet').open);await page.getByRole('button',{name:'Today',exact:true}).click();
 assert.ok((await page.locator('.today-workout').innerText()).includes('Pull'));assert.ok((await page.locator('.today-workout').innerText()).includes('0 of 3 workouts · 7 days left'));
 await page.locator('.today-workout-entry[data-program=preview]').click();await page.locator('#modal [data-training=start]').click();await page.waitForSelector('#workout-sheet[open]');
 await page.locator('[data-training=complete-set]').first().click();await page.locator('[data-training=finish]').click();await page.waitForFunction(()=>!data.training.active);
 await page.getByRole('button',{name:'Today',exact:true}).click();assert.ok((await page.locator('.today-workout').innerText()).includes('1 of 3 workouts · 7 days left'));
 await page.getByRole('button',{name:'Stats',exact:true}).click();await page.getByRole('button',{name:'Weights',exact:true}).click();await page.getByRole('button',{name:'Calendar',exact:true}).click();
 assert.equal(await page.locator('.calendar-program-mark').count(),1);assert.equal(await page.locator('.calendar-day.attended').count(),1);
 const today=await page.evaluate(()=>data.today);assert.equal(await page.locator(`.calendar-day[data-id="${today}"]`).getAttribute('data-action'),'program-calendar-day');
 assert.equal(await page.locator('.calendar-day.future + .calendar-program-mark').count(),0);
 await page.locator(`.calendar-day[data-id="${today}"]`).click();assert.ok((await page.locator('.calendar-program-detail').innerText()).includes('Cycle target: 3 workouts / 7 days'));
 for(const theme of ['sunday','evil-winter']){
  await page.evaluate(theme=>applyTheme(theme),theme);await page.waitForTimeout(250);
  assert.notEqual(await page.locator('.calendar-program-mark').evaluate(e=>getComputedStyle(e).backgroundColor),'rgba(0, 0, 0, 0)');
  assert.notEqual(await page.locator('.calendar-day.is-today').evaluate(e=>getComputedStyle(e).backgroundColor),'rgba(0, 0, 0, 0)');
  for(const width of [320,393]){await page.setViewportSize({width,height:852});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));const day=await page.locator('.calendar-day.is-today').boundingBox(),marker=await page.locator('.calendar-program-mark').boundingBox();assert.ok(marker.y>=day.y+day.height);}
  await page.screenshot({path:`/tmp/sunday-program-period-${engine.name()}-${theme}.png`});
 }
 await page.locator('.calendar-program-detail button').click();assert.equal(await page.locator('#modal').evaluate(e=>e.open),false);assert.equal(await page.locator('.workout-history-card').count(),1);
 // Clear the optional reset without losing the sequence or showing a reset-specific status.
 await page.getByRole('button',{name:'Train',exact:true}).click();await page.getByRole('button',{name:'Manage',exact:true}).click();await page.locator('.program-list button').filter({hasText:'Flexible training'}).click();await page.getByRole('button',{name:'Edit',exact:true}).click();await page.locator('[name=reset_days]').fill('');assert.equal(await page.locator('.program-weekly-target').count(),0);await page.getByRole('button',{name:'Save program',exact:true}).click();await page.waitForSelector('[data-program=activate-form]');
 assert.equal(await page.evaluate(()=>data.training.programs.find(p=>p.name==='Flexible training').reset_days),null);
 assert.deepEqual(errors,[]);await browser.close();console.log(engine.name()+': optional reset, coverage, calendar, themes and history passed');
}})().catch(e=>{console.error(e);process.exit(1)});
