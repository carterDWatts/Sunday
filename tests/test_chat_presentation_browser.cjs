const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict');
(async()=>{for(const engine of [chromium,webkit]){
 const browser=await engine.launch(),page=await browser.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 await page.addInitScript(()=>window.setInterval=()=>0);await page.goto('http://127.0.0.1:18765');await page.waitForSelector('#chat-message');
 await page.evaluate(()=>{
  data.recipes=[{recipe_id:'1',name:'Seasoned chicken thighs with rice and bread',time:'30 minutes',calories:950,protein:61,ingredients:[{name:'Chicken thighs',quantity:8,unit:'oz'}],instructions:'Cook the chicken.'}];
  chatState.turns=[{id:'demo',seq:1,status:'complete',user:'Which lunch is best before the gym?',assistant:'Get the double-chicken bowl from [Chipotle](https://example.com/location). Save a fifth for before the gym.\n\n- Bowl: estimated 730 cal, 76 g protein\n\n- With [chicken thighs](recipe:1) tonight: 1,680 cal, 137 g protein\n\nConfirm peanut precautions with staff.',meal_cards:[data.recipes[0]]}];render();
 });
 assert.equal(await page.locator('.chat-markdown a').count(),1);assert.equal(await page.locator('.chat-markdown a').getAttribute('href'),'https://example.com/location');
 assert.equal(await page.locator('.chat-markdown ul').count(),1);assert.equal(await page.locator('.chat-markdown li').count(),2);assert.equal(await page.locator('.chat-markdown li p').count(),0);
 assert.equal(await page.locator('.chat-markdown .meal-mention').count(),1);assert.equal(await page.locator('.chat-assistant .chat-meal').count(),0);
 assert.ok(await page.locator('.chat-markdown li').first().evaluate(e=>parseFloat(getComputedStyle(e).marginBottom)<=2));
 assert.equal((await page.locator('.meal-mention-nutrition').innerText()).trim(),'· 950 cal · 61g protein');
 await page.locator('.meal-mention').click();assert.equal(await page.locator('#modal').evaluate(e=>e.open),true);assert.ok((await page.locator('#modal').innerText()).includes('Chicken thighs'));await page.locator('#modal [data-action=close]').click();
 for(const width of [320,393,1100]){await page.setViewportSize({width,height:852});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));}
 await page.setViewportSize({width:393,height:852});await page.screenshot({path:`/tmp/sunday-chat-presentation-${engine.name()}.png`});
 const checks=await page.evaluate(()=>{
  const inspect=(text,cards=[data.recipes[0]])=>{const el=document.createElement('div');el.innerHTML=chatMarkdown(text,cards);return {html:el.innerHTML,text:el.textContent,links:[...el.querySelectorAll('a')].map(a=>a.getAttribute('href')),chips:el.querySelectorAll('.meal-mention').length,li:el.querySelectorAll('li').length,ol:el.querySelector('ol')?.getAttribute('start'),rows:el.querySelectorAll('tbody tr').length}};
  return {
   broken:inspect('[Menu]\n(https://example.com/food_(menu)?a=1&b=2)'),
   unsafe:inspect('[bad](javascript:alert(1)) [bad](data:text/html,evil) <img src=x onerror=alert(1)> <script>alert(1)</script>'),
   bare:inspect('See https://example.com/menu_(lunch). Next.'),
   legacy:inspect('Eat #1 tonight, not #12.'),
   named:inspect('Seasoned chicken thighs with rice and bread tonight.'),
   unknown:inspect('Try [unknown](recipe:999).'),
   code:inspect('`[code](https://evil.test)` and **[Menu](https://example.com)**.'),
   list:inspect('3. First\n\n4. Second\n   continued\n\nEnd.'),
   table:inspect('| Meal | Food |\n| --- | --- |\n| Lunch | [thighs](recipe:1) |'),
   soft:inspect('Line one\nline two.'),
   nested:inspect('[#1](https://example.com)'),
   emoji:inspect('Nice \u{1f600} \u{1f44d}\u{1f3fd} \u{1f469}\u200d\u{1f4bb} \u{1f1fa}\u{1f1f8} 1\ufe0f\u20e3 \u2764\ufe0f workout: 3 \u00d7 12 at 25 lb.',[]),
   emojiLink:inspect('[Menu \u{1f37d}\ufe0f](https://example.com/\u{1f35c})',[])
  };
 });
 assert.deepEqual(checks.broken.links,['https://example.com/food_(menu)?a=1&b=2']);assert.equal(checks.unsafe.links.length,0);assert.ok(!checks.unsafe.html.includes('<img'));assert.ok(!checks.unsafe.html.includes('<script'));
 assert.equal(checks.emoji.text.replace(/\s+/g,' ').trim(),'Nice workout: 3 \u00d7 12 at 25 lb.');assert.equal(checks.emojiLink.text.trim(),'Menu');assert.deepEqual(checks.emojiLink.links,['https://example.com/\u{1f35c}']);
 assert.deepEqual(checks.bare.links,['https://example.com/menu_(lunch)']);assert.equal(checks.legacy.chips,1);assert.ok(checks.legacy.text.includes('#12'));assert.equal(checks.named.chips,1);
 assert.ok(!checks.unknown.html.includes('data-id="999"'));assert.deepEqual(checks.code.links,['https://example.com']);assert.equal(checks.list.li,2);assert.equal(checks.list.ol,'3');assert.equal(checks.table.rows,1);assert.equal(checks.table.chips,1);assert.ok(checks.soft.html.startsWith('<p>Line one line two.</p>'));assert.ok(!checks.nested.html.includes('<a href="https://example.com" target="_blank" rel="noopener noreferrer"><button'));
 await page.evaluate(()=>{data.settings.chat_auto_save=true;chatState.turns=[{id:'failed-save',seq:1,status:'complete',user:'Log the bowl',assistant:'That didn’t save. Please retry.',save_error:true,proposal:{action:'food_log',args:{description:'Bowl',calories:900,protein_g:45,notes:'Internal estimation and provenance notes'}}}];render()});
 assert.equal(await page.locator('.chat-proposal').count(),0);assert.equal(await page.locator('[data-action="chat-retry"]').count(),1);assert.ok(!(await page.locator('.chat-thread').innerText()).includes('Internal estimation'));
 await page.evaluate(()=>{const t=chatState.turns[0];t.save_error=false;t.saved=true;t.assistant='Logged your bowl: about 900 cal and 45g protein.';t.proposal={action:'batch_update',args:{changes:[t.proposal,{action:'plan_slot',args:{date:'2026-11-18',slot:'lunch',status:'skipped'}}]}};render()});assert.equal(await page.locator('.chat-proposal').count(),0);assert.equal(await page.locator('[data-action="chat-retry"]').count(),0);
 await page.evaluate(()=>{data.meal_variations=[{id:'variation:test',recipe:{...data.recipes[0],name:'One-tortilla quesadilla',calories:819,protein:61.7,ingredients:[{name:'Burrito tortilla',quantity:1,unit:'each'}],instructions:'Fold and cook.'}}];const t=chatState.turns[0];t.assistant='Planned [One-tortilla quesadilla](variation:test) for dinner.';t.proposal={action:'batch_update',args:{changes:[{action:'recipe_save',args:{name:'Quesadilla',nutrition_note:'INTERNAL estimate provenance',ingredients:[]}},{action:'plan_slot',args:{date:'2026-11-18',slot:'dinner'}}]}};render()});
 assert.equal(await page.locator('.chat-proposal').count(),0);assert.ok(!(await page.locator('.chat-thread').innerText()).includes('INTERNAL'));
 assert.equal(await page.locator('.meal-mention').getAttribute('data-action'),'variation-detail');assert.ok((await page.locator('.chat-assistant').innerText()).includes('819 cal'));
 await page.locator('.meal-mention').click();assert.ok((await page.locator('#modal').innerText()).includes('1 each Burrito tortilla'));await page.locator('#modal [data-action=close]').click();
 await page.screenshot({path:`/tmp/sunday-compact-receipt-${engine.name()}.png`});
 await browser.close();console.log(engine.name()+': links, safe rendering, compact lists, inline/legacy meal references, recipe tap and mobile widths passed');
}})().catch(e=>{console.error(e);process.exit(1)});
