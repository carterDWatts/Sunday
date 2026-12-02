// Run against tests/serve_native_preview.py (disposable accounts on port 18769).
const assert = require('node:assert/strict');
const { chromium, webkit } = require('playwright');

async function measure(page, selector) {
  return page.locator(selector).evaluate(dialog => {
    const nodes = [dialog, ...dialog.querySelectorAll('*')];
    const scrollers = nodes.filter(node => node.clientHeight && node.scrollHeight > node.clientHeight + 1 &&
      ['scroll', 'auto'].includes(getComputedStyle(node).overflowY));
    const rect = dialog.getBoundingClientRect();
    return {
      x: rect.left, y: rect.top, right: rect.right, bottom: rect.bottom, height: rect.height,
      scrollers: scrollers.map(node => node === dialog ? 'dialog' : node.className),
      excessWidth: dialog.scrollWidth - dialog.clientWidth
    };
  });
}

function fits(box, screen, owners) {
  assert.ok(box.x >= 11 && box.y >= 11 && box.right <= screen.width - 11 && box.bottom <= screen.height - 11,
    'Backdrop and all four edges are visible: ' + JSON.stringify(box));
  assert.ok(box.excessWidth <= 1, 'Menu overflows horizontally');
  assert.deepEqual(box.scrollers, owners);
}

function fitContents(box, screen, owner) {
  if (box.scrollers.length) {
    assert.ok(box.height >= screen.height - 25, 'Scrolling should use the available height');
    fits(box, screen, [owner]);
  } else {
    fits(box, screen, []);
  }
}

async function check(engine, screen) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({ viewport:screen, isMobile:true, hasTouch:true, serviceWorkers:'block' });
    await page.goto('http://127.0.0.1:18769/__test/start?batch=1&targets=1');
    await page.waitForFunction(() => typeof data !== 'undefined' && data?.training);
    await page.evaluate(() => navigate('today'));

    await page.locator('.prepared-batch-row').first().tap();
    const batch = await measure(page, '#modal');
    fitContents(batch, screen, 'dialog');
    await page.keyboard.press('Escape');

    await page.getByRole('button', {name:/Calories.*weekly targets/i}).tap();
    fitContents(await measure(page, '#modal'), screen, 'dialog');
    await page.getByRole('button', {name:'Next week'}).tap();
    await page.keyboard.press('Escape');

    // A single month fits on a small portrait phone. Years of history share one list.
    await page.evaluate(() => {
      data.workouts = [{day:data.today}];
      data.training.program_calendar = [];
      modal('Calendar', workoutCalendarView());
    });
    fitContents(await measure(page, '#modal'), screen, 'scroll-calendar');
    await page.evaluate(() => {
      data.workouts.push({day:shiftMonth(data.today.slice(0,7), -24)+'-01'});
      modal('Calendar', workoutCalendarView());
    });
    fits(await measure(page, '#modal'), screen, ['scroll-calendar']);
    await page.locator('.scroll-calendar').evaluate(list => { list.scrollTop = list.scrollHeight; });
    assert.ok(await page.locator('.scroll-calendar').evaluate(list => list.scrollTop > 0));
    await page.keyboard.press('Escape');

    await page.evaluate(() => openMovementPicker(true));
    fits(await measure(page, '#movement-picker'), screen, ['template-body']);
    const longHeight = (await measure(page, '#movement-picker')).height;
    await page.locator('#movement-search').fill('zz-no-exercise');
    const empty = await measure(page, '#movement-picker');
    fits(empty, screen, []);
    assert.ok(empty.height < 300 && empty.height < longHeight, 'Filtered picker shrinks to its contents');
    await page.getByRole('button', {name:'Close exercises'}).tap();

    // Pin the source at a bottom corner. A short menu fits there, and an oversized
    // one can reach its last action, including after a rotation or keyboard resize.
    await page.evaluate(() => {
      const anchor = document.createElement('button');
      anchor.textContent = 'Options';anchor.id = 'fixture-options';
      Object.assign(anchor.style, {position:'fixed',bottom:'2px',right:'2px',zIndex:10000});
      anchor.onclick = () => actionMenu('Options','<button>One</button><button>Two</button>');
      document.body.append(anchor);
    });
    await page.locator('#fixture-options').tap();
    const menu = await measure(page, '#action-sheet');
    fits(menu, screen, []);
    assert.ok(menu.right - menu.x < 220, 'A short action label fits in a narrow menu');
    assert.ok(menu.bottom <= (await page.locator('#fixture-options').boundingBox()).y);
    await page.evaluate(() => actionMenu('Options', Array.from({length:24}, (_, i) => '<button>Option '+(i+1)+'</button>').join('')));
    fits(await measure(page, '#action-sheet'), screen, ['dialog']);
    await page.getByRole('button',{name:'Option 24', exact:true}).scrollIntoViewIfNeeded();
    assert.ok(await page.locator('#action-sheet').evaluate(d => d.scrollTop > 0));
    await page.setViewportSize({width:375,height:420});
    await page.waitForFunction(() => document.querySelector('#action-sheet').getBoundingClientRect().right <= 364, null, {timeout:2000});
    fits(await measure(page, '#action-sheet'), {width:375,height:420}, ['dialog']);
    await page.keyboard.press('Escape');
    console.log(engine.name(), screen, 'servings, weekly targets, calendar, exercise search and action menus passed');
  } finally { await browser.close(); }
}

(async () => {
  for (const engine of [webkit, chromium]) {
    for (const screen of [{width:320,height:568},{width:393,height:852},{width:667,height:375}]) {
      await check(engine, screen);
    }
  }
})().catch(e => { console.error(e);process.exitCode = 1; });
