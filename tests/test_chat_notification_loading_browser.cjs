const {chromium, webkit} = require('playwright');
const assert = require('node:assert/strict');

// Run against tests/chat_flow_server.py on port 18799.
(async () => {
  for (const engine of [chromium, webkit]) {
    const browser = await engine.launch();
    try {
      const page = await browser.newPage({viewport: {width: 393, height: 852}, serviceWorkers: 'block'});
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.addInitScript(() => {
        window.setInterval = () => 0;
        window.acks = 0;
        const native = {postMessage(message) {
          const pending = JSON.parse(sessionStorage.getItem('test-tap'));
          if ((message.kind === 'status' || message.kind === 'ready' && pending?.turn) && pending) void window.SundayChatNotifications.receive(pending);
          if (message.kind === 'ack') {
            window.acks++;
            sessionStorage.removeItem('test-tap');
          }
        }};
        Object.defineProperty(window, 'webkit', {value: {messageHandlers: {sunday: native}}});
      });
      await page.goto('http://127.0.0.1:18799/__test/start?test=native-photos-loading-' + engine.name());
      await page.locator('#chat-message').fill('Unsent draft');
      const tap = await page.evaluate(() => {
        sessionStorage.setItem('sunday-view', 'train');
        const payload = {kind: 'open', account: data.account.id, turn_id: 'photo-fixture'};
        sessionStorage.setItem('test-tap', JSON.stringify(payload));
        return payload;
      });

      let releaseState, historyReads = 0;
      const stateGate = new Promise(resolve => { releaseState = resolve; });
      await page.route('**/api/state', async route => { await stateGate; await route.continue(); });
      page.on('request', req => { if (new URL(req.url()).pathname === '/api/chat') historyReads++; });
      await page.reload({waitUntil: 'domcontentloaded'});
      await page.waitForFunction(() => window.acks === 1);
      assert.equal(await page.locator('.chat-markdown').innerText(), 'Photo received.');
      assert.equal(await page.locator('#chat-message').inputValue(), 'Unsent draft');
      assert.equal(historyReads, 1, 'Cold tap uses one history read while dashboard is blocked');
      assert.equal(await page.evaluate(() => sessionStorage.getItem('sunday-view')), 'chat');
      releaseState();
      await page.waitForFunction(() => stateLoadedAt > 0);
      const readsBeforeTap = historyReads;
      assert.equal(await page.evaluate(payload => SundayChatNotifications.receive(payload), tap), true);
      assert.equal(historyReads, readsBeforeTap, 'Visible completed reply opens without a history request');

      let releaseChat;
      const chatGate = new Promise(resolve => { releaseChat = resolve; });
      await page.route('**/api/chat', async route => {
        // The mock is about to append a new reply, so it needs a body even on an unchanged poll.
        const original = await route.fetch({headers:{...route.request().headers(),'if-none-match':''}});
        const history = await original.json();
        await chatGate;
        history.turns.push({id:'new-reply',seq:2,user:'New question',assistant:'New reply',status:'complete'});
        await route.fulfill({json:history});
      });
      const reading = page.waitForRequest(req => new URL(req.url()).pathname === '/api/chat');
      await page.evaluate(() => { void syncChat(); });
      await reading;
      await page.evaluate(payload => { void SundayChatNotifications.receive({...payload, turn_id:'new-reply'}); }, tap);
      assert.equal(await page.evaluate(() => window.acks), 2);
      releaseChat();
      await page.waitForFunction(() => window.acks === 3);
      assert.equal(await page.locator('.chat-markdown').last().innerText(), 'New reply');
      assert.equal(historyReads, readsBeforeTap + 1, 'Tap joins active poll');
      assert.equal(await page.evaluate(payload => SundayChatNotifications.receive({...payload, account:'another-account'}), tap), false);

      await page.unroute('**/api/chat');
      // Cached account data from a different session must never be used for early rendering.
      await page.evaluate(() => {
        const cached = JSON.parse(localStorage.getItem(offlineCacheKey));
        cached.account.id = 'different-account';
        localStorage.setItem(offlineCacheKey, JSON.stringify(cached));
      });
      let finish;
      const gate = new Promise(resolve => { finish = resolve; });
      await page.route('**/api/state', async route => { await gate; await route.continue(); });
      await page.reload({waitUntil: 'domcontentloaded'});
      await page.waitForFunction(() => !!openingChat);
      assert.equal(await page.locator('.chat-shell').count(), 0);
      finish();
      await page.locator('#chat-message').waitFor();
      assert.equal(await page.evaluate(() => data.account.id), tap.account);
      // Without any device snapshot, the tapped reply is readable before the first dashboard is ready.
      await page.evaluate(payload => {
        localStorage.removeItem(offlineCacheKey);
        sessionStorage.setItem('sunday-view', 'train');
        sessionStorage.setItem('test-tap', JSON.stringify(payload));
      }, tap);
      let finishFirstState;
      const firstState = new Promise(resolve => { finishFirstState = resolve; });
      await page.route('**/api/state', async route => { await firstState; await route.continue(); });
      const longReply = 'A long answer. '.repeat(500) + '\n\nEnd of the latest reply.';
      await page.route('**/api/chat', async route => {
        const history = await (await route.fetch()).json();
        history.turns.find(turn => turn.id === tap.turn_id).assistant = longReply;
        await route.fulfill({json: history});
      });
      await page.reload({waitUntil: 'domcontentloaded'});
      await page.locator('[data-preview-turn="photo-fixture"]').waitFor();
      const gap = () => page.locator('.chat-thread').evaluate(el => el.scrollHeight - el.clientHeight - el.scrollTop);
      assert.ok(await gap() < 3, 'The preview opens at the bottom before the dashboard is ready');
      assert.ok((await page.locator('.chat-markdown').innerText()).endsWith('End of the latest reply.'));
      assert.equal(await page.evaluate(() => window.acks), 0);
      finishFirstState();
      await page.waitForFunction(() => window.acks === 1);
      await page.locator('#chat-message').waitFor();
      assert.ok(await gap() < 3, 'The full chat also opens at the bottom');
      // Both authenticated network reads fail. The delivered turn is the only source of this reply.
      const delivered = {...tap, turn_id:'delivered', turn:{id:'delivered', seq:3, status:'complete',
        user:'Offline question', assistant:'Delivered before opening.'}};
      await page.evaluate(payload => {
        sessionStorage.setItem('test-tap',JSON.stringify(payload));
        sessionStorage.setItem('sunday-view','train');
      }, delivered);
      await page.unroute('**/api/state');
      await page.route('**/api/state', route => route.abort());
      await page.route('**/api/chat', route => route.abort());
      await page.reload({waitUntil:'domcontentloaded'});
      await page.waitForFunction(() => window.acks === 1);
      assert.equal(await page.locator('[data-turn-id="delivered"] .chat-markdown').innerText(), delivered.turn.assistant);
      assert.equal(await page.locator('#chat-message').inputValue(), 'Unsent draft');
      assert.equal(await page.evaluate(payload => SundayChatNotifications.receive({...payload,account:'someone-else'}),delivered),false);
      assert.deepEqual(errors, []);
      console.log(engine.name() + ': cold notification before dashboard, draft, warm tap, concurrent poll and account isolation passed');
    } finally { await browser.close(); }
  }
})().catch(error => { console.error(error); process.exit(1); });
