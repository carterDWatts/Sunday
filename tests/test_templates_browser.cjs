const {chromium,webkit}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const catalogue=JSON.parse(fs.readFileSync('/tmp/sunday-mobile-preview/movement-fixture.json','utf8'));
(async()=>{for(const engine of [chromium,webkit]){
 const b=await engine.launch(),p=await b.newPage({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:'block'}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.addInitScript(()=>window.setInterval=()=>0);await p.goto('http://127.0.0.1:18765');await p.waitForSelector('#chat-message');
 await p.evaluate(rows=>{window.catalogue=rows;window.originalFetch=window.fetch;window.writes=[];window.fetch=async(path,opts)=>{
 if(path==='/api/action'){const {action,args}=JSON.parse(opts.body);if(action==='movements')return {ok:true,json:async()=>({result:catalogue})};
 if(action==='routine_save'){writes.push({action,args});const r={...args,id:args.id||'new-template',revision:(args.expected_revision||0)+1};previewState.training.routines=[...previewState.training.routines.filter(x=>x.id!==r.id),r];return {ok:true,json:async()=>({result:r})}};
 if(action==='movement_save'){const r={...args,id:'custom:demo',custom:true,aliases:[],search_terms:[],primary_muscles:[],secondary_muscles:[],description:''};return {ok:true,json:async()=>({result:r})}}
 }return originalFetch(path,opts)};view='training';trainingTab='train';render()},catalogue);
 await p.locator('[data-training=new-routine]').click();await p.locator('#template-name').fill('Push day');
 await p.locator('[data-template=picker]').click();await p.waitForSelector('.movement-choice');
 await p.locator('#movement-search').fill('iso lat bench');assert.equal(await p.locator('.movement-choice').count(),1);
 await p.locator('.movement-info').click();assert.ok((await p.locator('.movement-detail').innerText()).includes('Pectoralis major'));await p.locator('[data-template=back]').click();
 await p.screenshot({path:`/tmp/sunday-template-picker-${engine.name()}.png`});const editor=await p.locator('#modal .template-body').elementHandle();assert.ok(await p.locator('#movement-picker').evaluate(e=>e.open));await p.locator('.movement-choice').click();assert.ok(await p.locator('#modal').evaluate(e=>e.open));assert.ok(await p.locator('#movement-picker').evaluate(e=>!e.open));await p.locator('[data-template=picker]').click();await p.locator('#movement-search').fill('lateral raise cable');await p.locator('.movement-choice').click();assert.equal(await p.locator('.template-exercise').count(),2);
 await p.locator('[data-template=add-set]').first().click();assert.equal(await p.locator('.template-exercise').first().locator('.template-set').count(),2);
 await p.locator('[data-template-set="0"][data-key="weight"]').fill('186');await p.locator('[data-template-set="0"][data-key="reps"]').fill('8');await p.locator('[data-template-rest]').first().click();for(const digit of ['2','3','0'])await p.locator(`[data-rest-key="${digit}"]`).click();await p.locator('[data-rest-key=done]').click();
 await p.locator('.template-exercise').last().locator('summary').click();await p.locator('[data-template=move-up]').last().click();assert.ok((await p.locator('.template-exercise h3').first().innerText()).includes('Lateral Raise'));
 await p.locator('[data-template=exit]').click();await p.locator('[data-template=resume]').click();assert.equal(await p.locator('#template-name').inputValue(),'Push day');
 assert.equal(await p.locator('[data-key=weight]').nth(1).inputValue(),'186');assert.equal(await p.locator('[data-template-rest]').nth(1).innerText(),'2:30');
 for(const theme of ['sunday','evil-winter']){await p.emulateMedia({reducedMotion:'reduce'});await p.evaluate(t=>{data.settings.theme=t;applyTheme(t)},theme);for(const width of [320,393,1100]){await p.setViewportSize({width,height:852});assert.ok(await p.locator('#modal').evaluate(e=>e.scrollWidth<=e.clientWidth+1));}await p.setViewportSize({width:393,height:852});await p.screenshot({path:`/tmp/sunday-template-editor-${theme}-${engine.name()}.png`});}
 await p.locator('[data-template=save]').click();await p.waitForFunction(()=>!document.querySelector('#modal').open);assert.equal(await p.evaluate(()=>writes.length),1);
 const saved=await p.evaluate(()=>writes[0].args);assert.equal(saved.sets.length,3);assert.equal(saved.sets[1].weight,186);assert.equal(saved.sets[1].rest_seconds,150);assert.ok(saved.sets[1].movement_id);assert.ok(saved.sets[1].exercise_group);
 await p.locator('[data-library=options][data-id=new-template]').click();await p.locator('[data-library=edit]').click();assert.equal(await p.locator('#template-name').inputValue(),'Push day');
 await p.locator('[data-template=picker]').click();await p.locator('#movement-search').fill('rear delts');assert.ok(await p.locator('.movement-choice').count()>0);await p.locator('#movement-part').selectOption('legs');assert.equal(await p.locator('.movement-choice').count(),0);
 await p.locator('#movement-search').fill('');await p.locator('#movement-part').selectOption('');await p.locator('#movement-type').selectOption('duration');assert.ok(await p.locator('.movement-choice').count()>0);
 await p.locator('[data-template=new-movement]').click();await p.locator('[name=name]').fill('Custom hold');await p.locator('[name=body_part]').selectOption('core');await p.locator('[name=tracking_type]').selectOption('duration');await p.locator('#new-movement-form button').click();await p.waitForFunction(()=>!document.querySelector('#movement-picker').open);assert.ok((await p.locator('.template-exercise').last().innerText()).includes('Custom hold'));
 assert.equal(await p.locator('.template-exercise').last().locator('[data-key=duration_seconds]').count(),1);
 assert.equal(await p.locator('select[data-key=weight_unit]').count(),0);
 const history=await p.evaluate(()=>JSON.stringify(data.workouts));
 await p.evaluate(()=>{data.settings.unit_system='metric';openTemplateEditor()});
 assert.ok((await p.locator('.template-set-head').first().innerText()).includes('kg'));
 assert.ok(Math.abs(Number(await p.locator('[data-key=weight]').nth(1).inputValue())-84.368)<.001);
 await p.locator('[data-key=weight]').nth(1).fill('90');
 assert.equal(await p.evaluate(()=>routineDraft.sets[1].weight_unit),'kg');
 assert.equal(await p.evaluate(()=>JSON.stringify(data.workouts)),history);
 const units=await p.evaluate(()=>({pounds:inputWeightLb(90),kg:weightValue(220.46226218488),goal:goalValue({metric:'lean_mass_lb'},220.46226218488),chart:strengthChart({name:'Bench',points:[{day:'2026-11-17',value:220.46226218488}]}),scan:scanMetricChart(scanMetrics[0],[{day:'2026-06-01',time_text:'',value:220.46226218488}]),review:workoutReview({activity:'Test',sets:[{exercise:'Bench',weight:220.46226218488,weight_unit:'lb',reps:1}]})}));
 assert.ok(Math.abs(units.pounds-198.416)<.001);assert.ok(Math.abs(units.kg-100)<.000001);assert.equal(units.goal,'100 kg');assert.ok(units.chart.includes('Estimated 1RM · kg'));assert.ok(units.scan.includes(' kg</span>'));assert.ok(units.review.includes('100 kg'));
 const best=await p.evaluate(()=>{const row=routineDraft.sets[1];data.today='2026-11-18';data.workouts=[{day:'2026-10-01',sets:[{exercise:row.exercise,weight:200,weight_unit:'lb',reps:8}]},{day:'2026-11-17',sets:[{exercise:row.exercise,weight:100,weight_unit:'lb',reps:8},{exercise:row.exercise,weight:400,weight_unit:'lb',reps:8,set_type:'warmup'}]}];openTemplateEditor();return previousTemplateSets(templateGroups()[1]).map(s=>s?.weight??null)});assert.deepEqual(best,[200,null]);
 const untouched=await p.evaluate(()=>JSON.stringify(routineDraft.sets[2]));
 const previous=p.locator('[data-template=apply-previous][data-id="1"]');assert.ok((await previous.innerText()).includes('× 8'));
 await previous.click();assert.equal(await p.locator('[data-template-set="1"][data-key=reps]').inputValue(),'8');assert.ok(Math.abs(Number(await p.locator('[data-template-set="1"][data-key=weight]').inputValue())-90.718)<.001);
 assert.equal(await p.evaluate(()=>routineDraft.sets[1].weight_unit),'kg');assert.equal(await p.evaluate(()=>JSON.stringify(routineDraft.sets[2])),untouched);assert.equal(await p.evaluate(()=>JSON.parse(localStorage.getItem(templateDraftKey())).sets[1].reps),8);
 await p.evaluate(()=>{data.settings.unit_system='imperial';openTemplateEditor()});await p.locator('[data-template=apply-previous][data-id="1"]').click();assert.equal(await p.locator('[data-template-set="1"][data-key=weight]').inputValue(),'200');assert.equal(await p.locator('[data-template-set="1"][data-key=reps]').inputValue(),'8');

 const rest=p.locator('[data-template-rest]').first();await rest.click();for(const digit of ['1','4','5'])await p.locator(`[data-rest-key="${digit}"]`).click();await p.locator('[data-rest-key=done]').click();assert.equal(await rest.innerText(),'1:45');assert.equal(await p.evaluate(()=>routineDraft.sets[0].rest_seconds),105);
 await rest.click();await p.locator('[data-rest-key=delete]').click();assert.equal(await p.locator('.rest-keypad output').innerText(),'0:00');await p.locator('[data-rest-key=done]').click();assert.equal(await p.evaluate(()=>routineDraft.sets[0].rest_seconds),0);
 await rest.click();for(const digit of ['6','0','0','0','9'])await p.locator(`[data-rest-key="${digit}"]`).click();assert.equal(await p.locator('.rest-keypad output').innerText(),'60:00');await p.locator('[data-rest-key=done]').click();assert.equal(await p.evaluate(()=>routineDraft.sets[0].rest_seconds),3600);

 assert.deepEqual(errors,[]);await b.close();console.log(engine.name()+': popup single-add/search/filter, details, ordered sets, rest, draft, save/edit, custom exercise and mobile themes passed');
}})().catch(e=>{console.error(e);process.exit(1)});
