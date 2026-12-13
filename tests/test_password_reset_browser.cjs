const assert = require('node:assert/strict');
const { chromium, webkit } = require('playwright');
const origin = 'http://127.0.0.1:18768';

(async () => {
  for (const [engine, width] of [[chromium, 1440], [webkit, 393]]) {
    const browser = await engine.launch();
    try {
      const device = await browser.newPage({viewport: {width, height: 850}});
      await device.goto(origin + '/__test/start?theme=' + (width < 700 ? 'evil-winter' : 'sunday'));
      await device.getByRole('button', {name:'Account', exact:true}).click();
      await device.getByRole('button', {name:'Password reset code'}).click();
      const panel = device.getByRole('dialog', {name:'Password reset code'});
      const username = await panel.locator('p').first().innerText();
      const code = await panel.getByLabel('One-time code').inputValue();
      assert.match(code, /^[A-Z2-9]{4}(-[A-Z2-9]{4}){2}$/);
      const site = await browser.newPage({viewport: {width, height: 850}});
      await site.goto(origin);
      await site.getByLabel('Sunday username').fill(username);
      await site.getByLabel('Password', {exact:true}).fill('short');
      const sent = site.waitForRequest(req => new URL(req.url()).pathname === '/auth/login');
      await site.getByRole('button', {name:'Sign in', exact:true}).click();
      await sent;
      await site.getByText('Incorrect username or password').waitFor();
      await site.getByRole('button', {name:'Create account', exact:true}).click();
      assert.equal(await site.getByLabel('New password').getAttribute('minlength'), '12');
      await site.getByRole('button', {name:'Back to sign in'}).click();
      await site.getByRole('button', {name:'Forgot password?'}).click();
      assert.equal(await site.getByLabel('Sunday username').inputValue(), username);
      await site.getByLabel('Reset code').fill(code);
      const replacement = 'new test password';
      await site.getByLabel('New password').fill(replacement);
      await site.getByLabel('Confirm password').fill('different test password');
      await site.getByRole('button', {name:'Reset password', exact:true}).click();
      await site.getByText('Passwords don’t match.').waitFor();
      await site.getByLabel('Confirm password').fill(replacement);
      await site.getByRole('button', {name:'Reset password', exact:true}).click();
      await site.getByRole('button', {name:'Account', exact:true}).waitFor();
      assert.equal((await device.request.get(origin + '/api/state')).status(), 401);
      const same = await (await site.request.get(origin + '/api/state')).json();
      assert.equal(same.account.username, username);
      console.log(engine.name() + ': password validation and cross-device reset passed');
    } finally { await browser.close(); }
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
