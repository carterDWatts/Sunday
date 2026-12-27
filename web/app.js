let chatPhotos=[],chatUploading=false,chatPickerOpen=false;
const chatOutboxKey=()=> 'sunday-chat-outbox:'+(data?.account?.id||'');
let workoutMonth=null,workoutDay=null,logTab='meals';
'use strict';
const $=s=>document.querySelector(s), E=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Presentation only: retain hundredths without adding zeroes or rounding stored values.
const num=v=>v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2});
// Presentation only: aggregate full-precision nutrition before rounding for display.
function foodNumber(value,kind='protein'){const step=kind==='calories'?5:1;return value==null?'—':(Math.round(Number(value)/step)*step).toLocaleString(undefined,{maximumFractionDigits:0})}
function kitchenFraction(value){const n=Number(value),eighths=Math.round(n*8);if(!Number.isFinite(n))return '—';if(Math.abs(n*8-eighths)>1e-6)return String(n);const whole=Math.floor(eighths/8),part=eighths%8,fractions=['','1/8','1/4','3/8','1/2','5/8','3/4','7/8'];return part?(whole?whole+' ':'')+fractions[part]:String(whole)}
function kitchenVolume(value,unit){const n=Number(value),u=unit==='cups'?'cup':unit;if(u==='cup'&&Math.abs(n*4-Math.round(n*4))<1e-6)return kitchenFraction(n)+' cup';const teaspoons=n*({cup:48,tbsp:3,tsp:1}[u]),eighths=Math.round(teaspoons*8);if(Math.abs(teaspoons*8-eighths)>1e-6)return kitchenFraction(n)+' '+u;const tbsp=Math.floor(eighths/24),tsp=(eighths%24)/8;return [tbsp?tbsp+' tbsp':'',tsp?kitchenFraction(tsp)+' tsp':''].filter(Boolean).join(' + ')||'0 '+u}

const uid=()=>crypto.randomUUID();
let chatState={enabled:false,turns:[]},chatDraft='',chatDraftContext=null,chatSending=false,chatEditing=null;
let chatReadSequence=0,chatAppliedSequence=0;
let chatStateNeedsRefresh=false;
let pendingChatOpen=null,openingChat=null;
const chatSends=new Map();
const browserShell=!window.webkit?.messageHandlers?.sunday;
document.documentElement.dataset.client=browserShell?'web':'iphone';
// Only the dedicated Cardio development fixture opts in while the page is on hold.
const cardioPageEnabled=document.documentElement.hasAttribute('data-cardio-page');
const primaryPages=[['chat','Chat'],['today','Today'],['train','Train'],['endurance','Cardio'],['stats','Stats']]
 .filter(([id])=>id!=='endurance'||cardioPageEnabled);
const sitePages=new Set([...primaryPages.map(([id])=>id),'more','goals','food','log','workouts','meals','groceries','health']);
function availablePage(id){return id==='endurance'&&!cardioPageEnabled?'today':id}
function sitePage(){const id=availablePage(new URL(location.href).searchParams.get('view'));return sitePages.has(id)?id:null}
const savedPrimaryView=availablePage(sessionStorage.getItem('sunday-view'));
let data,view=(browserShell&&sitePage())||(primaryPages.some(([id])=>id===savedPrimaryView)?savedPrimaryView:'chat'),tab='nutrition',run,shopping,busy=false,authToken='',authMode='login',googleEnabled=false,nativeBrowserLogin=false;
// Canonical scan/health/goal masses stay in pounds; units are a display/input preference.
const metricUnits=()=>data?.settings?.unit_system==='metric';
const weightUnit=()=>metricUnits()?'kg':'lb',distanceUnit=()=>metricUnits()?'km':'mi';
function weightValue(v,unit='lb'){if(v==null)return null;return Number(v)*(unit==='kg'?2.2046226218488:1)/(metricUnits()?2.2046226218488:1)}
const weightText=(v,unit='lb')=>v==null?'':num(weightValue(v,unit))+' '+weightUnit();
function workoutLoadText(s){
 const load=Number.isFinite(s.weight)?weightText(s.weight,s.weight_unit):'';
 if(s.reps==null)return load;
 return load?load+' × '+num(s.reps):num(s.reps)+' reps';
}
const displayInputWeight=(v,unit='lb')=>v==null?'':Number(weightValue(v,unit).toFixed(3));
const inputWeightLb=v=>Number(v)*(metricUnits()?2.2046226218488:1);
function distanceValue(v,unit='km'){return Number(v)*(unit==='mi'?1.609344:unit==='m'?.001:1)/(metricUnits()?1:1.609344)}
function quantityText(value,unit){if(value==null)return '';const u=String(unit||'').toLowerCase(),mass={lb:453.59237,lbs:453.59237,oz:28.349523125,kg:1000,g:1},volume={ml:1,l:1000,'fl oz':29.5735295625,cup:236.5882365,cups:236.5882365,tbsp:14.78676478125,tsp:4.92892159375};if(mass[u]){const grams=Number(value)*mass[u];return metricUnits()?num(grams>=1000?grams/1000:grams)+' '+(grams>=1000?'kg':'g'):kitchenFraction(grams>=453.59237?grams/453.59237:grams/28.349523125)+' '+(grams>=453.59237?'lb':'oz')}if(metricUnits()&&volume[u]){const ml=Number(value)*volume[u];return num(ml>=1000?ml/1000:ml)+' '+(ml>=1000?'l':'ml')}if(!metricUnits()&&['ml','l'].includes(u))return num(Number(value)*volume[u]/29.5735295625)+' fl oz';if(['cup','cups','tbsp','tsp'].includes(u))return kitchenVolume(value,u);return kitchenFraction(value)+' '+E(unit)}
const btn=(text,action,id='',extra='')=>`<button type="button" class="btn ${extra}" data-action="${action}" data-id="${E(id)}">${text}</button>`;
const field=(label,name,type='text',value='',extra='')=>`<label class="field">${label}<input name="${name}" type="${type}" value="${E(value)}" ${extra}></label>`;
const dateLabel=d=>new Date(d+'T12:00:00').toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'});
let toastTimer;const quickLogs=new Map(),removedPlans=new Map();
let stateEpoch=0,stateLoadedAt=0,navigationRefresh=null;const pagePositions=new Map();
function toast(t,error=false,undoId=null,undoAction='undo-meal'){clearTimeout(toastTimer);$('#toast').innerHTML=`<span>${E(t)}</span>${undoId?btn('Undo',undoAction,undoId,'small toast-undo'):''}`;$('#toast').className='visible'+(error?' error':'');toastTimer=setTimeout(()=>$('#toast').className='',undoId?15000:6500)}
async function request(path,body,etag){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),10000);
 try{
  const options={credentials:'same-origin',signal:controller.signal};
  if(body!==undefined)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  else if(etag)options.headers={'If-None-Match':etag};
  const r=await fetch(path,options);
  if(etag&&r.status===304)return null;
  const j=await r.json();
  if(!r.ok){const e=new Error(j.error||'Could not connect');e.status=r.status;e.confirmed=r.status<500;throw e}
  if(path==='/api/chat')j.etag=r.headers?.get?.('ETag');
  return j;
 }finally{clearTimeout(timeout)}
}
async function action(action,args={},write=true){if(!navigator.onLine)throw new Error('Reconnect before saving. Nothing has been queued.');if(!write)return (await request('/api/action',{action,args})).result;
 stateEpoch++;stateLoadedAt=0;
 const stored=sessionStorage.getItem('sunday-pending');let p=stored?JSON.parse(stored):null;
 if(p&&(p.action!==action||JSON.stringify(p.original)!==JSON.stringify(args)))throw new Error('A previous save is unconfirmed. Use Retry save before making another change.');
 p=p||{action,original:args,args:{...args,request_id:uid()}};sessionStorage.setItem('sunday-pending',JSON.stringify(p));
 try{const r=await request('/api/action',{action:p.action,args:p.args});sessionStorage.removeItem('sunday-pending');return r.result}catch(e){if(e.confirmed)sessionStorage.removeItem('sunday-pending');throw e}}
function adoptState(fresh,fromCache=false){
 if(data&&data.account.id!==fresh.account.id){chatStateNeedsRefresh=false;run=null;chatState={enabled:false,turns:[]};chatDraft='';chatEditing=null;sessionStorage.removeItem('sunday-pending');workoutMonth=null;workoutDay=null;pagePositions.clear();workoutSheetExpanded=false;workoutSheetScroll=0}
 data=overlayOfflineWorkouts(fresh);
 if(typeof fresh.chat_enabled==='boolean'&&fresh.chat_enabled!==chatState.enabled){
  chatState.enabled=fresh.chat_enabled;
  delete chatState.etag;
 }
 const openWeek=$('#modal[open] #target-week');
 if(openWeek){
  if(openWeek.dataset.account===data.account.id)showTargetWeek(openWeek.dataset.start);
  else closeDialog($('#modal'));
 }
 if(!fromCache){
  queueMicrotask(()=>{chatNotificationCommand('status');void window.sundayEndurance?.sync()});
  cacheOfflineState(data);
  publishWatchToday();
 }
 stateLoadedAt=fromCache?0:Date.now();restoreChatDraft();run=data.runs.find(r=>r.run_id===run?.run_id)||data.runs.find(r=>r.status!=='received')||null;
}
function showReplyPreview(turn,atEnd=true){
 if(turn?.assistant&&$('#app').firstElementChild?.dataset.previewTurn!==turn.id){
  $('#app').innerHTML=`<div class="shell chat-shell" data-preview-turn="${E(turn.id)}" aria-busy="true"><header class="app-header"><span class="brand">Sunday</span></header><main class="main"><section class="chat-thread" aria-label="Conversation"><article class="chat-turn"><div class="chat-assistant"><div class="chat-markdown">${chatMarkdown(turn.assistant)}</div></div></article></section></main></div>`;
  if(atEnd)watchChatPosition({atEnd:true});
 }
}
function showOpeningChat(){
 if(data||!openingChat||openingChat.epoch!==stateEpoch)return;
 const {history,sequence}=openingChat;
 const notified=pendingChatOpen?.account===history.account_id;
 if(view!=='chat'&&!notified)return;
 const cached=readLocalJSON(offlineCacheKey);
 if(cached?.account?.id!==history.account_id){
  if(cached)localStorage.removeItem(offlineCacheKey);
  // Even a fresh WebView can display the authenticated reply while its first dashboard loads.
  const turn=notified&&history.turns.find(row=>row.id===pendingChatOpen.turn_id&&row.status==='complete');
  showReplyPreview(turn,turn===history.turns.at(-1));
  return;
 }
 if(notified)selectNotificationChat();
 adoptState(cached,true);
 adoptChatHistory(history,sequence,false);
 render();
}
async function refresh(openingOptions=null){
 const epoch=++stateEpoch,chatSequence=++chatReadSequence;
 const native=window.webkit?.messageHandlers?.sunday;
 const wantsChat=view==='chat'||(openingOptions&&native);
 const loadChat=Promise.all([wantsChat?request('/api/chat'):null,openingOptions]).then(([chat])=>{
  if(openingOptions&&chat?.account_id&&!nativeBrowserLogin&&!data&&epoch===stateEpoch){
   openingChat={history:chat,sequence:chatSequence,epoch};
   showOpeningChat();
   // The installed wrapper replays a tap once it knows the signed-in account.
   native?.postMessage({action:'chatNotifications',kind:'status',account:chat.account_id});
  }
  return chat;
 });
 let fresh,chat,openingTimer;
 const dashboard=Promise.all([request('/api/state'),openingOptions]).then(([state])=>{
  // Keep the composer usable if history is slower than the signed-in dashboard.
  if(openingOptions&&wantsChat&&!nativeBrowserLogin&&!data&&epoch===stateEpoch){
   openingTimer=setTimeout(()=>{
    if(data||epoch!==stateEpoch||pendingChatOpen)return;
    adoptState(state);
    chatOutbox().forEach(addQueuedChatTurn);
    render();
   },400);
  }
  return state;
 });
 try{[fresh,chat]=await Promise.all([dashboard,loadChat.catch(error=>{
  if(error.status===401||error.status===403)throw error;
  return null;
 })])}
 catch(error){if(epoch===stateEpoch)stateEpoch++;throw error}
 finally{clearTimeout(openingTimer);if(openingChat?.epoch===epoch)openingChat=null}
 if(epoch!==stateEpoch)return;
 if(nativeBrowserLogin){location.replace('/auth/native/finish');return}
 if(pendingChatOpen?.account===fresh.account.id)selectNotificationChat();
 else pendingChatOpen=null;
 const alreadyShown=data?.account.id===fresh.account.id&&chatAppliedSequence>=chatSequence;
 adoptState(fresh);
 if(chat&&(!chat.account_id||chat.account_id===fresh.account.id)){
  if(!alreadyShown)adoptChatHistory(chat,chatSequence);
  // The parallel dashboard read may predate a save already visible in the early conversation.
  else if(openingOptions&&chat.turns.some(turn=>turn.saved))chatStateNeedsRefresh=true;
 }else if(!chat&&wantsChat)chatOutbox().forEach(addQueuedChatTurn);
 const editing=alreadyShown&&($('#modal')?.open||(view!=='chat'&&document.querySelector('.main :is(input,textarea,select):focus')));
 if(!editing)render();
 if(chatStateNeedsRefresh)await refreshChatSavedState();
 if(workoutOutbox().length||templateUpdates().some(o=>o.choice==='update'))void flushOfflineWorkouts();
 if(typeof getMovements==='function'&&navigator.onLine)void getMovements().catch(()=>{});
}
// Keep a stable reading anchor as photos, fonts and the keyboard change layout.
let chatWasHidden=false;
const chatScroll={thread:null,position:null,observer:null,height:0,viewport:0,top:0};
function readChatPosition(thread){
 const top=thread.getBoundingClientRect().top;
 const anchor=[...thread.children].find(el=>el.getBoundingClientRect().bottom>top);
 return {top:thread.scrollTop,atEnd:thread.scrollHeight-thread.scrollTop-thread.clientHeight<80,turn:anchor?.dataset.turnId,offset:anchor?anchor.getBoundingClientRect().top-top:0};
}
function currentChatPosition(){
 const thread=$('.chat-thread');if(!thread)return pagePositions.get('chat')||{atEnd:true};
 // A size change is not a deliberate scroll into history.
 if(thread===chatScroll.thread&&chatScroll.position&&(thread.scrollHeight!==chatScroll.height||thread.clientHeight!==chatScroll.viewport))return chatScroll.position;
 return readChatPosition(thread);
}
function updateChatJumpButton(){const thread=chatScroll.thread,button=$('.chat-jump-bottom');if(button&&thread)button.hidden=thread.scrollHeight-thread.scrollTop-thread.clientHeight<80}
function restoreChatPosition(position=chatScroll.position){
 const thread=chatScroll.thread;if(!thread?.isConnected||!position)return;
 chatScroll.position=position;
 if(position.atEnd)thread.scrollTop=thread.scrollHeight;
 else{
  const anchor=[...thread.children].find(el=>el.dataset.turnId===position.turn);
  thread.scrollTop=anchor?thread.scrollTop+anchor.getBoundingClientRect().top-thread.getBoundingClientRect().top-position.offset:position.top||0;
 }
 chatScroll.height=thread.scrollHeight;chatScroll.viewport=thread.clientHeight;chatScroll.top=thread.scrollTop;updateChatJumpButton();
}
function watchChatPosition(position){
 chatScroll.observer?.disconnect();chatScroll.thread=$('.chat-thread');chatScroll.position=position;
 const thread=chatScroll.thread;if(!thread)return;
 restoreChatPosition(position);
 thread.onscroll=()=>{
  if(thread!==chatScroll.thread)return;
  if(thread.scrollHeight!==chatScroll.height||thread.clientHeight!==chatScroll.viewport){restoreChatPosition();return}
  if(Math.abs(thread.scrollTop-chatScroll.top)<1)return;
  chatScroll.position=readChatPosition(thread);chatScroll.top=thread.scrollTop;updateChatJumpButton();
 };
 chatScroll.observer=new ResizeObserver(()=>restoreChatPosition());
 chatScroll.observer.observe(thread);for(const turn of thread.children)chatScroll.observer.observe(turn,{box:'border-box'});
}
function rememberPagePosition(){const thread=$('.chat-thread');pagePositions.set(view,view==='chat'&&thread?currentChatPosition():{top:$('.shell:not(.chat-shell)>.main')?.scrollTop||0})}
function restorePagePosition(){const saved=pagePositions.get(view),thread=$('.chat-thread');if(view==='chat'&&thread){if(saved)restoreChatPosition(saved)}else{const main=$('.shell:not(.chat-shell)>.main');if(main)main.scrollTop=saved?.top||0}}
async function refreshNavigation(){
 if(navigationRefresh||Date.now()-stateLoadedAt<10000)return;
 const account=data?.account.id,epoch=stateEpoch;
 navigationRefresh=request('/api/state');
 try{const fresh=await navigationRefresh;
  if(!data||data.account.id!==account||fresh.account.id!==account||epoch!==stateEpoch||busy)return;
  const changed=JSON.stringify(fresh)!==JSON.stringify(data);adoptState(fresh);
  // Do not replace a form, open sheet, or active save with a background response.
  if(changed&&!busy&&!$('#modal')?.open&&!document.querySelector('.main input:focus,.main textarea:focus,.main select:focus')&&!['more','training','train'].includes(view)){rememberPagePosition();render();restorePagePosition()}
 }catch{/* Keep the loaded page usable on a slow or interrupted connection. */}finally{navigationRefresh=null}
}
function recordSitePage(){
 if(!browserShell||nativeBrowserLogin||!sitePages.has(view)||history.state?.sundayPage===view)return;
 const url=new URL(location.href);
 if(view==='chat')url.searchParams.delete('view');else url.searchParams.set('view',view);
 const previous=history.state?.sundayPage;
 const state={...history.state,sundayPage:view};
 if(sitePages.has(previous))history.pushState(state,'',url);else history.replaceState(state,'',url);
}
window.addEventListener('popstate',()=>{
 if(browserShell&&data){const page=sitePage()||'chat';if(page!==view)navigate(page);else if(!sitePages.has(history.state?.sundayPage))recordSitePage()}
});
function navigate(id){
 id=availablePage(id==='training'?'train':id);
 captureChatDraft();
 if(view==='chat'&&id!=='chat'&&chatDraftContext&&!chatDraft.trim()&&!chatPhotos.length&&!chatEditing){chatDraftContext=null;persistChatDraft()}
 rememberPagePosition();dismissChatKeyboard();closeDialog($('#modal'));view=id;sessionStorage.setItem('sunday-view',id);
 render({chatEnd:id==='chat'});
 if(id!=='chat')restorePagePosition();
 void refreshNavigation();void syncChat();
}

function openChatDraft(context){
 captureChatDraft();
 const empty=!chatDraft.trim()&&!chatPhotos.length&&!chatEditing;
 if(empty){chatDraftContext=context;persistChatDraft()}
 navigate('chat');
 const input=$('#chat-message');
 if(input){input.focus({preventScroll:true});if(empty)input.setSelectionRange(input.value.length,input.value.length);sizeComposer()}
}

function modal(title,body){$('#modal').classList.remove('navigation-drawer','template-sheet');setDialogContent($('#modal'),`<div class="modal-head"><h2 id="modal-title" tabindex="-1" autofocus>${E(title)}</h2><button type="button" class="modal-close" data-action="close" aria-label="Close">×</button></div>${body}`);showDialog($('#modal'))}
// One action-sheet surface for contextual menus, independent of the editor underneath.
const menuPaths={link:'m10 13 4-4 M8 16l-2 2a4 4 0 0 1-5-5l5-5a4 4 0 0 1 5 0 M16 8l2-2a4 4 0 0 1 5 5l-5 5a4 4 0 0 1-5 0',plus:'M12 5v14 M5 12h14',play:'m9 5 11 7-11 7Z',edit:'m16 3 5 5-12 12-6 1 1-6Z M14 5l5 5',folder:'M3 6h7l2 3h9v11H3Z M3 6V4h7l2 2h9v3',trash:'M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7',up:'m6 14 6-6 6 6',down:'m6 10 6 6 6-6',check:'m5 12 4 4L19 6'};
function menuIcon(name){return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${menuPaths[name]||menuPaths.edit}"/></svg>`}
function actionMenu(title,body){
 let d=$('#action-sheet');if(!d){d=document.createElement('dialog');d.id='action-sheet';d.setAttribute('aria-labelledby','action-sheet-title');document.body.append(d)}
 d.className=body.includes('action-menu-note')?'context-menu has-note':'context-menu';
 setDialogContent(d,`<h2 id="action-sheet-title" tabindex="-1" autofocus>${E(title)}</h2><div class="action-menu">${body}</div><button type="button" class="action-sheet-cancel">Close</button>`);
 if(!d.open)showDialog(d);else $('#action-sheet-title').focus({preventScroll:true});
 positionContextMenu(d);
}
document.addEventListener('click',e=>{
 const sheet=e.target.closest('#action-sheet');if(sheet&&e.target.closest('button')&&!e.target.closest('[data-menu-stay]'))closeDialog(sheet);
 const summary=e.target.closest('.template-options>summary');if(!summary)return;e.preventDefault();const options=summary.parentElement;options.open=false;
 const body=options.querySelector('div').cloneNode(true);for(const b of body.querySelectorAll('button')){const a=b.dataset.template||b.dataset.training||'';const icon=b.dataset.setTools==='superset'?'link':b.dataset.setTools==='warmup-add'?'plus':a.includes('remove')?'trash':a.includes('up')?'up':'down';if(icon==='trash')b.classList.add('is-destructive');b.innerHTML=menuIcon(icon)+`<span>${E(b.textContent)}</span>`}
 actionMenu(summary.getAttribute('aria-label')?.replace(/^Options for /,'')||'Exercise',body.innerHTML);
},true);

function login(username=''){ publishWatchToday(true);closeDialog($('#workout-sheet'));
 if(window.webkit?.messageHandlers?.sunday){$('#app').innerHTML=`<main class="login native-login"><img src="/icon.svg" width="64" height="64" alt=""><h1>Sunday</h1>${btn('Sign in','native-login')}<p class="form-error" id="auth-error" role="alert"></p></main>`;return}
 const setup=authMode==='setup', creating=setup||authMode==='signup', resetting=authMode==='reset';
 const newPassword=creating||resetting;
 const title=setup?'Set up your account':resetting?'Reset password':creating?'Create account':'Sign in';
 const usernameInput=field('Sunday username','username','text',username,'required autocomplete="username" autocapitalize="none" spellcheck="false"'+(creating?' maxlength="64" pattern="[a-zA-Z0-9_.\\-]{3,64}"':''));
 const passwordInput=field(newPassword?'New password':'Password','password','password','',newPassword?'required minlength="12" maxlength="1024" autocomplete="new-password"':'required autocomplete="current-password"');
 const codeInput=resetting?field('Reset code','code','text','','required maxlength="64" autocomplete="one-time-code" autocapitalize="characters" spellcheck="false"'):'';
 const help=resetting?'<p class="auth-help">On a signed-in device, open Account → Password reset code. If you’re signed out everywhere, ask your Sunday administrator for a code.</p>':'';
 const confirm=newPassword?'<p class="auth-help">12 characters minimum</p>'+field('Confirm password','confirm','password','','required minlength="12" maxlength="1024" autocomplete="new-password"'):'';
 const switchMode=(label,mode)=>btn(label,'auth-switch',mode,'secondary');
 $('#app').innerHTML=`<main class="login"><img src="/icon.svg" width="64" height="64" alt="Sunday"><h1>${title}</h1>${googleEnabled&&!resetting?btn('Continue with Google','google','','secondary google-signin'):''}
 <form data-form="auth">${usernameInput}${creating?'<p class="auth-help">3–64 characters · a–z, 0–9, . _ -</p>':''}${codeInput}${help}${passwordInput}${confirm}
 ${resetting?'<p class="auth-help">Resetting signs out your other devices.</p>':''}<p class="form-error" id="auth-error" role="alert"></p><button class="btn">${setup?'Open my records':title}</button></form>
 ${setup?'':`<div class="auth-switch">${authMode==='login'?switchMode('Forgot password?','reset')+switchMode('Create account','signup'):switchMode('Back to sign in','login')}</div>`}</main>`}

function cards(recipes,select=false,titleOpensRecipe=false){return `<div class="recipe-grid">${recipes.map(r=>{const m=run?.meals.find(m=>m.recipe_id===r.recipe_id);return `<article class="recipe-entry ${select&&m?'selected':''}" data-search="${E((r.recipe_id+' '+r.name).toLowerCase())}"><div class="list-row">${titleOpensRecipe?'':`<span class="recipe-num">${E(r.recipe_id)}</span>`}<div class="grow"><h3>${titleOpensRecipe?`<button type="button" class="meal-title-button" data-action="${r._plan?'planned-detail':'recipe'}" data-id="${E(r._plan?r._plan.date+':'+r._plan.slot:r.recipe_id)}">${E(r.name)}</button>`:E(r.name)}</h3><div class="recipe-meta">${titleOpensRecipe?'':E(r.time)+' · '}${foodNumber(r.calories,'calories')} cal · ${foodNumber(r.protein)}g protein${!r._plan&&r.yield>1?' per serving':''}</div></div></div><div class="recipe-actions">${titleOpensRecipe?'':btn('Recipe','recipe',r.recipe_id,'secondary small')}${select?`${m?`<span>${servingCount(m.servings)}</span>${btn('−','less',r.recipe_id,'secondary small')}`:''}${btn(m?'+':'Add to plan','add',r.recipe_id,'small')}`:`${btn(!r._plan&&r.yield>1?'Ate 1 serving':'Just ate this',r._plan?'planned-eat':'quick-meal',r._plan?r._plan.date+':'+r._plan.slot:r.recipe_id,'small')}${titleOpensRecipe?'':btn('Date / portions','log',r.recipe_id,'secondary small')}`}</div></article>`}).join('')}</div>`}
const navIcon=k=>`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${{today:'<rect x="4" y="5" width="16" height="16" rx="3"/><path d="M8 3v4m8-4v4M4 10h16"/><circle cx="12" cy="15" r="1"/>',chat:'<path d="M20 11a8 8 0 0 1-8 8H5l-3 3V11a9 9 0 0 1 18 0Z"/><path d="M7 10h8m-8 4h5"/>',train:'<path d="m4 8 4-4m8 16 4-4M2 6l4-4m12 20 4-4M6 10l4-4m4 12 4-4m-10-6 8 8"/>',endurance:'<path d="M3 6h4l1.5 4 4 2 5.5 1a3.5 3.5 0 0 1 3 3.5V19H3a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z"/><path d="M2 16h19M9 10l-1 2m4-1-1 2"/>',stats:'<path d="M4 4v16h16M8 15l4-5 4 2 4-7"/>',more:'<circle cx="12" cy="8" r="3.5"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',menu:'<path d="M4 6h16M4 12h16M4 18h16"/>'}[k]}</svg>`;
function pageNavigation(){const active=view==='training'?'train':view;return `<nav class="page-tabs" aria-label="Main navigation">${primaryPages.map(([id,label])=>`<button type="button" data-action="nav" data-id="${id}" aria-label="${label}" title="${label}" ${active===id?'aria-current="page"':''}>${navIcon(id)}<span class="tab-label">${E(label)}</span></button>`).join('')}</nav>`}
function keyboardDownIcon(){return '<svg class="keyboard-down-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="12" rx="2"/><path d="M7 7h.01M11 7h.01M15 7h.01M7 11h10M9 19l3 3 3-3"/></svg>'}
function render(options={}){if(!data)return;recordSitePage();publishWatchToday();const restoreMain=view==='chat'?()=>{}:captureScrollPositions(document.querySelector('.main')||document.createElement('div'),null,false);const chatPosition=view==='chat'?(options.chatEnd?{atEnd:true}:$('.chat-shell')?.dataset.account===data.account.id?currentChatPosition():{atEnd:true}):null;chatScroll.observer?.disconnect();const pendingSunny=new Set([...document.querySelectorAll('.chat-turn:has(.pending-reply)')].map(el=>el.dataset.turnId));applyTheme(data.settings.theme);chatSending=chatUploading||chatState.turns.some(t=>t.status==='pending'||t.status==='queued');
 const shellHTML=`<div class="shell ${view==='chat'?'chat-shell':''}"><header class="app-header"><a class="brand" href="${browserShell?'/?view=chat':'/'}" data-action="nav" data-id="chat">Sunday</a><div class="header-tools">${view==='chat'?`<button type="button" class="keyboard-dismiss" aria-label="Hide keyboard" title="Hide keyboard">${keyboardDownIcon()}</button>`:''}<button type="button" data-action="nav" data-id="more" aria-label="Account" title="Account" ${view==='more'?'aria-current="page"':''}>${navIcon('more')}</button></div></header><main class="main ${view==='today'?'today-page':''}">${!navigator.onLine?'<p class="notice">You’re offline.</p>':''}${sessionStorage.getItem('sunday-pending')?`<p class="notice">A save needs confirmation. ${btn('Retry save','retry','','small')}</p>`:''}${({goals:goalsView,today:todayView,food:foodLogView,log:logView,train:trainingView,endurance:enduranceView,stats:statsView,training:trainingView,workouts:workoutsView,meals:mealsView,groceries:groceryView,health:healthView,chat:chatView,more:moreView}[view])()}</main>${workoutResumeBar()}${pageNavigation()}</div>`;
 if(!patchChatSurface(shellHTML))$('#app').innerHTML=shellHTML;
 document.querySelectorAll('.chat-turn[data-status="complete"]').forEach(el=>{if(pendingSunny.has(el.dataset.turnId)){const sunny=el.querySelector('.sunny');if(sunny){sunny.classList.add('sunny-arriving');sunny.addEventListener('animationend',function arrived(e){if(e.target!==sunny)return;sunny.classList.remove('sunny-arriving');sunny.removeEventListener('animationend',arrived)})}}});
 if(view==='chat')$('.chat-shell').dataset.account=data.account.id;
 updateChatViewport();
 const slider=$('.weekly-slider');if(slider){const slides=[...slider.children];const index=Math.max(0,slides.findIndex(el=>el.getAttribute('aria-label')==='Week of '+(trendWeek||weekStart(data.today))));slider.scrollLeft=slides[index].offsetLeft-slides[0].offsetLeft;slider.addEventListener('scroll',()=>{if(!slider.isConnected||!slider.clientWidth)return;const i=Math.max(0,Math.min(slides.length-1,Math.round(slider.scrollLeft/slider.clientWidth))),slide=slides[i];if(slide)trendWeek=slide.getAttribute('aria-label').slice(8)},{passive:true})}
 if(view==='chat'){const thread=$('.chat-thread');thread.onclick=dismissKeyboardFromThread;sizeComposer();}watchChatPosition(chatPosition);
 syncSunnyLife();
 const resume=$('.workout-resume');if(!liveWorkout())resume?.remove();else if(!resume)$('.shell>.page-tabs')?.insertAdjacentHTML('beforebegin',workoutResumeBar());
 restoreMain();
 syncWorkoutSheet();
 focusNotificationReply();
 if(workoutSheetExpanded&&liveWorkout())getMovements().then(refreshLivePrevious).catch(()=>{});
}
function todayProjection(state,daily){const meals=(state.plans||[]).flatMap(p=>p.meals||[]).filter(m=>m.date===state.today&&m.status==='planned');if(!meals.length)return null;const totals={};for(const [key,recipeKey] of [['calories','calories'],['protein_g','protein']]){let total=Number(daily[key]??0);for(const meal of meals){const recipe=meal.recipe_override||state.recipes.find(r=>r.recipe_id===meal.recipe_id),value=recipe?.[recipeKey],servings=meal.servings??1;if(value==null||!Number.isFinite(Number(value))||!Number.isFinite(Number(servings))||Number(servings)<=0){total=null;break}total+=Number(value)*Number(servings)}totals[key]=total}return totals}
function dateTarget(row,allowance){
 if(!row)return {};
 const values={};
 if(row.protein_goal_g!=null)values.protein_goal_g=row.protein_goal_g;
 const base=row.calorie_goal??row.food_budget_cal;
 const shared=allowance?.dates.includes(row.date);
 const calories=shared?Number(base??row.base_calories??0)+allowance.calories/allowance.dates.length:base;
 if(calories!=null)values.calorie_goal=calories;
 return values;
}
function targetsOn(source,day){
 const row=source.nutrition_targets?.days?.[day];
 return {...source.settings,...(row?dateTarget({...row,date:day},row.shared_allowance):{})};
}
function targetDate(day){return new Date(day+'T12:00:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'})}
function targetDateSpan(dates){
 if(dates.length===1)return targetDate(dates[0]);
 if(dates.every((day,i)=>!i||day===shiftDay(dates[i-1],1)))return targetDate(dates[0])+' – '+targetDate(dates.at(-1));
 return dates.map(targetDate).join(', ');
}
function targetAmounts(row){
 const amounts=[];
 if(row.calorie_goal!=null)amounts.push(foodNumber(row.calorie_goal,'calories')+' cal');
 if(row.protein_goal_g!=null)amounts.push(foodNumber(row.protein_goal_g)+' g protein');
 return amounts.join(' · ');
}
function targetPlanRows(plan){
 if(plan.remove)return '<p>Remove temporary targets</p>';
 if(plan.rolling||plan.day_status){
  const rule=plan.rolling,lines=[];
  if(rule){
   lines.push(weekRangeLabel(rule.week_start));
   lines.push(rule.daily_offset!=null?foodNumber(rule.daily_offset,'calories')+' cal/day vs maintenance':foodNumber(rule.average_calories,'calories')+' cal/day');
   if(rule.daily_calories!=null)lines.push(foodNumber(rule.daily_calories,'calories')+' cal on other days'+(rule.from_date?' from '+targetDate(rule.from_date):''));
   lines.push(rule.priority_date?'Rollover to '+targetDate(rule.priority_date):'Rollover across remaining days');
  }
  if(plan.day_status)lines.push((plan.day_status.finished?'Finish calorie log · ':'Reopen calorie log · ')+targetDate(plan.day_status.date));
  return lines.map(line=>'<p>'+E(line)+'</p>').join('');
 }
 const groups=[];
 for(const row of [...plan.days].sort((a,b)=>a.date.localeCompare(b.date))){
  const amounts=targetAmounts(dateTarget(row,plan.shared_allowance)),last=groups.at(-1);
  if(last&&last.amounts===amounts&&shiftDay(last.days.at(-1),1)===row.date)last.days.push(row.date);
  else groups.push({days:[row.date],amounts});
 }
 return groups.map(group=>`<div class="list-row"><div class="grow"><span>${E(targetDateSpan(group.days))}</span><p>${E(group.amounts)}</p></div></div>`).join('');
}
function weekRangeLabel(start){
 const end=shiftDay(start,6),format=new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
 return format.formatRange(new Date(start+'T12:00:00Z'),new Date(end+'T12:00:00Z'));
}
function weekTargetValue(value,kind,temporary,unit=''){
 if(value==null)return '—';
 const text=foodNumber(value,kind)+unit;
 return temporary?`<span class="target-week-override"><span class="sr-only">Temporary target: </span>${text}</span>`:text;
}
function nutritionDayClosed(source,day){
 if(day!==source.today)return day<source.today;
 const id=source.nutrition_targets?.days?.[day]?.rolling_plan_id;
 return Boolean(id&&source.nutrition_targets.plans?.some(plan=>plan.id===id&&plan.finished_date===day));
}
function weekCalories(day,override,targets){
 const plan=override.rolling_plan_id&&data.nutrition_targets?.plans?.find(p=>p.id===override.rolling_plan_id);
 if(nutritionDayClosed(data,day)){
  const actual=data.daily.find(row=>row.day===day)?.calories;
  if(actual==null)return '<small>No log</small>';
  return '<small class="target-week-logged">Logged</small> '+foodNumber(actual,'calories');
 }
 const custom=dateTarget({...override,date:day},override.shared_allowance);
 const carry=Math.round((override.carry_calories||0)/5)*5;
 const rollover=carry?(carry>0?'+':'−')+foodNumber(Math.abs(carry),'calories')+' rollover':plan?.rolling?.priority_date===day?'Rollover':'';
 return weekTargetValue(targets.calorie_goal,'calories',custom.calorie_goal!=null)+(rollover?'<small>'+E(rollover)+'</small>':'');
}
function targetWeekRow(day){
 const override=data.nutrition_targets?.days?.[day]||{},targets=targetsOn(data,day);
 const calories=weekCalories(day,override,targets);
 const date=new Date(day+'T12:00:00Z'),label=date.toLocaleDateString('en-US',{weekday:'short',timeZone:'UTC'})+' '+date.getUTCDate();
 const today=day===data.today,protein=weekTargetValue(targets.protein_goal_g,'protein',override.protein_goal_g!=null,' g');
 return `<tr><th scope="row"${today?' aria-current="date"':''}>${label}${today?' <small>Today</small>':''}</th><td>${calories}</td><td>${protein}</td></tr>`;
}
function showTargetWeek(start){
 const week=$('#target-week'),days=Array.from({length:7},(_,i)=>shiftDay(start,i));
 week.dataset.start=start;
 week.dataset.account=data.account.id;
 week.querySelector('[data-week-range]').textContent=weekRangeLabel(start);
 week.querySelector('tbody').innerHTML=days.map(targetWeekRow).join('');
 const hasOverrides=days.some(d=>data.nutrition_targets?.days?.[d]);
 const rolling=(data.nutrition_targets?.plans||[]).filter(p=>p.rolling&&days.some(day=>data.nutrition_targets.days[day]?.rolling_plan_id===p.id));
 week.querySelector('[data-rolling-budget]').innerHTML=rolling.map(p=>{
  const offset=p.rolling.daily_offset;
  const average=offset==null?foodNumber(p.weekly_calories/7,'calories')+' cal/day':offset===0?'Maintenance':foodNumber(Math.abs(offset),'calories')+' cal/day '+(offset<0?'below':'above')+' maintenance';
  return '<div><span>Weekly budget<small>'+average+'</small></span><span>'+foodNumber(p.weekly_calories,'calories')+' cal</span></div>';
 }).join('');
 const current=days.includes(data.today)&&rolling.find(p=>data.nutrition_targets.days[data.today]?.rolling_plan_id===p.id);
 const finish=week.querySelector('[data-action="target-day-status"]');
 finish.hidden=!current;
 if(current){
  finish.dataset.id=current.id;
  finish.dataset.day=data.today;
  const finished=current.finished_date===data.today;
  finish.textContent=finished?'Reopen calorie log':'Finish calorie log';
  finish.disabled=!finished&&data.daily.find(d=>d.day===data.today)?.calories==null;
 }
 week.querySelector('[data-target-legend]').hidden=!week.querySelector('tbody .target-week-override')||Boolean(current);
 const chat=week.querySelector('[data-action="target-chat"]');
 chat.textContent=hasOverrides?'Adjust in chat':'Set dates in chat';
 chat.dataset.id=start;
}
function targetPlanDialog(){
 modal('Weekly targets',`<section id="target-week"><nav class="target-week-nav" aria-label="Target weeks"><button type="button" data-action="target-week" data-id="-7" aria-label="Previous week">‹</button><span data-week-range aria-live="polite"></span><button type="button" data-action="target-week" data-id="7" aria-label="Next week">›</button></nav><div class="target-week-budget" data-rolling-budget></div><table class="target-week-table" aria-label="Daily nutrition targets"><thead><tr><th scope="col">Day</th><th scope="col">Calories</th><th scope="col">Protein</th></tr></thead><tbody></tbody></table><footer class="target-week-footer"><small data-target-legend>Temporary target</small>${btn('Finish calorie log','target-day-status','','small secondary')}${btn('Adjust in chat','target-chat','','small secondary')}</footer></section>`);
 showTargetWeek(weekStart(data.today));
}
function todayStat(label,key,goalKey,unit,daily,projection){
 const isCalories=key==='calories',isProtein=key==='protein_g';
 const display=key==='sleep_hours'?num:v=>foodNumber(v,key);
 const targets=targetsOn(data,data.today),goal=Number(targets[goalKey])||0;
 const hasGoal=goal>0||(isCalories&&targets[goalKey]===0);
 const actual=daily[key],total=projection?.[key],forecast=total!=null&&key!=='sleep_hours';
 const width=v=>Math.max(0,Math.min(100,v/goal*100));
 const bar=goal>0?`<svg class="stat-projection-bar" viewBox="0 0 100 4" preserveAspectRatio="none" role="img" aria-label="${label}: ${display(actual??0)}${forecast?` eaten, ${display(total)} including planned meals`:''}, goal ${display(goal)}"><rect class="stat-bar-track" width="100" height="4"/>${forecast?`<rect class="stat-planned-fill" width="${width(total)}" height="4"/>`:''}<rect class="stat-eaten-fill" width="${width(actual??0)}" height="4"/></svg>`:'';
 const difference=goal-total;
 let status='';
 if(forecast&&hasGoal){
  if(isProtein)status=difference>0?`${difference<0.5?'&lt;1':display(difference)} g short`:'Goal met';
  else{
   const amount=Math.abs(difference),text=amount>0&&amount<2.5?'&lt;5':display(amount);
   status=`${text} cal ${difference>=0?'left':'over'}`;
  }
 }
 const goalText=hasGoal?' / '+display(goal)+(isProtein?'+':''):'';
 const value=actual==null?'':`${display(actual)}<small>${unit}${goalText}</small>`;
 const projected=forecast?`<span class="stat-forecast"><span>${display(total)}${isProtein?' g':''} projected</span>${status?`<span class="stat-forecast-status${isCalories&&difference<0?' over-goal':''}">${status}</span>`:''}</span>`:'';
 const chevron=isCalories?'<span class="day-stat-chevron" aria-hidden="true">›</span><span class="sr-only">, view weekly targets</span>':'';
 const content=`<span class="stat-label">${label}${chevron}</span><strong class="stat-value">${value}</strong>${bar}${projected}`;
 return isCalories?`<button type="button" class="day-stat day-stat-target" data-action="target-plan" aria-haspopup="dialog">${content}</button>`:`<div class="day-stat">${content}</div>`;
}
function todayFood(){
 const rawDaily=data.daily.find(d=>d.day===data.today)||{};
 const daily={...rawDaily,calories:rawDaily.calories??0,protein_g:rawDaily.protein_g??0};
 const planned=(data.plans||[]).flatMap(p=>p.meals).filter(m=>m.date===data.today&&m.status==='planned').map(m=>{const r=m.recipe_override||data.recipes.find(r=>r.recipe_id===m.recipe_id);return r?{...r,_plan:m,calories:r.calories*m.servings,protein:r.protein*m.servings}:null}).filter(Boolean);
 return {daily,planned};
}
let lastWatchToday;
function publishWatchToday(signedOut=false){
 if(!window.sundayNativeWatch)return;
 const native=window.webkit?.messageHandlers?.sunday;
 if(!native)return;
 let snapshot=null;
 if(!signedOut){
  const {daily,planned}=todayFood(),training=pathScheduledWorkout(),run=window.sundayEndurance?.todaySummary();
  const projection=todayProjection(data,daily);
  const targets=targetsOn(data,data.today);
  const progress=(key,goal)=>targets[goal]>0?{actual:(daily[key]||0)/targets[goal],planned:projection?.[key]==null?null:projection[key]/targets[goal]}:null;
  snapshot={timeZone:data.settings.timezone||'UTC',sleepGoal:data.settings.sleep_goal_hours>0?num(data.settings.sleep_goal_hours):null,calorieProgress:progress('calories','calorie_goal'),proteinProgress:progress('protein_g','protein_goal_g'),sleepProgress:progress('sleep_hours','sleep_goal_hours'),
   suggestedRoutine:training?.status==='workout'?training.routine_id:null,account:data.account.id,day:data.today,dark:data.settings.theme==='evil-winter',
   calories:foodNumber(daily.calories,'calories'),protein:foodNumber(daily.protein_g),sleep:daily.sleep_hours==null?null:num(daily.sleep_hours),
   calorieGoal:targets.calorie_goal!=null?foodNumber(targets.calorie_goal,'calories'):null,
   proteinGoal:targets.protein_goal_g>0?foodNumber(targets.protein_goal_g):null,
   meals:planned.map(r=>r.name),lifting:training?(training.status==='upcoming'?'Starts '+dateLabel(training.start_date):training.name):null,
   run:run?[run.label,run.detail].filter(Boolean).join(' · '):null};
 }
 const signature=JSON.stringify(snapshot);
 if(signature!==lastWatchToday){lastWatchToday=signature;native.postMessage({action:'watchToday',snapshot})}
 if(!signedOut)publishWatchLibrary();else {watchLibraryData=null;watchLibrarySignature=null}
}
function servingCount(value){return num(value)+(value===1?' serving':' servings')}
function batchServingsMade(batch){return data.events?.find(e=>e.mode==='fresh'&&e.batch_id===batch.item_id)?.prepared}
function batchBalance(batch){
 const made=batchServingsMade(batch);
 return made>0?num(batch.quantity)+' of '+servingCount(made)+' left':servingCount(batch.quantity)+' left';
}
function servingNutrition(recipe,servings=1){
 return foodNumber(recipe.calories*servings,'calories')+' cal · '+foodNumber(recipe.protein*servings)+' g protein';
}
function preparedBatchRow(batch){
 return `<button type="button" data-action="leftover" data-id="${E(batch.item_id)}" class="prepared-batch-row"><span>${E(batch.name)}<small>${E(batchBalance(batch))}</small></span><span aria-hidden="true">›</span></button>`;
}
function todayView(){const {daily,planned}=todayFood();const projection=todayProjection(data,daily),left=data.inventory.filter(i=>i.state==='prepared'&&i.quantity>0);return `<header class="page-head today-head"><h1>Today</h1><p class="today-date">${E(new Date(data.today+'T12:00:00').toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric',year:'numeric'}))}</p></header><section aria-label="Daily stats and goals" class="day-stats">${[['Calories','calories','calorie_goal','cal'],['Protein','protein_g','protein_goal_g','g'],['Sleep','sleep_hours','sleep_goal_hours','h']].map(([label,key,goal,unit])=>todayStat(label,key,goal,unit,daily,projection)).join('')}</section>${planned.length?`<section class="today-meals" aria-label="Planned meals">${planned.map(plannedSwipeCard).join('')}</section>`:''}${left.length?`<section class="ready-food"><h2>Ready to eat</h2>${left.map(preparedBatchRow).join('')}</section>`:''}${todayWorkout()}${window.sundayEndurance?.today()||''}${lifetimeView(progressDays(data))}`}
function progressWeeks(source){
 const meaningful=source.daily.filter(d=>d.day<=source.today&&[d.weight_lb,d.calories,d.protein_g,d.workout_code].some(v=>v!=null&&v!==''));
 const workouts=source.workouts.filter(w=>w.day<=source.today);
 const dates=[...meaningful.map(d=>d.day),...workouts.map(w=>w.day)];
 if(!dates.length)return [];
 const first=weekStart(dates.sort()[0]),last=weekStart(source.today),weeks=[];
 for(let start=first;start<=last;start=shiftDay(start,7)){
  const rows=meaningful.filter(d=>d.day>=start&&d.day<=shiftDay(start,6));
  const mean=key=>{const vals=rows.map(d=>d[key]).filter(v=>typeof v==='number'&&Number.isFinite(v));return vals.length?vals.reduce((a,b)=>a+b,0)/vals.length:null};
  const sessions=workouts.filter(w=>w.day>=start&&w.day<=shiftDay(start,6));
  const sessionDays=new Set(sessions.map(w=>w.day));
  const additional=rows.filter(d=>d.workout_code&&!sessionDays.has(d.day)&&!['rest','off','none','—','-'].includes(String(d.workout_code).toLowerCase()));
  weeks.push({start,weight:mean('weight_lb'),calories:mean('calories'),workouts:sessions.length+additional.length,logged:rows.length>0||sessions.length>0,weightDays:rows.filter(d=>d.weight_lb!=null).length,calorieDays:rows.filter(d=>d.calories!=null).length});
 }
 return weeks;
}
function weeklyCalorieDifference(source,start,setting){
 const end=shiftDay(start,6),rows=source.daily.filter(d=>d.day>=start&&d.day<=end&&nutritionDayClosed(source,d.day)&&Number.isFinite(d.calories));
 const used=[];
 let difference=0;
 for(const row of rows){
  const base=setting==='calorie_goal'?source.nutrition_targets?.days?.[row.day]?.base_calorie_goal:null;
  const reference=base??targetsOn(source,row.day)[setting];
  if(!Number.isFinite(reference)||(base==null&&reference<=0))continue;
  difference+=row.calories-reference;
  used.push(row.day);
 }
 return used.length?{difference,days:used.length,through:used.sort().at(-1)}:null;
}
function weeklyCalorieBlurb(start){
 const comparisons=[['calorie_goal','day targets'],['tdee','current TDEE']].map(([key,label])=>({label,total:weeklyCalorieDifference(data,start,key)})).filter(c=>c.total);
 if(!comparisons.length)return '';
 const sameDays=comparisons.every(c=>c.total.days===comparisons[0].total.days);
 const scope=t=>t.days+' logged '+(t.days===1?'day':'days')+' through '+new Date(t.through+'T12:00:00Z').toLocaleDateString('en-US',{weekday:'short',timeZone:'UTC'});
 return '<p class="weekly-tdee">'+comparisons.map(({label,total})=>{
  const rounded=Math.round(total.difference/5)*5,signed=(rounded<0?'−':rounded>0?'+':'')+foodNumber(Math.abs(rounded),'calories');
  return `<span>${signed} cal vs ${label}${sameDays?'':' · '+scope(total)}</span>`;
 }).join('')+(sameDays?`<small>${scope(comparisons[0].total)}</small>`:'')+'</p>';
}
function weeklyNutritionChart(days,label,key,unit){
 const values=days.map(day=>day<=data.today?data.daily.find(row=>row.day===day)?.[key]:null);
 const known=values.filter(Number.isFinite);
 const target=data.settings[key==='calories'?'calorie_goal':'protein_goal_g'];
 const closed=values.filter((value,i)=>Number.isFinite(value)&&nutritionDayClosed(data,days[i]));
 const average=closed.length?closed.reduce((sum,value)=>sum+value,0)/closed.length:null;
 const guides=[];
 if(Number.isFinite(target)&&target>0)guides.push({label:'Usual target',value:target,kind:'target'});
 if(average!=null)guides.push({label:'Avg',value:average,kind:'average'});
 const max=Math.max(1,...known,...guides.map(guide=>guide.value))*1.12;
 const y=value=>132-120*value/max;
 const legend=guides.map(({label,value,kind})=>
  `<span class="weekly-guide-${kind}"><i aria-hidden="true"></i>${label} ${foodNumber(value,key)} ${unit}</span>`).join('');
 const bars=days.map((day,i)=>{
  const x=30+i*60,v=values[i],logged=Number.isFinite(v);
  const partial=day===data.today&&logged&&!nutritionDayClosed(data,day);
  const dateLabel=partial?'Today':day.slice(5).replace('-','/');
  const bar=logged?`<rect x="${x-11}" y="${y(v)}" width="22" height="${132-y(v)}" rx="3" fill="var(--sun)"${partial?' class="weekly-partial"':''}><title>${day}${partial?' so far':''}: ${foodNumber(v,key)} ${unit}</title></rect>`:'';
  return bar+`<text x="${x}" y="156" text-anchor="middle">${dateLabel}</text><text x="${x}" y="179" text-anchor="middle">${logged?foodNumber(v,key):''}</text>`;
 }).join('');
 const lines=guides.map(({value,kind})=>
  `<line class="weekly-guide-${kind}" x1="0" x2="420" y1="${y(value)}" y2="${y(value)}"/>`).join('');
 return `<div class="trend-card"><h3>${label}</h3><div class="weekly-guide-legend">${legend}</div><svg class="weekly-chart" viewBox="0 0 420 188" role="img" aria-label="${label}, week of ${days[0]}">${bars}${lines}</svg>${key==='calories'?weeklyCalorieBlurb(days[0]):''}</div>`;
}
function weeklyTrend(start){
 const days=Array.from({length:7},(_,i)=>shiftDay(start,i));
 return `<article class="weekly-slide" aria-label="Week of ${start}"><div class="trend-grid">${weeklyNutritionChart(days,'Calories','calories','cal')}${weeklyNutritionChart(days,'Protein','protein_g','g')}</div></article>`;
}
let trendWeek=null;
function trendsView(){const weeks=progressWeeks(data),starts=weeks.length?weeks.map(w=>w.start):[weekStart(data.today)];return `<section class="trends wide-gap"><div class="weekly-slider" tabindex="0" aria-label="Weekly charts. Scroll horizontally for other weeks.">${starts.map(weeklyTrend).join('')}</div></section>`}
function progressDays(source){
 const rows=source.daily.filter(d=>d.day<=source.today&&(d.weight_lb!=null||d.calories!=null||d.protein_g!=null));
 const dates=rows.map(d=>d.day).sort();
 if(!dates.length)return [];
 const result=[];
 for(let day=dates[0];day<=dates[dates.length-1];day=shiftDay(day,1)){
  const row=rows.find(d=>d.day===day);
  result.push({start:day,weight:row?.weight_lb??null,calories:row?.calories??null,protein:row?.protein_g??null,logged:!!row});
 }
 return result;
}
function lifetimeView(days){
 days=days.map(d=>({...d,weight:weightValue(d.weight),unit:weightUnit()}));
 if(!days.length)return '<section class="lifetime wide-gap"><h2>Progress</h2><p class="muted">No progress recorded yet.</p></section>';
 const metrics=[
  {key:'weight',label:'Weight',unit:weightUnit(),color:'var(--progress-weight)'},
  {key:'calories',label:'Calories',unit:'cal/day',color:'var(--progress-calories)',goal:data.settings.calorie_goal},
  {key:'protein',label:'Protein',unit:'g',color:'var(--progress-protein)',goal:data.settings.protein_goal_g}
 ];
 const ticks=[0,.25,.5,.75,1],plotHeight=195,plotY=fraction=>250-fraction*plotHeight;
 const x=i=>55+(days.length===1?125:i/(days.length-1)*250),y=(v,m)=>plotY((v-m.low)/(m.high-m.low));
 let peakGoalRatio=1;
 for(const m of metrics){
  const values=days.filter(d=>d.logged&&d[m.key]!=null).map(d=>d[m.key]);
  const unit=m.key==='weight'?5:m.key==='protein'?50:500;
  m.low=m.key==='weight'&&values.length?Math.max(0,Math.floor(Math.min(...values)/5)*5-5):0;
  const top=Math.max(m.low,...values);
  m.high=m.low+4*Math.max(unit,Math.ceil((top-m.low)/(4*unit))*unit);
  if(m.goal>0)peakGoalRatio=Math.max(peakGoalRatio,top/m.goal);
 }
 const withGoals=metrics.filter(m=>m.goal>0);
 const ceiling=Math.ceil(peakGoalRatio*4)/4;
 for(const m of withGoals)m.high=m.goal*ceiling;
 const goalFraction=1/ceiling,goalY=plotY(goalFraction);
 const goalDescription=withGoals.map(m=>foodNumber(m.goal,m.key)+(m.key==='calories'?' cal':' g protein')).join(' and ');
 const chartLabel='Daily weight, calories and protein.'+(goalDescription?' Targets: '+goalDescription+'.':'');
 const grid=ticks.filter(t=>!withGoals.length||Math.abs(plotY(t)-goalY)>1).map(t=>
  `<line x1="55" x2="305" y1="${plotY(t)}" y2="${plotY(t)}" stroke="var(--line)"/>`).join('');
 const goalLine=withGoals.length?`<g class="progress-goal"><line x1="55" x2="305" y1="${goalY}" y2="${goalY}" stroke="var(--muted)" stroke-dasharray="3 4"/><text x="58" y="${goalY-5}">Goal</text></g>`:'';
 const axes=metrics.map((m,k)=>{
  const axisX=[48,317,413][k],anchor=k===1?'start':'end';
  // Keep the target label legible when it falls close to an ordinary tick.
  const positions=m.goal>0?[...ticks.filter(t=>Math.abs(plotY(t)-goalY)>=18),goalFraction]:ticks;
  const labels=positions.map(t=>{
   const value=m.goal>0&&t===goalFraction?m.goal:m.low+t*(m.high-m.low);
   return `<text x="${axisX}" y="${plotY(t)+4}" text-anchor="${anchor}" fill="${m.color}">${m.key==='weight'?num(value):foodNumber(value,m.key)}</text>`;
  }).join('');
  return `<g class="progress-axis" data-metric="${m.key}" aria-label="${m.label}, ${m.unit}">${labels}<text x="${axisX}" y="35" text-anchor="${anchor}" fill="${m.color}">${k===1?'cal':m.unit}</text></g>`;
 }).join('');
 const lines=metrics.map(m=>{let path='',active=false;days.forEach((w,i)=>{if(w[m.key]==null||!w.logged){active=false;return}path+=`${active?'L':'M'}${x(i)},${y(w[m.key],m)} `;active=true});return `<path d="${path}" fill="none" stroke="${m.color}" stroke-width="2.5"/>`+days.map((w,i)=>w[m.key]==null||!w.logged?'':`<circle data-day="${w.start}" cx="${x(i)}" cy="${y(w[m.key],m)}" r="4" fill="${m.color}"><title>${w.start}: ${m.key==='weight'?num(w[m.key]):foodNumber(w[m.key],m.key)} ${m.unit}</title></circle>`).join('')}).join('');
 const labels=[...new Set([0,Math.round((days.length-1)/2),days.length-1])].map(i=>`<text x="${x(i)}" y="282" text-anchor="middle">${days[i].start.slice(5).replace('-','/')}</text>`).join('');
 return `<section class="lifetime wide-gap"><h2>Progress</h2><output class="progress-readout" aria-live="polite">${progressReadout(days.filter(d=>d.logged).at(-1))}</output><div class="lifetime-scroll"><svg class="interactive-progress" data-chart="progress" data-points="${E(JSON.stringify(days.map((d,i)=>({...d,x:x(i)})).filter(d=>d.logged&&(d.weight!=null||d.calories!=null||d.protein!=null))))}" tabindex="0" viewBox="0 0 420 300" role="img" aria-label="${E(chartLabel)}">${grid}${goalLine}${axes}${lines}<line class="progress-cursor" x1="0" x2="0" y1="55" y2="250" stroke="var(--muted)" stroke-dasharray="3 4" visibility="hidden" pointer-events="none"/>${labels}</svg></div></section>`;
}
function trainingView(){return `<header class="page-head"><h1>Start workout</h1></header><div class="training-content">${templateHome()}</div>`}
function enduranceView(){return `<header class="page-head"><h1>Cardio</h1></header>${window.sundayEndurance?.home()||''}`}
let statsTab='nutrition';
function statsView(){return `<header class="page-head"><h1>Stats</h1></header><nav class="log-tabs" aria-label="Stats sections">${[['nutrition','Nutrition'],['body','Body'],['strength','Weights']].map(([key,label])=>`<button type="button" data-action="stats-tab" data-id="${key}" ${statsTab===key?'aria-current="page"':''}>${label}</button>`).join('')}</nav><div class="stats-content">${statsTab==='strength'?workoutsView():statsTab==='body'?scanChartsView()+bodyScansView():trendsView()}</div>`}
function foodLogView(){const rows=[...(data.nutrition||[])].sort((a,b)=>b.day.localeCompare(a.day)),days=[...new Set(rows.map(r=>r.day))];return `<header class="page-head"><h1>Food log</h1>${btn('Account','nav','more','secondary small')}</header><div class="food-history">${days.length?days.map(day=>{const entries=rows.filter(r=>r.day===day),date=new Date(day+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}),total=key=>entries.some(r=>r[key]!=null)?foodNumber(entries.reduce((sum,r)=>sum+(Number(r[key])||0),0),key):null;return `<section class="food-history-day"><header><h2>${day===data.today?'Today':E(date)}</h2><span>${[total('calories')!=null?total('calories')+' cal':null,total('protein_g')!=null?total('protein_g')+' g protein':null].filter(v=>v!=null).join(' · ')}</span></header>${entries.map(r=>`<article class="food-history-entry"><h3>${E(r.description||'Meal')}</h3>${r.quantity_text?`<p>${E(r.quantity_text.replace(/^([\d.]+) whole recipe serving\(s\)$/,(_,n)=>servingCount(Number(n))))}</p>`:''}<p>${[r.calories!=null?foodNumber(r.calories,'calories')+' cal':null,r.protein_g!=null?foodNumber(r.protein_g)+' g protein':null].filter(v=>v!=null).join(' · ')}</p></article>`).join('')}</section>`}).join(''):'<p class="muted">No food logged yet.</p>'}</div>`}
function logView(){return `<header class="page-head"><h1>Log</h1>${btn('Account','nav','more','secondary small')}</header><nav class="log-tabs" aria-label="Log sections">${[['meals','Meals'],['groceries','Groceries']].map(([k,label])=>`<button type="button" data-action="log-tab" data-id="${k}" ${logTab===k?'aria-current="page"':''}>${label}</button>`).join('')}</nav><div class="log-content">${logTab==='meals'?mealsView():groceryView()}</div>`}
function mealsView(){return `<header class="page-head"><h1>Meals</h1>${btn('Add recipe','new-recipe','','secondary')}</header><div class="search-wrap"><input type="search" placeholder="Find a meal by name or number" aria-label="Find a meal" id="search"></div><div class="meal-catalogue">${data.recipes.length?cards(data.recipes,false,true):'<p class="muted">No recipes yet.</p>'}</div>`}
function planWarnings(){const assessment=data.plan_assessments?.find(p=>p.week===run?.week);if(!assessment)return '';const days=assessment.days.filter(d=>d.protein_shortfall>0||d.over_meal_budget>0||d.nutrition_review_recipes.length);return days.length?`<details class="plan-checks"><summary>Planned meal nutrition · ${days.length} days</summary>${days.map(d=>`<p><strong>${E(d.date)}</strong>: ${foodNumber(d.calories,'calories')} cal / ${foodNumber(d.protein_g)} g protein${d.protein_shortfall>0?' · '+foodNumber(d.protein_shortfall)+' g below target':''}${d.over_meal_budget>0?' · '+foodNumber(d.over_meal_budget,'calories')+' cal over meal budget':''}${d.open_slots.length?' · open '+E(d.open_slots.join(', ')):''}${d.nutrition_review_recipes.length?' · nutrition awaiting labels':''}</p>`).join('')}</details>`:''}
function groceryView(){const items=data.inventory.filter(i=>i.quantity>0||i.pantry_available===true).sort((a,b)=>(a.location||'').localeCompare(b.location||'')||a.name.localeCompare(b.name));return `<header class="page-head"><h1>Groceries</h1></header><div class="search-wrap"><input id="search" type="search" placeholder="Find something in your pantry" aria-label="Search groceries"></div><div class="pantry-list">${items.length?items.map(i=>`<div class="list-row" data-search="${E((i.name+' '+(i.location||'')).toLowerCase())}"><div class="grow"><h3>${E(i.name)}</h3>${i.location||i.state?`<p>${E([i.location,i.state].filter(Boolean).join(' · '))}</p>`:''}</div><span class="pantry-quantity">${i.quantity>0?quantityText(i.quantity,i.unit):i.purchased_package?quantityText(i.purchased_package.quantity,i.purchased_package.unit)+' purchased':'On hand'}</span></div>`).join(''):'<p class="muted">No groceries on hand yet.</p>'}</div>`}

function mealStep(){return `<div class="step-title"><h2>Meals</h2></div>${cards(data.recipes,true)}<div class="selection-summary"><strong>${run.meals.reduce((s,m)=>s+m.servings,0)} meals in your plan</strong>${btn('Check the pantry →','step','1')}</div>`}
function pantryStep(){return `<div class="step-title"><h2>Pantry quantities</h2></div><div class="panel">${(shopping?.items||[]).map(i=>{const inv=data.inventory.find(x=>x.item_id===i.item_id);return `<div class="count-row"><div><strong>${E(i.name)}</strong><p>Need ${i.required?num(i.required)+' '+E(i.unit):E(i.unit)} · on hand ${num(i.on_hand)} ${E(i.unit)}</p></div>${i.unmeasured&&!i.required?`<div>${btn(inv.pantry_available===true?'✓ Have it':'Have it','pantry',i.item_id+'|true','secondary small')}${btn(inv.pantry_available===false?'✓ Need it':'Need it','pantry',i.item_id+'|false','secondary small')}</div>`:`<form class="count-form" data-form="count" data-id="${E(i.item_id)}"><input name="quantity" type="number" step="any" min="0" value="${E(i.on_hand)}" placeholder="Unknown" required aria-label="${E(i.name)} quantity"><span>${E(i.unit)}</span><select name="location" aria-label="Storage"><option>fridge</option><option>freezer</option><option>pantry</option></select><button class="btn small">Save</button></form>`}</div>`}).join('')}</div><div class="actions">${btn('Delivery preferences →','step','2')}</div>`}
function deliveryStep(){const w=data.settings.home_windows?.find(w=>w.start.startsWith(run.date));return `<div class="step-title"><h2>Delivery availability</h2><span class="muted">${E(data.settings.timezone||'UTC')}</span></div><form class="panel" data-form="delivery"><div class="form-grid">${field('Date','date','date',run.date,'required')}${field('Maximum total, including fees and tip ($)','budget','number',data.settings.budget||'','min="1" step="0.01" required')}${field('Home from','start','time',w?.start.slice(11,16)||'','required')}${field('Home until','end','time',w?.end.slice(11,16)||'','required')}<label class="field">Substitutions<select name="substitution_policy"><option>Ask me first</option><option>No substitutions</option></select></label>${field('Delivery notes','delivery_notes','text',data.settings.delivery_notes||'')}</div><button class="btn">Save & review →</button></form>`}
function reviewStep(){return `<div class="step-title"><h2>Review meal plan</h2></div><div class="columns"><section class="panel"><h3>The meals</h3>${run.meals.map(m=>`<div class="list-row"><span class="recipe-num">${E(m.recipe_id)}</span><div>${E(data.recipes.find(r=>r.recipe_id===m.recipe_id)?.name)}<p>${num(m.servings)} whole meals</p></div></div>`).join('')}<h3>What’s needed</h3>${shopping.items.filter(i=>i.status!=='stocked').map(i=>`<div class="list-row"><div class="grow">${E(i.name)}<p>${i.shortage==null?'Count needed':num(i.shortage)+' '+E(i.unit)+' short'}</p></div><span class="badge">${E(i.status)}</span></div>`).join('')||'<p>Ingredients in stock</p>'}</section><aside><div class="panel tint"><h3>Your delivery</h3><p>${data.settings.home_windows?.filter(w=>w.start.startsWith(run.date)).map(w=>`${E(w.start.slice(11,16))}–${E(w.end.slice(11,16))} ${E(data.settings.timezone||'UTC')}`).join('<br>')||'Home availability still needed'}</p><p>Budget: ${data.settings.budget?'$'+num(data.settings.budget):'not set'}</p>${btn(run.plan_approved?'Plan approved':'Approve meal plan','approve','','')}</div><p class="notice">Ordering unavailable · No purchase placed</p></aside></div>`}
function shiftDay(day,amount){const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+amount);return d.toISOString().slice(0,10)}
function weekStart(day){return shiftDay(day,-new Date(day+'T12:00:00Z').getUTCDay())}
function healthView(){return `<header class="page-head"><h1>Body scans</h1></header>${bodyScansView()}`}

function mealCard(r,caption=''){return `<details class="chat-meal"><summary><span class="meal-number">${E(r.recipe_id)}</span><span class="meal-card-title"><strong>${E(r.name)}</strong><small>${E(caption||r.time||'')} · ${foodNumber(r.calories,'calories')} cal · ${foodNumber(r.protein)}g protein${r.nutrition_note?' · provisional':''}</small></span><span class="meal-expand" aria-hidden="true">+</span></summary><div class="meal-card-body">${r.nutrition_note?`<p class="notice">${E(r.nutrition_note)}</p>`:''}<h4>Ingredients</h4><ul>${r.ingredients.map(i=>`<li>${i.quantity==null?'':quantityText(i.quantity,i.unit)} ${E(i.name)}${i.optional?' (optional)':''}</li>`).join('')}</ul><h4>Make it</h4><p class="chat-text">${E(r.instructions)}</p></div></details>`}
function handoffView(h){return `<section class="chat-handoff"><div class="handoff-heading"><div><strong>${E(h.id)}</strong><p>${h.stale?'Outdated snapshot — request a fresh list':h.status==='needs_details'?'Details to confirm':'Ready to shop'} · Instacart in ChatGPT</p></div>${h.stale?'':btn('Copy message','copy-handoff',h.id,'small')}</div><details><summary>Shopping message</summary><p class="chat-text">${E(h.message)}</p></details></section>`}
function trainingProposal(p,trainingNames={}){
 const a=p.args, names={...Object.fromEntries((data.training?.routines||[]).map(r=>[r.id,r.name])),...trainingNames};
 if(p.action==='program_save')return `<details><summary>${E(a.name)} · ${a.mode==='flexible'?'Flexible sequence':a.mode==='weekly'?'Weekly schedule':a.steps.length+'-day cycle'}</summary><ol>${a.steps.map((s,i)=>`<li>${a.mode==='weekly'?['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][i]+': ':''}${s.paths?'Choose a path: '+s.paths.map(path=>E(path.name)+' ('+path.steps.map(r=>E(names[r.routine_id]||'New workout')).join(' → ')+')').join(' or '):E(s.routine_id?(names[s.routine_id]||'New workout'):'Rest')}</li>`).join('')}</ol>${a.reset_days?`<p>Restart at workout 1 every ${a.reset_days} days</p>`:a.weekly_target?`<p>${a.weekly_target} workouts per week</p>`:''}${a.coaching_notes?`<p class="chat-text">${E(a.coaching_notes)}</p>`:''}</details>`;
 if(p.action==='routine_save')return `<details><summary>${E(a.name)} · ${a.sets.length} ${a.sets.length===1?'set':'sets'}</summary>${workoutReview({activity:a.name,sets:a.sets.map((r,i)=>({...r,set_number:i+1}))},false)}${a.coaching_notes?`<p class="chat-text">${E(a.coaching_notes)}</p>`:''}</details>`;
 const title=p.action==='program_activate'?(a.program_id?'Use '+(trainingNames[a.program_id]||(data.training?.programs||[]).find(p=>p.id===a.program_id)?.name||'new program'):'Deactivate program'):p.action==='program_rest'?(a.rest?'Rest today':'Train today'):p.action==='program_delete'?'Delete program':p.action==='routine_delete'?'Delete '+(names[a.id]||'workout template'):p.action==='training_library'?'Organize workouts':'Update current workout';
 return `<p>${E(title)}</p>`;
}
function proposalView(p,trainingNames={}){if(p.action==='nutrition_target_plan')return '<h3>Temporary targets</h3>'+targetPlanRows(p.args);if(p.action.startsWith('endurance_'))return window.sundayEndurance?.proposal(p)||'';if(['routine_save','routine_delete','program_save','program_delete','program_activate','program_rest','training_library','training_session'].includes(p.action))return trainingProposal(p,trainingNames);if(p.action==='goal_save'){const a=p.args,g=(data.goals||[]).find(g=>g.id===a.id);return `<h3>${E(a.title||g?.title||'Goal')}</h3><p>${a.target_delta!=null?'Gain '+weightText(a.target_delta)+' lean mass':a.target!=null?(a.metric==='body_fat_pct'?num(a.target)+'%':weightText(a.target)):E(a.status||'Updated')}${a.exercise?' · '+E(a.exercise):''}${a.target_reps?' × '+num(a.target_reps)+' reps':''}</p>${a.plan?`<p class="chat-text">${E(a.plan)}</p>`:''}`}if(['nutrition_edit','health_log','profile_update','scan_save'].includes(p.action)){const names={date:'Date',day:'Date',weight_lb:'Weight ('+weightUnit()+')',sleep_hours:'Sleep (hours)',energy:'Energy',total_mass_lb:'Weight ('+weightUnit()+')',body_fat_fraction:'Body fat',lean_mass_lb:'Lean mass ('+weightUnit()+')',calorie_goal:'Calorie target',sleep_goal_hours:'Sleep goal (hours)',calorie_reserve:'Calories for extras'};return Object.entries(p.args).filter(([k])=>!k.startsWith('expected_')&&k!=='id').map(([k,v])=>`<p>${E(names[k]||k.replaceAll('_',' '))}: <strong>${E(k.endsWith('_lb')?weightText(v):k==='body_fat_fraction'&&v!=null?num(v*100)+'%':['calories','calorie_goal','calorie_offset','calorie_reserve','tdee','protein_g','protein_goal_g'].includes(k)?foodNumber(v,k.startsWith('protein')?'protein':'calories'):typeof v==='object'?JSON.stringify(v):v??'')}</strong></p>`).join('')}if(['count','pantry_confirm','stock_change','run_receive'].includes(p.action))return pantryProposal(p);if(p.action==='workout_save')return workoutSummary(p.args);if(p.action==='workout_preferences')return `<h3>Workout goals</h3><p>${p.args.workout_sessions_goal==null?'':num(p.args.workout_sessions_goal)+' sessions per week'}</p><p>${E(p.args.workout_goal_notes||'')}</p>`;const a=p.args;if(p.action==='batch_update')return a.changes.map(c=>`<section class="batch-change">${proposalView(c,Object.fromEntries(a.changes.filter(x=>['routine_save','program_save'].includes(x.action)).map(x=>[x.args.id,x.args.name])))}</section>`).join('');if(p.action==='report_order')return `<h3>Ordered</h3><p>${E(a.retailer||'Retailer not specified')}${a.total!=null?' · $'+num(a.total):''}</p><p>${E(a.notes||'')}</p>`;if(p.action==='nutrition_preferences')return `<h3>Nutrition preferences</h3>${Object.entries(a).map(([key,value])=>`<p>${E(({tdee:'TDEE',calorie_offset:'Calorie offset',calorie_goal:'Daily calorie target',protein_goal_g:'Minimum protein (g)',calorie_reserve:'Calories reserved for extras'})[key])}: ${foodNumber(value,key==='protein_goal_g'?'protein':'calories')}</p>`).join('')}`;if(p.action==='grocery_plan'){const preview=p.preview||{},items=preview.shopping?.items||[];return `<h3>Week of ${E(a.week)}</h3><div class="plan-schedule">${a.meals.map(m=>{const r=data.recipes.find(r=>r.recipe_id===String(m.recipe_id));return r?mealCard(r,`${m.date} · ${m.slot} · ${num(m.servings)} meals`):''}).join('')}</div>${Object.keys(a.preferences||{}).length?`<details><summary>Delivery and preferences</summary>${Object.entries(a.preferences).map(([k,v])=>`<p>${E(k.replaceAll('_',' '))}: ${E(typeof v==='object'?JSON.stringify(v):v)}</p>`).join('')}</details>`:''}<details><summary>Shopping list · ${items.length} ingredients</summary>${items.map(i=>`<div class="list-row"><div class="grow"><strong>${E(i.name)}</strong><p>Needed: ${num(i.required)} ${E(i.unit)} · On hand: ${i.on_hand==null?'unknown':num(i.on_hand)+' '+E(i.unit)}</p><p>${i.status==='ready'?num(i.packs)+' packs':E(i.status)}</p></div></div>`).join('')}</details>`}if(p.action==='plan_slot')return `<h3>${E(data.recipes.find(r=>r.recipe_id===String(a.recipe_id))?.name||'Meal')}</h3><p>${E(a.date)} · ${E(a.slot)} · ${num(a.servings||1)} serving</p>`;if(p.action==='routine_save')return `<h3>${E(a.name)}</h3>${workoutReview({activity:a.name,sets:a.sets.map((r,i)=>({...r,set_number:i+1}))},false)}`;if(p.action==='recipe_save')return `${a.nutrition_note?`<p class="notice">${E(a.nutrition_note)}</p>`:''}<h3>${p.before?'Update':'Create'} recipe ${E(a.recipe_id)}: ${E(a.name)}</h3><p>${num(a.yield)} servings · ${foodNumber(a.calories,'calories')} cal · ${foodNumber(a.protein)}g protein per serving</p>${p.before?`<details><summary>Current recipe</summary><p>${E(p.before.name)}</p><p>${foodNumber(p.before.calories,'calories')} cal · ${foodNumber(p.before.protein)}g protein</p><ul>${p.before.ingredients.map(i=>`<li>${E(i.name)}: ${quantityText(i.quantity,i.unit)}</li>`).join('')}</ul><p class="chat-text">${E(p.before.instructions)}</p></details>`:''}<ul>${(a.ingredients||[]).map(i=>`<li>${E(i.name)}: ${i.quantity==null?'to taste':quantityText(i.quantity,i.unit)} ${E(i.state)}</li>`).join('')}</ul><p class="chat-text">${E(a.instructions)}</p>`;if(p.action==='food_log')return `<h3>${E(a.description)}</h3><p>${E(a.date)} · ${E(a.quantity_text)}</p><p>${foodNumber(a.calories,'calories')} cal · ${foodNumber(a.protein_g)}g protein</p>`;if(p.action!=='meal')return '<p>Update available. Refresh Sunday to review it.</p>';const r=a.mode==='leftover'?data.inventory.find(i=>i.item_id===a.batch_id)?.recipe_snapshot:a.variation_id?data.meal_variations.find(v=>v.id===a.variation_id)?.recipe:data.recipes.find(r=>r.recipe_id===String(a.recipe_id));return `<h3>${E(r?.name||'Prepared meal')}</h3><p>${E(a.date)} · ${num(a.eaten)} servings eaten${a.mode==='leftover'?'':` · ${num(a.prepared)} cooked`}</p>`}
// Render a small, escaped Markdown subset. Model output never becomes raw HTML.
function findPlannedMeal(id){return (data.plans||[]).flatMap(p=>p.meals).find(m=>m.date+':'+m.slot===id)}
// Recipe detail surfaces share compact disclosures; opening a meal never covers the page with instructions.
function recipeDetails(recipe,servings=null){const scale=servings==null?1:servings/recipe.yield;const count=servings??recipe.yield;return `<div class="recipe-details"><details><summary>Ingredients${count>1?' · '+servingCount(count):''}</summary><ul class="ingredient-list">${recipe.ingredients.map(i=>`<li>${i.quantity==null?(i.unit?E(i.unit)+' ':''):quantityText(i.quantity*scale,i.unit)+' '}${E(i.name)}${i.optional?' (optional)':''}</li>`).join('')}</ul></details><details><summary>Make it</summary><p class="recipe-method">${E(recipe.instructions)}</p></details></div>`}
function preparedFor(recipe,day,servings=0){
 const snapshot=JSON.stringify(recipe);
 return data.inventory.filter(i=>i.state==='prepared'&&i.quantity>0&&i.quantity>=servings&&(!i.prepared_date||i.prepared_date<=day)&&JSON.stringify(i.recipe_snapshot)===snapshot);
}
async function logOneServing(id){
 const recipe=data.recipes.find(r=>r.recipe_id===id);
 const batches=preparedFor(recipe,data.today);
 if(batches.length>1||batches.length===1&&batches[0].quantity<1){
  modal(recipe.name,batchChoices(batches));
  return;
 }
 const source=batches.length?{mode:'leftover',batch_id:batches[0].item_id,prepared:0}:{prepared:1};
 const result=await action('meal',{event_id:uid(),recipe_id:id,...source,eaten:1});
 quickLogs.set(result.event_id,result);
 await refresh();
 toast('1 serving logged.',false,result.event_id);
}
function batchChoices(batches){
 return batches.map(batch=>`<button type="button" class="prepared-batch-row" data-action="leftover" data-id="${E(batch.item_id)}"><span>Log a serving<small>${E(batchBalance(batch))}${batch.prepared_date?' · '+E(targetDate(batch.prepared_date)):''}</small></span><span aria-hidden="true">›</span></button>`).join('');
}
function plannedMealDetail(id){
 const meal=findPlannedMeal(id);if(!meal)throw new Error('This planned meal is no longer available.');
 const recipe=meal.recipe_override||data.recipes.find(r=>r.recipe_id===meal.recipe_id);
 const batch=recipe.yield>1;
 const actions=meal.status==='planned'?`<div class="recipe-detail-actions">${batch?btn('Log batch','plan-batch',id,'secondary'):''}${btn('Just ate this','planned-eat',id)}</div>`:'';
 modal(recipe.name,`<p class="recipe-nutrition">${servingNutrition(recipe,meal.servings)}${batch?' · '+servingCount(meal.servings):''}</p>${recipeDetails(recipe,batch?null:meal.servings)}${actions}`);
}
function variationDetail(id){
 const variation=(data.meal_variations||[]).find(v=>v.id===id);if(!variation)throw new Error('This saved variation is no longer available.');
 const recipe=variation.recipe,batches=preparedFor(recipe,data.today);
 modal(recipe.name,`<p class="recipe-nutrition">${servingNutrition(recipe)} per serving</p>${recipeDetails(recipe)}${batchChoices(batches)}<div class="recipe-detail-actions">${btn(batches.length?'Cook again':'Log '+(recipe.yield>1?'batch':'meal'),'variation-log',id)}</div>`);
}
function chatRecipeIndex(){return new Map((data?.recipes||[]).map(r=>[String(r.recipe_id),r]))}
function chatMarkdown(text,mealCards=[],recipes=chatRecipeIndex()){
 const mentioned=new Set(), references=new Map(mealCards.map(r=>[String(r.recipe_id),recipes.get(String(r.recipe_id))||r]));
 const chip=(id,label)=>{if(!data)return E(label);const variant=id.startsWith('variation:')?(data.meal_variations||[]).find(v=>v.id===id):null,planned=id.startsWith('plan:')?findPlannedMeal(id.slice(5)):null,r=variant?variant.recipe:planned?(planned.recipe_override||recipes.get(planned.recipe_id)):recipes.get(id);if(!r)return E(label);mentioned.add(id);const nutrition=[r.calories==null?null:`${foodNumber(r.calories,'calories')} cal`,r.protein==null?null:`${foodNumber(r.protein)}g protein`].filter(Boolean).join(" · ");return `<button type="button" class="meal-mention" data-action="${variant?'variation-detail':planned?'planned-detail':'recipe'}" data-id="${E(planned?id.slice(5):id)}" aria-label="Open recipe: ${E(r.name)}${nutrition?", "+E(nutrition)+" per serving":""}">${E(label||r.name)}${nutrition?`<small class="meal-mention-nutrition"> · ${E(nutrition)}</small>`:""}</button>`};
 const plain=(value,allowReferences=true)=>{
  // Upgrade unambiguous legacy references; do not guess which recipe a nickname means.
  const names=[...references.values()].flatMap(r=>[r.name,'#'+r.recipe_id]).filter(Boolean).sort((a,b)=>b.length-a.length);
  if(!allowReferences||!names.length)return E(value);
  const escapeRE=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  const pattern=new RegExp('(^|[^\\p{L}\\p{N}_])('+names.map(escapeRE).join('|')+')(?=$|[^\\p{L}\\p{N}_])','giu');
  let out='',at=0;for(const m of value.matchAll(pattern)){const start=m.index+m[1].length,r=[...references.values()].find(r=>r.name.toLowerCase()===m[2].toLowerCase()||'#'+r.recipe_id===m[2]);out+=E(value.slice(at,start))+chip(String(r.recipe_id),m[2]);at=start+m[2].length}return out+E(value.slice(at));
 };
 const inline=(value,links=true)=>{
  let out='',at=0;const tokens=/`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\s*\(|https?:\/\/[^\s<>]+/g;let m;
  while((m=tokens.exec(value))){out+=plain(value.slice(at,m.index),links);let end=tokens.lastIndex;
   if(m[1]!=null)out+=`<code>${E(m[1])}</code>`;
   else if(m[2]!=null)out+=`<strong>${inline(m[2],links)}</strong>`;
   else if(m[3]!=null){
    let depth=1,i=end;for(;i<value.length&&depth;i++){if(value[i]==='(')depth++;if(value[i]===')')depth--}
    if(depth){out+=E(m[0]);at=end;continue}
    const url=value.slice(end,i-1).trim();end=i;tokens.lastIndex=end;
    if(links&&url.startsWith('recipe:'))out+=chip(url.slice(7),m[3]);
    else if(links&&(url.startsWith('plan:')||url.startsWith('variation:')))out+=chip(url,m[3]);
    else if(links&&/^https?:\/\/[^\s<>]+$/i.test(url))out+=`<a href="${E(url)}" target="_blank" rel="noopener noreferrer">${inline(m[3],false)}</a>`;
    else out+=E(m[3]);
   }else{
    const url=m[0].replace(/[.,;:!?]+$/,'').replace(/\)+$/,suffix=>{const opens=(m[0].match(/\(/g)||[]).length,closes=(m[0].match(/\)/g)||[]).length;return suffix.slice(0,Math.max(0,suffix.length-(closes-opens)))});
    end=m.index+url.length;tokens.lastIndex=end;out+=links?`<a href="${E(url)}" target="_blank" rel="noopener noreferrer">${E(url)}</a>`:E(url);
   }
   at=end;
  }return out+plain(value.slice(at),links);
 };
 const lines=String(text||'').replace(/<br\s*\/?\s*>/gi,'\n').replace(/\]\s*\n\s*\(/g,'](').split('\n'),out=[];
 const cells=line=>line.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(c=>c.trim());
 const tableAt=i=>lines[i]?.includes('|')&&i+1<lines.length&&cells(lines[i+1]).every(c=>/^:?-{3,}:?$/.test(c));
 const listItem=line=>line.match(/^\s*(?:([-*+•])|([0-9]+)[.)])\s+(.+)$/);
 for(let i=0;i<lines.length;i++){
  if(tableAt(i)){
   const head=cells(lines[i]);i+=2;const rows=[];while(i<lines.length&&lines[i].includes('|')){rows.push(cells(lines[i]));i++}i--;
   out.push(`<div class="chat-table-scroll" tabindex="0" aria-label="Meal plan table"><table><thead><tr>${head.map(c=>`<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${head.map((_,j)=>`<td>${inline(row[j]||'')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
  }else if(lines[i].trim()){
   const heading=lines[i].match(/^#{1,3}\s+(.+)$/),item=listItem(lines[i]);
   if(heading){out.push(`<h3>${inline(heading[1])}</h3>`);continue}
   if(item){const tag=item[2]?'ol':'ul',items=[];let j=i;
    while(j<lines.length){const current=listItem(lines[j]);if(!current||Boolean(current[2])!==Boolean(item[2]))break;let body=current[3];j++;while(j<lines.length&&/^\s{2,}\S/.test(lines[j])&&!listItem(lines[j]))body+=' '+lines[j++].trim();items.push(`<li>${inline(body)}</li>`);while(j<lines.length&&!lines[j].trim())j++;}
    out.push(`<${tag}${tag==='ol'?` start="${Number(item[2])}"`:''}>${items.join('')}</${tag}>`);i=j-1;continue;
   }
   const paragraph=[lines[i]];while(i+1<lines.length&&lines[i+1].trim()&&!listItem(lines[i+1])&&!/^#{1,3}\s/.test(lines[i+1])&&!tableAt(i+1))paragraph.push(lines[++i]);out.push(`<p>${inline(paragraph.join(' '))}</p>`);
  }
 }
 const remaining=[...references].filter(([id])=>!mentioned.has(id)&&recipes.has(id));
 if(remaining.length)out.push(`<div class="meal-mentions">${remaining.map(([id,r])=>chip(id,r.name)).join('')}</div>`);
 // Keep older assistant replies consistent with the no-emoji presentation rule.
 // Filter visible text only: links, record IDs and the user's messages stay intact.
 const fragment=document.createElement('template');fragment.innerHTML=out.join('');
 const textNodes=document.createTreeWalker(fragment.content,NodeFilter.SHOW_TEXT);
 const segments=new Intl.Segmenter(undefined,{granularity:'grapheme'});
 for(let node;textNodes.nextNode();){node=textNodes.currentNode;node.textContent=[...segments.segment(node.textContent)].filter(({segment})=>!/[\p{Extended_Pictographic}\p{Regional_Indicator}\p{Emoji_Modifier}\u20e3]/u.test(segment)).map(({segment})=>segment).join('');}
 return fragment.innerHTML;
}
let draftAccount=null,mealReferenceOpen=false;
function persistChatDraft(){
 const account=data?.account?.id;
 if(!account)return;
 try{
  const key='sunday-chat-draft:'+account,contextKey='sunday-chat-context:'+account;
  if(chatDraft)localStorage.setItem(key,chatDraft);else localStorage.removeItem(key);
  if(chatDraftContext)localStorage.setItem(contextKey,JSON.stringify(chatDraftContext));else localStorage.removeItem(contextKey);
  localStorage.setItem('sunday-chat-edit:'+account,JSON.stringify(chatEditing));
  localStorage.setItem('sunday-chat-photos:'+account,JSON.stringify(chatPhotos));
 }catch{}
}
function restoreChatDraft(){
 if(draftAccount===data.account.id)return;
 draftAccount=data.account.id;chatDraft='';chatPhotos=[];chatEditing=null;chatDraftContext=null;
 try{
  chatDraft=localStorage.getItem('sunday-chat-draft:'+draftAccount)||'';
  chatEditing=JSON.parse(localStorage.getItem('sunday-chat-edit:'+draftAccount)||'null');
  chatPhotos=JSON.parse(localStorage.getItem('sunday-chat-photos:'+draftAccount)||'[]');
  chatDraftContext=JSON.parse(localStorage.getItem('sunday-chat-context:'+draftAccount)||'null');
 }catch{}
 mealReferenceOpen=false;
}
function mealReferenceView(){return `<aside class="meal-reference" ${mealReferenceOpen?'':'hidden'} aria-label="Meal reference"><header><h2>Meals</h2><button type="button" class="btn secondary small" data-action="meal-reference" aria-label="Close meal reference">×</button></header><input id="meal-reference-search" type="search" placeholder="Search meals" aria-label="Search meal reference"><div class="meal-reference-list">${!mealReferenceOpen?'':data.recipes.map(r=>`<div data-ref-search="${E((r.recipe_id+' '+r.name).toLowerCase())}">${mealCard(r)}</div>`).join('')||'<p>No recipes yet.</p>'}</div></aside>`}
function chatFailureControls(turn){
 const retry=btn('Retry','chat-retry',turn.id,'secondary small'), failure=turn.failure_details;
 if(!failure)return retry;
 const stage={context:'Loading records',model:'Getting a reply',model_repair:'Getting a corrected reply',validation:'Checking the update',response:'Preparing the reply',save:'Saving the update'}[failure.stage]||'Processing the message';
 return retry+`<details class="chat-error-details"><summary>Details</summary><small>${E(stage)} · Attempt ${E(failure.attempt)}<br>Reference ${E(failure.reference)}</small></details>`;
}
function accountChangeControl(t){
 const n=t.proposal.args.count;
 if(t.undone)return '<span class="account-edit-state">Undone</span>';
 if(t.saved)return btn('Undo changes','account-review-undo',t.id,'secondary small');
 if(t.seq!==chatState.turns.at(-1).seq)return '<span class="account-edit-state">Earlier draft</span>';
 return btn('Review '+n+(n===1?' change':' changes'),'account-review',t.id,'secondary small');
}
function accountChangeRow(change,undo){
 const a=undo?change.after:change.before,b=undo?change.before:change.after,row=b||a;
 const name=s=>String(s).replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
 const value=v=>v===undefined?'':v===null?'None':typeof v==='object'?JSON.stringify(v):String(v);
 const label=change.table==='records'?row.kind:change.table;
 const identity=[row.day,row.description||row.exercise||row.title||row.name||row.id].filter(v=>v!=null).join(' · ');
 const changes=[];
 function fields(left,right,path=''){
  for(const key of new Set([...Object.keys(left||{}),...Object.keys(right||{})])){
   if(!path&&key==='_rowid_')continue;
   let old=left?.[key],next=right?.[key];
   if(old===next)continue;
   if(!path&&key==='body'&&change.table==='records'){
    try{old=old===undefined?undefined:JSON.parse(old);next=next===undefined?undefined:JSON.parse(next)}catch{}
   }
   const title=path+name(key),nested=v=>v===undefined||(v!==null&&typeof v==='object'&&!Array.isArray(v));
   if(nested(old)&&nested(next)&&path.length<160){fields(old,next,key==='body'?'':title+' · ');continue}
   if(value(old)===value(next)&&typeof old===typeof next)continue;
   changes.push('<div><dt>'+E(title)+'</dt><dd>'+(old===undefined?'':'<del>'+E(value(old))+'</del>')+(old!==undefined&&next!==undefined?' → ':'')+(next===undefined?'':E(value(next)))+'</dd></div>');
  }
 }
 fields(a,b);
 return '<section class="account-change"><h3>'+(!a?'Add':!b?'Delete':'Edit')+' · '+E(name(label))+'</h3><small>'+E(identity)+'</small><dl>'+changes.join('')+'</dl></section>';
}
async function reviewAccountEdit(id,undo){
 const account=data.account.id;
 const {changes}=await request('/api/chat/review',{turn_id:id,account_id:account});
 if(account!==data.account?.id)return;
 modal(undo?'Undo changes':'Review changes','<div class="account-change-list">'+changes.map(c=>accountChangeRow(c,undo)).join('')+'</div><div class="account-change-footer">'+btn(undo?'Undo changes':'Apply changes',undo?'account-undo':'account-apply',id,'primary')+'</div>');
}
async function applyAccountEdit(id,undo){
 await request(undo?'/api/chat/undo':'/api/chat/accept',{turn_id:id,account_id:data.account.id});
 closeDialog($('#modal'));
 await refresh();
 toast(undo?'Changes undone.':'Changes saved.');
}
function showChatProposal(t){if(!t.proposal||t.save_error)return false;if(t.saved)return ['grocery_plan','workout_save'].includes(t.proposal.action);return !data.settings.chat_auto_save||t.proposal.action==='grocery_plan'}
function chatMessageTools(t,current){
 const status=t.local&&!t.accepted?(navigator.onLine?'Sending…':'Waiting for connection'):t.status==='queued'&&t!==current?'Queued':'';
 return `<div class="chat-message-tools">${['pending','queued'].includes(t.status)?`<span class="chat-message-status">${status}</span><button type="button" data-chat-control="stop" data-id="${E(t.id)}" aria-label="Stop reply"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="2"/></svg></button>`:t.status==='cancelled'?'<span class="chat-message-status">Stopped</span>':''}<button type="button" data-chat-control="edit" data-id="${E(t.id)}" aria-label="Edit message"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m14 5 5 5M4 20l5-1L20 8a2 2 0 0 0-4-4L5 15Z"/></svg></button></div>`}
function chatUserMessage(t,current){if(t.source==='cardio-coach')return '';return `<div class="chat-user-message"><span class="sr-only">You</span>${photoStrip(t.attachment_ids||[])}${t.user?`<div class="chat-user"><p class="chat-text">${E(t.user)}</p></div>`:''}</div>${chatMessageTools(t,current)}`}
function chatView(){
 const recipes=chatRecipeIndex();
 const current=chatState.turns.find(t=>t.status==='pending')||chatState.turns.find(t=>t.status==='queued');
 const responding=current&&(!current.local||current.accepted);
 const avatarTurn=(responding&&current)||chatState.turns.findLast(t=>t.status==='complete')||chatState.turns.at(-1);
 return `<div class="chat-workspace ${mealReferenceOpen?'reference-open':''}"><div class="chat-layout">${!chatState.enabled?'<p class="notice">'+(chatState.account_id||data.chat_enabled===false?'Assistant not connected.':'Connecting…')+'</p>':''}<section class="chat-thread" aria-label="Conversation" aria-live="polite" aria-busy="${chatSending}">${chatState.turns.length?chatState.turns.map(t=>`<article class="chat-turn" data-turn-id="${E(t.id)}" data-status="${E(t.status)}">${chatUserMessage(t,current)}<div class="chat-assistant"><span class="sr-only">Sunday</span><div class="chat-markdown">${['pending','queued','cancelled'].includes(t.status)?'':chatMarkdown(t.status==='failed'?(t.delivery_error||t.assistant||'Sunday couldn’t finish this reply. Your message is available to edit or retry.'):t.assistant,t.proposal?.args?.meals?[]:t.meal_cards||[],recipes)}</div>${t.connect_bodyspec && t===chatState.turns.at(-1) ? window.sundayBodySpec?.chatButton(t)||'' : ''}${t.status==='failed'||t.save_error?chatFailureControls(t):''}${t.workout_cards?.length?`<div class="chat-workout-cards">${t.workout_cards.map(w=>workoutSummary({...w,date:w.day})).join('')}</div>`:''}${t.proposal?.action==='account_sql'?accountChangeControl(t):showChatProposal(t)?`<div class="chat-proposal ${t.proposal.action==='workout_save'?'workout-proposal':''}">${proposalView(t.proposal)}${t.saved?'<p class="save-status">✓ Saved</p>':t.seq!==chatState.turns.at(-1).seq?'<p class="trailing-note">Earlier draft</p>':`${data.settings.chat_auto_save?'':btn(t.proposal.action==='grocery_plan'?'Save plan':t.proposal.action==='workout_save'?'Save workout':'Save this','chat-save',t.id)}`}</div>`:''}${t.shopping_list?`<details class="chat-shopping-list" open><summary>Saved recipe shopping list</summary>${t.shopping_list.items.map(i=>`<p><strong>${E(i.name)}</strong> · ${i.required?num(i.required)+' '+E(i.unit):E(i.unit)||'to taste'}${i.on_hand==null?' · stock unknown':''}</p>`).join('')}</details>`:''}${t.handoff?handoffView(t.handoff):''}${t===avatarTurn?`<div class="sunny-footer">${responding&&t===current?pendingReply():sunnyAvatar(t.status==='complete'?'idle':'still')}</div>`:''}</div></article>`).join(''):''}</section><div class="compose-wrap"><button type="button" class="chat-jump-bottom" aria-label="Scroll to latest message" title="Scroll to latest message" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14m-6-6 6 6 6-6"/></svg></button><div class="compose-attachments">${chatEditing?`<div class="chat-editing"><span>Editing message</span><button type="button" data-chat-control="cancel-edit" aria-label="Cancel editing">×</button></div>`:''}${photoStrip(chatPhotos,true)}</div>${window.SundayVoice?.panel()||''}<form data-form="chat" class="chat-compose"><label class="sr-only" for="chat-message">Message Sunday</label><textarea id="chat-message" name="message" rows="1" maxlength="8000" placeholder="Message Sunday…">${E(chatDraft)}</textarea><label class="photo-button" title="Attach a file"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M4 12h16"/></svg><input id="chat-photos" type="file" accept="image/*,application/pdf,.pdf" multiple aria-label="Attach a file" ${chatUploading?'disabled':''}></label>${window.SundayVoice?.button()||''}<button class="btn send-button" aria-label="Send message" ${!chatState.enabled||chatUploading?'disabled':''}>↑</button></form></div></div>${mealReferenceView()}</div>`}
function accountLink(label,id){return `<button type="button" class="settings-link" data-action="nav" data-id="${id}"><span>${label}</span><span aria-hidden="true">›</span></button>`}
function accountConnections(){
 const rows=(window.sundayStrava?.accountRow(data.strava)||'')+(window.sundayBodySpec?.accountRow(data.bodyspec)||'');
 return `<section class="account-group"><h2>Connections</h2>${rows}<button type="button" class="settings-link" data-action="bunny" data-id="status"><span>Bunny Man</span><span class="strava-status">Read access <span aria-hidden="true">›</span></span></button></section>`;
}
async function bunnyAccess(mode,control){
 const account=data.account.id;
 const result=await request('/api/account/bunny',{account_id:account,mode});
 const dialog=$('#modal');
 if(data?.account.id!==account||view!=='more'||(mode!=='status'&&(!dialog.open||!control.isConnected)))return;
 if(mode==='revoke'){closeDialog(dialog);toast('Bunny Man access revoked');return}
 if(result.key){
  modal('Bunny Man',`<div class="bunny-access"><p>Read-only key · Available once</p>
   <div>Paste in Bunny Man → Connections → Sunday</div>
   <p>Never paste this key into a chat message.</p>
   <button type="button" class="btn small" data-copy-bunny>Copy key</button></div>`);
  const copy=dialog.querySelector('[data-copy-bunny]');
  // Keep the secret out of application state, storage and HTML.
  let key=result.key;
  copy.onclick=async()=>{
   try{await navigator.clipboard.writeText(key);copy.textContent='Copied'}
   catch{
    if(!key||!copy.isConnected)return;
    const field=document.createElement('input');
    field.readOnly=true;field.autocomplete='off';field.setAttribute('aria-label','Read-only key');
    field.value=key;copy.replaceWith(field);field.select();
   }
  };
  dialog.addEventListener('close',()=>{key='';copy.onclick=null;dialog.querySelector('.bunny-access input')?.remove()},{once:true});
  return;
 }
 const action=result.enabled?btn('Revoke access','bunny','revoke','secondary small'):btn('Create read-only key','bunny','issue','small');
 modal('Bunny Man',`<div class="bunny-access"><p>Read-only · ${result.enabled?'Key active':'Off'}</p>
  <ul><li>Meals, targets, recipes and pantry</li><li>Workouts, runs, programs and goals</li><li>Sleep, weight and DXA measurements</li></ul>
  <p>Anyone with the key can read this history.</p>${action}</div>`);
}
function moreView(){return `<header class="page-head"><h1>Account</h1></header><div class="account-groups">${accountConnections()}${window.sundayNativeReplyNotifications?`<section class="account-group"><h2>Notifications</h2><button type="button" class="account-link" data-chat-notifications>Chat replies <span>${replyNotificationStatus==='enabled'?'On':replyNotificationStatus==='denied'?'Settings':'Off'}</span></button></section>`:''}<section class="account-group" aria-labelledby="account-records"><h2 id="account-records">Your data</h2>${accountLink('Food log','food')}${accountLink('Meals & groceries','log')}${accountLink('Body goals','goals')}</section><section class="account-group" aria-labelledby="account-preferences"><h2 id="account-preferences">Preferences</h2><details class="settings-fold"><summary><span>Appearance & units</span></summary><div class="account-display-settings"><label class="theme-setting"><span>Appearance</span><select id="theme-choice" aria-label="Appearance">${[['sunday','Sunday Morning'],['evil-winter','Sunday Night']].map(([key,label])=>`<option value="${key}" ${(data.settings.theme||'sunday')===key?'selected':''}>${label}</option>`).join('')}</select></label><label class="theme-setting"><span>Units</span><select id="unit-system" aria-label="Units"><option value="imperial" ${!metricUnits()?'selected':''}>Imperial (lb, mi)</option><option value="metric" ${metricUnits()?'selected':''}>Metric (kg, km)</option></select></label></div></details><details class="settings-fold"><summary><span>Daily targets</span><small>${foodNumber(data.settings.calorie_goal,'calories')} cal · ${foodNumber(data.settings.protein_goal_g)} g protein</small></summary><form data-form="goals"><div class="form-grid">${nutritionGoalFields()}</div><button class="btn">Save goals</button></form>${btn('Weekly targets','target-plan','','small secondary')}</details>${workoutGoalsForm()}<details class="settings-fold"><summary><span>Profile & shopping</span><small>${E(data.settings.display_name||'Profile & shopping')}</small></summary><form data-form="profile"><div class="form-grid">${field('Name','display_name','text',data.settings.display_name||'')}${field('Office area','office_area','text',data.settings.office_area||'','maxlength="300" placeholder="Neighborhood or nearby intersection, city"')}${field('Home area','home_area','text',data.settings.home_area||'','maxlength="300" placeholder="Neighborhood or nearby intersection, city"')}${field('Timezone','timezone','text',data.settings.timezone||Intl.DateTimeFormat().resolvedOptions().timeZone,'required list="timezones"')}<datalist id="timezones"><option value="America/Los_Angeles"><option value="America/New_York"><option value="Europe/London"><option value="UTC"></datalist><label class="field">Usual shopping day<select name="shopping_day">${['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'].map(d=>`<option ${d===(data.settings.shopping_day||'Sunday')?'selected':''}>${d}</option>`).join('')}</select></label>${field('Preferred retailer','retailer','text',data.settings.retailer||'')}${field('Dietary restrictions','dietary_restrictions','text',data.settings.dietary_restrictions||'')}</div><button class="btn">Save preferences</button></form></details></section><section class="account-group settings-section" aria-labelledby="account-access"><h2 id="account-access">Access</h2>${googleEnabled&&!window.webkit?.messageHandlers?.sunday?btn('Link Google account','google-link','','secondary'):''}${data.account.has_password?btn('Password reset code','reset-code','','secondary'):''}${btn('Sign out','logout','','secondary')}<details class="settings-details"><summary>Agent connection</summary>${btn('Create connection key','agent-key','','secondary')}</details>${window.webkit?.messageHandlers?.sunday?'':'<details class="settings-details"><summary>Install on iPhone</summary><p>In Safari, open Share → Add to Home Screen.</p></details>'}</section></div>`}
function ingredientFields(){return `<div class="form-grid ingredient-form">${field('Ingredient','ingredient_name','text','','required')}${field('Amount (blank if to taste)','ingredient_quantity','number','','min="0.001" step="any"')}${field('Unit','ingredient_unit','text','','required placeholder="oz, tsp, each…"')}${field('State','ingredient_state','text','','placeholder="raw, cooked, dry…"')}</div>`}
function newRecipe(){modal('Add a recipe',`<form data-form="recipe"><div class="form-grid">${field('Recipe number','recipe_id','number',Math.max(0,...data.recipes.map(r=>Number(r.recipe_id)))+1,'min="1" required')}${field('Name','name','text','','required')}${field('Servings made','yield','number',1,'min="0.25" step="0.25" required')}${field('Calories per serving','calories','number','','min="0" required')}${field('Protein per serving (g)','protein','number','','min="0" step="any" required')}${field('Cooking time','time')}</div><h3>Ingredients</h3><div id="ingredient-fields">${ingredientFields()}</div><button type="button" class="btn secondary small" data-action="ingredient">Add another ingredient</button><label class="field">Instructions<textarea name="instructions" rows="5" required></textarea></label><button class="btn">Save recipe</button></form>`)}
function mealDateFields(day=data.today){return `<div class="meal-date-fields full">${field('Date','date','date',day,'required')}<div class="meal-date-shortcuts">${btn('Today','meal-date',data.today,'secondary small')}${btn('Yesterday','meal-date',previousDay(data.today),'secondary small')}</div></div>`}
function previousDay(day){const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-1);return d.toISOString().slice(0,10)}
function renderPortions(form){
 const prepared=form.elements.prepared?form.elements.prepared.valueAsNumber:Number(form.dataset.available);
 const eaten=form.elements.eaten.valueAsNumber;
 const left=prepared-eaten+Number(form.dataset.balanceOffset);
 const valid=Number.isFinite(left)&&eaten>=0&&eaten<=prepared&&left>=0;
 const output=form.querySelector('output');
 output.textContent=valid?servingNutrition({calories:Number(form.dataset.calories),protein:Number(form.dataset.protein)},eaten)+' · '+servingCount(left)+' left':'';
 form.elements.eaten.setCustomValidity(eaten>prepared?'Servings eaten exceed the servings available.':left<0?'Some servings from this batch have already been used.':'');
}
function portionForm(recipe,{event=null,plan=null,variation='',batch=null}={}){
 const day=event?.date??plan?.date??data.today;
 const prepared=event?.prepared??Math.max(recipe.yield,plan?.servings??0);
 const eaten=event?.eaten??Math.min(batch?.quantity??prepared,plan?.servings??1);
 const available=batch?batch.quantity+(event?.eaten??0):0;
 const current=event&&!batch?data.inventory.find(i=>i.item_id===event.batch_id):null;
 const offset=current?current.quantity-(event.prepared-event.eaten):0;
 const madeField=batch?'':field('Servings made','prepared','number',prepared,event?'min="0" step="any" required':'min="0.001" step="any" required');
 const dateField=event||plan||batch?field('Date','date','date',day,event||plan?'readonly required':'required'):mealDateFields(day);
 return `<form data-form="${batch?'leftover':'meal'}" data-id="${E(batch?.item_id??recipe.recipe_id)}" data-event="${E(event?.event_id??'')}" data-log-id="${E(uid())}" data-variation="${E(variation)}" data-slot="${E(plan?.slot??'')}" data-available="${available}" data-balance-offset="${offset}" data-calories="${recipe.calories}" data-protein="${recipe.protein}">
 <div class="form-grid">${madeField}${field('Servings eaten','eaten','number',eaten,batch?`min="${event?0:0.001}" max="${available}" step="any" required`:'min="0" step="any" required')}${dateField}</div>
 <output class="portion-result" aria-live="polite"></output><div class="meal-form-actions"><button class="btn">${event?'Save correction':batch?'Log serving':prepared>1?'Save batch':'Log meal'}</button></div></form>`;
}
function openPortions(recipe,options={},details=false){
 const {event,plan,batch}=options;
 const subtitle=batch?batchBalance(batch)+(batch.prepared_date?' · Made '+targetDate(batch.prepared_date):''):servingCount(recipe.yield)+' per recipe';
 const nutrition=batch?'':`<p class="recipe-nutrition">${servingNutrition(recipe)} per serving</p>`;
 let instructions=details?recipeDetails(recipe,batch?batchServingsMade(batch):null):'';
 if(batch&&instructions)instructions=`<details class="batch-recipe"><summary>Batch recipe</summary>${instructions}</details>`;
 modal(event?'Correct meal':recipe.name,`<p class="recipe-meta">${E(subtitle)}</p>${nutrition}${instructions}${portionForm(recipe,options)}`);
 const form=$('#modal form');
 if(plan)form.expectedPlan=structuredClone(plan);
 if(batch?.prepared_date)form.elements.date.min=batch.prepared_date;
 renderPortions(form);
}
function recipeDialog(id,log=false,event=null){
 const recipe=event?.recipe_snapshot??data.recipes.find(r=>r.recipe_id===id);
 const batches=event?[]:preparedFor(recipe,data.today);
 if(batches.length){
  modal(recipe.name,`<p class="recipe-nutrition">${servingNutrition(recipe)} per serving</p>${recipeDetails(recipe)}${batchChoices(batches)}<div class="recipe-detail-actions">${btn('Cook again','cook-recipe',id)}</div>`);
 }else openPortions(recipe,{event},!log&&!event);
}
document.addEventListener('input',e=>{
 const form=e.target.closest('form[data-log-id]');
 if(form&&['prepared','eaten'].includes(e.target.name))renderPortions(form);
});
async function saveRun(changes){run=await action('run_save',{run_id:run.run_id,expected_revision:run.revision,...changes});await refresh()}
// Convert a Pacific wall time using Intl's date-specific offset, including DST.
function pacific(day,time){const base=new Date(day+'T'+time+':00Z');const part=new Intl.DateTimeFormat('en-US',{timeZone:data.settings.timezone||'UTC',timeZoneName:'longOffset'}).formatToParts(base).find(p=>p.type==='timeZoneName').value;return day+'T'+time+':00'+(part==='GMT'?'+00:00':part.replace('GMT',''))}
document.addEventListener('input',e=>{if(e.target.name==='message'){chatDraft=e.target.value;persistChatDraft();sizeComposer()}if(e.target.id==='meal-reference-search')document.querySelectorAll('[data-ref-search]').forEach(el=>el.hidden=!el.dataset.refSearch.includes(e.target.value.toLowerCase()));if(e.target.id==='search')document.querySelectorAll('[data-search]').forEach(el=>el.hidden=!el.dataset.search.includes(e.target.value.toLowerCase()))});
document.addEventListener('click',async e=>{const el=e.target.closest('[data-action]');if(!el||busy)return;const a=el.dataset.action,id=el.dataset.id,mealSwipeRow=['planned-eat','planned-remove'].includes(el.dataset.action)?el.closest('[data-swipe-commit]'):null;if(el.tagName==='A'){if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault()}busy=true;try{
 if(a==='target-plan'){targetPlanDialog()}
 else if(a==='target-week'){showTargetWeek(shiftDay($('#target-week').dataset.start,Number(id)))}
 else if(a==='target-day-status'){
  const plan=data.nutrition_targets?.plans.find(p=>p.id===id),day=el.dataset.day;
  if(!plan?.rolling||day!==data.today)return;
  await action('nutrition_target_plan',{id,expected_revision:plan.revision,day_status:{date:day,finished:plan.finished_date!==day}});
  await refresh();
 }
 else if(a==='target-chat'){closeDialog($('#modal'));openChatDraft({kind:'nutrition_targets',week_start:id})}
 else if(a==='stats-tab'){statsTab=id;render()}else if(a==='native-login'){window.webkit?.messageHandlers?.sunday.postMessage({action:'signIn'})}else if(a==='variation-detail'){variationDetail(id)}else if(a==='variation-log'){const v=data.meal_variations.find(v=>v.id===id);openPortions(v.recipe,{variation:id})}else if(a==='plan-batch'){const plan=findPlannedMeal(id);openPortions(plan.recipe_override||data.recipes.find(r=>r.recipe_id===plan.recipe_id),{plan})}else if(a==='planned-detail'){plannedMealDetail(id)}else if(a==='planned-remove'){await commitPlannedMeal(id,false,mealSwipeRow)}else if(a==='undo-plan-remove'){const m=removedPlans.get(id);if(!m)throw new Error('This change is no longer available.');await action('plan_slot',{date:m.date,slot:m.slot,status:'planned',expected_slot:m});removedPlans.delete(id);await refresh();toast('Meal restored.')}else if(a==='planned-batch-eat'){await commitPlannedMeal(el.dataset.slotId,true,null,id)}else if(a==='planned-eat'){await commitPlannedMeal(id,true,mealSwipeRow)}else if(a==='goal-new'){goalForm()}else if(a==='goal-detail'){goalDetail(id)}else if(a==='goal-edit'){goalForm((data.goals||[]).find(g=>g.id===id))}else if(a==='goal-status'){const g=(data.goals||[]).find(g=>g.id===id);await action('goal_save',{id,expected_revision:g.revision,status:el.dataset.status});closeDialog($('#modal'));await refresh()}else if(a==='workout-calendar'){calendarProgramDay=null;modal('Calendar',workoutCalendarView());const sc=$('.scroll-calendar');sc.scrollTop=sc.scrollHeight-sc.clientHeight}else if(a==='log-tab'){logTab=id;render()}else if(a==='workout-month'){workoutMonth=shiftMonth(workoutMonth||data.today.slice(0,7),Number(id));workoutDay=null;modal('Calendar',workoutCalendarView())}else if(a==='workout-current'){workoutMonth=data.today.slice(0,7);workoutDay=null;modal('Calendar',workoutCalendarView())}else if(a==='program-calendar-day'){const scroll=$('.scroll-calendar')?.scrollTop||0;calendarProgramDay=id;modal('Calendar',workoutCalendarView());$('.scroll-calendar').scrollTop=scroll}else if(a==='workout-day'){workoutDay=workoutDay===id?null:id;closeDialog($('#modal'));render()}else if(a==='photo-remove'){chatPhotos=chatPhotos.filter(x=>x!==id);persistChatDraft();render()}else if(a==='meal-reference'){mealReferenceOpen=!mealReferenceOpen;render();if(mealReferenceOpen)$('#meal-reference-search').focus();else $('.header-tools [data-action=meal-reference]')?.focus()}else if(a==='trend-step'||a==='trend-current'){const slider=$('.weekly-slider');slider.scrollTo({left:a==='trend-current'?slider.scrollWidth:slider.scrollLeft+Number(id)*slider.clientWidth,behavior:'smooth'})}else if(a==='meal-date'){el.closest('form').querySelector('[name=date]').value=id;}else if(a==='copy-handoff'){const h=chatState.turns.map(t=>t.handoff).find(h=>h?.id===id);if(!h)throw new Error('Message unavailable. Refresh and try again.');try{await navigator.clipboard.writeText(h.message);toast('Shopping message copied.')}catch{modal('Shopping message',`<textarea readonly rows="14">${E(h.message)}</textarea>`);}}else if(a==='menu'){captureChatDraft();dismissChatKeyboard();modal('Sunday',`<nav class="menu-links" aria-label="More sections">${[['chat','Assistant',''],['today','Today',''],['training','Workouts',''],['goals','Goals',''],['more','Account','']].map(([k,l,d])=>`<button data-action="nav" data-id="${k}" ${(view===k||(k==='more'&&['log','groceries','meals'].includes(view)))?'aria-current="page"':''}>${l}</button>`).join('')}</nav>`);$('#modal').classList.add('navigation-drawer')}else if(a==='chat-suggest'){chatDraft=id;persistChatDraft();render();$('#chat-message').focus()}else if(a==='goals'){modal('Daily goals',`<form data-form="goals">${nutritionGoalFields()}<button class="btn">Save goals</button></form>`)}else if(a==='google'||a==='google-link'){const r=await request('/auth/google/start',{setup_token:authMode==='setup'?authToken:'',link:a==='google-link'});location.assign(r.url)}else if(a==='auth-switch'){const username=$('[data-form="auth"] [name="username"]')?.value||'';authMode=id;login(username)}else if(a==='close')closeDialog($('#modal'));else if(a==='nav'){navigate(id)}else if(a==='tab'){tab=id;render()}
 else if(a==='chat-retry'){const t=chatState.turns.find(t=>t.id===id);if(!t||(t.status!=='failed'&&!t.save_error))return;queueChatRequest({request_id:t.id,message:t.user,attachment_ids:t.attachment_ids||[],...(t.chat_context?{chat_context:t.chat_context}:{}),...(t.edit_of?{edit_of:t.edit_of}:{})});t.status='queued';delete t.delivery_error;delete t.save_error;delete t.failure_details;render();void flushChatOutbox().then(syncChat).catch(e=>toast(e.message,true))}
 else if(a==='account-review'||a==='account-review-undo')await reviewAccountEdit(id,a==='account-review-undo');
 else if(a==='account-apply'||a==='account-undo')await applyAccountEdit(id,a==='account-undo');
 else if(a==='chat-save'){await request('/api/chat/accept',{turn_id:id});await refresh();toast('Saved to your records.')}else if(a==='new-recipe')newRecipe();else if(a==='ingredient')$('#ingredient-fields').insertAdjacentHTML('beforeend',ingredientFields());else if(a==='quick-meal'){await logOneServing(id)}
 else if(a==='undo-meal'){const event=quickLogs.get(id);if(!event)throw new Error('Open Health to correct this meal.');await action('meal',{event_id:id,expected_revision:event.revision,recipe_id:event.recipe_id,...(event.mode==='leftover'?{mode:'leftover',batch_id:event.batch_id}:{}),prepared:0,eaten:0,date:event.date});quickLogs.delete(id);await refresh();toast('Meal undone.')}
 else if(a==='cook-recipe'){openPortions(data.recipes.find(r=>r.recipe_id===id))}
 else if(a==='recipe'||a==='log')recipeDialog(id,a==='log');
 else if(a==='correct'){const event=data.events.find(e=>e.event_id===id);if(event.mode==='leftover'){const batch=data.inventory.find(i=>i.item_id===event.batch_id);openPortions(event.recipe_snapshot,{batch,event})}else recipeDialog(event.recipe_id,true,event)}
 else if(a==='leftover'){const batch=data.inventory.find(i=>i.item_id===id);if(!batch?.recipe_snapshot||batch.quantity<=0)throw new Error('This batch is finished.');openPortions(batch.recipe_snapshot,{batch},true)}
 else if(a==='start'){let day=data.today;if(id==='sunday'){const d=new Date(day+'T12:00:00');d.setDate(d.getDate()+(7-d.getDay())%7);day=[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}run=await action('run_save',{run_id:uid(),date:day,meals:[],step:0});view='groceries';await refresh()}
 else if(a==='step'){if(Number(id)>0&&!run.meals.length)throw new Error('Add at least one meal first.');await saveRun({step:Number(id)})}
 else if(a==='add'||a==='less'){const meals=structuredClone(run.meals),m=meals.find(m=>m.recipe_id===id);if(m)m.servings+=a==='add'?1:-1;else meals.push({recipe_id:id,servings:1});await saveRun({meals:meals.filter(m=>m.servings>0)})}
 else if(a==='pantry'){const [item_id,v]=id.split('|');await action('pantry_confirm',{item_id,available:v==='true'});await refresh()}
 else if(a==='approve'){await action('run_approve',{run_id:run.run_id,expected_revision:run.revision});await refresh();toast('Meal plan approved. No purchase has been made.')}
 else if(a==='daily'){const d=data.daily.find(d=>d.day===data.today)||{};modal('Edit today’s totals',`<form data-form="daily"><div class="form-grid">${[['Calories','calories'],['Protein (g)','protein_g'],['Weight ('+weightUnit()+')','weight_lb'],['Sleep (hours)','sleep_hours']].map(([l,k])=>field(l,k,'number',k==='weight_lb'?displayInputWeight(d[k]):d[k]??'','min="0" step="any"')).join('')}</div><button class="btn">Replace totals</button></form>`)}
 else if(a==='workout'){const w=await action('workouts',{session_id:id},false);modal(w.activity,workoutReview({...w,date:w.day})+`<button class="btn secondary" data-training="from-history" data-id="${E(w.id)}">Save as routine</button>`)}
 else if(a==='retry'){const p=JSON.parse(sessionStorage.getItem('sunday-pending'));if(p){await action(p.action,p.original);if(p.action==='training_session'&&['finish','discard'].includes(p.original.mode)){for(const key of [liveKey(),liveRestKey(),livePendingKey()])localStorage.removeItem(key);trainingError='';if(p.original.mode==='finish'){view='stats';statsTab='strength'}}await refresh();toast('Save confirmed.')}}
 else if(a==='bunny'){await bunnyAccess(id,el)}
 else if(a==='reset-code'){
  const account=data.account.id;
  const result=await request('/api/account/reset-code',{account_id:account});
  if(data?.account.id!==account||view!=='more')return;
  const expiry=new Date(result.expires*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
  modal('Password reset code',`<p>${E(result.username)}</p><label class="field">One-time code<input readonly autocomplete="off" value="${E(result.code)}"></label><p class="auth-help">Expires at ${E(expiry)}. Enter this code under Forgot password? on the sign-in screen.</p>`);
 }
 else if(a==='agent-key'){const r=await request('/api/agent-key',{});modal('Your private agent key',`<label class="field">Account key (replaces previous key)<input readonly value="${E(r.key)}"></label><p>Service endpoint: ${E(location.origin)}/action</p>`)}
 else if(a==='logout'){chatNotificationCommand('logout');stateEpoch++;pagePositions.clear();await request('/auth/logout',{});localStorage.removeItem(offlineCacheKey);data=null;draftAccount=null;run=null;chatState={enabled:false,turns:[]};chatDraft='';chatEditing=null;sessionStorage.removeItem('sunday-pending');authMode='login';login()}
 }catch(err){toast(err.message,true)}finally{restoreMealSwipe(mealSwipeRow);busy=false}});
document.addEventListener('submit',async e=>{const f=e.target.closest('[data-form]');if(!f)return;e.preventDefault();const type=f.dataset.form;if(type==='chat'){void submitChatMessage(f);return}if(busy)return;busy=true;const v=Object.fromEntries(new FormData(f));try{
 if(type==='goal'){const old=(data.goals||[]).find(g=>g.id===v.id),args={title:v.title,metric:v.metric,target:v.metric==='body_fat_pct'?Number(v.target):inputWeightLb(v.target),target_date:v.target_date||null,plan:v.plan,expected_revision:old?.revision||0};if(old)args.id=old.id;if(v.metric.startsWith('strength')){args.exercise=v.exercise;if(v.metric==='strength_weight')args.target_reps=Number(v.target_reps)}if(v.metric==='lean_mass_lb'&&v.target_mode==='gain'){args.target_delta=args.target;delete args.target}await action('goal_save',args);closeDialog($('#modal'));await refresh();toast('Goal saved.');return}
 if(type==='workout-goals'){await action('workout_preferences',{workout_sessions_goal:v.workout_sessions_goal===''?null:Number(v.workout_sessions_goal),workout_goal_notes:v.workout_goal_notes});await refresh();toast('Workout goals saved.');return}
 if(type==='auth'){if(authMode!=='login'&&v.password!==v.confirm)throw new Error('Passwords don’t match.');await request('/auth/'+authMode,{username:v.username,password:v.password,token:authToken,code:v.code});authToken='';authMode='login';run=null;chatState={enabled:false,turns:[]};chatDraft='';localStorage.removeItem(chatOutboxKey());sessionStorage.removeItem('sunday-pending');await refresh();return}
 if(type==='recipe'){const ingredients=[...f.querySelectorAll('.ingredient-form')].map(row=>{const val=n=>row.querySelector('[name="ingredient_'+n+'"]').value;return {name:val('name'),quantity:val('quantity')===''?null:Number(val('quantity')),unit:val('unit'),state:val('state')}});await action('recipe_save',{recipe_id:v.recipe_id,name:v.name,yield:Number(v.yield),calories:Number(v.calories),protein:Number(v.protein),time:v.time,instructions:v.instructions,ingredients});closeDialog($('#modal'));toast('Recipe saved.')}
 if(type==='goals'){const goals=Object.fromEntries(Object.entries(v).map(([k,val])=>[k,val===''?null:Number(val)]));if(goals.tdee==null&&goals.calorie_offset==null&&data.settings.tdee==null){delete goals.tdee;delete goals.calorie_offset}await action('settings',goals);closeDialog($('#modal'));toast('Goals saved.')}
 if(type==='profile'){await action('settings',v);toast('Preferences saved.')}
 if(type==='count')await action('count',{item_id:f.dataset.id,quantity:Number(v.quantity),location:v.location});
 if(type==='delivery'){const home_windows=(data.settings.home_windows||[]).filter(w=>!w.start.startsWith(v.date));home_windows.push({start:pacific(v.date,v.start),end:pacific(v.date,v.end)});await action('settings',{retailer:data.settings.retailer||'Instacart',budget:Number(v.budget),home_windows,substitution_policy:v.substitution_policy,delivery_notes:v.delivery_notes});await saveRun({date:v.date,step:3})}
 if(type==='meal'){const old=data.events.find(e=>e.event_id===f.dataset.event);const result=await action('meal',{event_id:old?.event_id||f.dataset.logId,expected_revision:old?.revision||0,recipe_id:f.dataset.id,...(f.dataset.variation?{variation_id:f.dataset.variation}:{}),...(f.expectedPlan?{plan_slot:f.dataset.slot,expected_plan:f.expectedPlan}:{}),prepared:Number(v.prepared),eaten:Number(v.eaten),date:v.date});closeDialog($('#modal'));toast(result.unresolved?.length?'Meal saved. Some ingredient counts still need reconciling.':'Meal saved.')}
 if(type==='leftover'){const old=f.dataset.event?data.events.find(e=>e.event_id===f.dataset.event):null;await action('meal',{event_id:old?.event_id??f.dataset.logId,expected_revision:old?.revision??0,mode:'leftover',batch_id:f.dataset.id,prepared:0,eaten:Number(v.eaten),date:v.date});closeDialog($('#modal'));toast('Serving logged.')}
 if(type==='daily'){const args={date:data.today};for(const[k,val]of Object.entries(v))if(val!=='')args[k]=k==='weight_lb'?inputWeightLb(val):Number(val);await action('daily_update',args);closeDialog($('#modal'));toast('Daily totals saved.')}
 await refresh();if(type==='count')toast('Stock count saved.');
 }catch(err){if(type==='workout-goals'){await action('workout_preferences',{workout_sessions_goal:v.workout_sessions_goal===''?null:Number(v.workout_sessions_goal),workout_goal_notes:v.workout_goal_notes});await refresh();toast('Workout goals saved.');return}
 if(type==='auth')$('#auth-error').textContent=err.message;else toast(err.message,true)}finally{busy=false}});
document.addEventListener('keydown',e=>{if(e.target.id==='chat-message'&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&!matchMedia('(pointer: coarse)').matches){e.preventDefault();if(!busy)e.target.form.requestSubmit()}});
window.addEventListener('online',()=>refresh().catch(e=>toast(e.message,true)));window.addEventListener('offline',render);
async function boot(){
 if(!navigator.onLine&&!location.hash&&restoreOfflineState())return;
 const options=request('/auth/options').then(value=>{
  googleEnabled=value.google;nativeBrowserLogin=value.native_login===true;
 }).catch(()=>{});
 const hash=new URLSearchParams(location.hash.slice(1));
 authToken=hash.get('setup')||hash.get('pair')||'';authMode=hash.has('setup')?'setup':'login';
 if(hash.has('native_error'))toast('App sign-in expired. Return to Sunday and try again.',true);
 if(hash.has('google_error'))toast('Google sign-in could not finish. Try again.',true);
 if(location.hash)history.replaceState(null,'',location.pathname+location.search);
 if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
 try{
  if(!data&&!hash.toString()){await refresh(options);return}
  await options;
  if(hash.has('bodyspec'))await window.sundayBodySpec.finish(hash);
  if(hash.has('pair'))await request('/auth/pair',{token:authToken});
  if(authMode!=='login')login();else await refresh();
 }catch(error){
  await options;
  if(!hash.has('pair')&&error.status!==401&&error.status!==403){
   if(data||(pendingChatOpen?.turn&&$('[data-preview-turn]'))||restoreOfflineState())return;
  }
  if(error.status===401||error.status===403){
   window.webkit?.messageHandlers?.sunday?.postMessage({action:'chatNotifications',kind:'logout'});
   pendingChatOpen=null;data=null;draftAccount=null;chatState={enabled:false,turns:[]};localStorage.removeItem(offlineCacheKey);
  }
  login();if(hash.has('pair'))toast(error.message,true);
 }
}
window.addEventListener('hashchange',boot);boot();

function photoStrip(ids,editable=false){return ids.length?`<div class="chat-photos">${ids.map(id=>{const src='/api/chat/attachment?id='+encodeURIComponent(id),pdf=id.startsWith('pdf-');return `<div>${pdf?`<a href="${src}" target="_blank" rel="noopener"><span class="pdf-attachment">PDF</span></a>`:`<button type="button" class="chat-photo-open" data-photo-id="${E(id)}" aria-label="Open attached photo"><img src="${src}" alt="Attached photo"></button>`}${editable?`<button type="button" class="attachment-remove" data-action="photo-remove" data-id="${E(id)}" aria-label="Remove attached ${pdf?'PDF':'photo'}"><span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17"/></svg></span></button>`:''}</div>`}).join('')}</div>`:''}
function openChatPhoto(control){
 let dialog=document.getElementById('chat-photo-viewer');
 if(!dialog){
  dialog=document.createElement('dialog');dialog.id='chat-photo-viewer';dialog.className='chat-photo-viewer';dialog.setAttribute('aria-label','Photo');document.body.append(dialog);
  dialog.addEventListener('click',event=>{if(event.target.closest('[data-photo-close]'))closeDialog(dialog)});
  dialog.addEventListener('close',()=>{dialog.remove();if(control.isConnected)control.focus({preventScroll:true})},{once:true});
 }
 const thumb=control.querySelector('img');
 setDialogContent(dialog,`<img class="chat-photo-full" src="/api/chat/attachment?id=${encodeURIComponent(control.dataset.photoId)}" alt="Attached photo" ${thumb?.naturalWidth?`width="${thumb.naturalWidth}" height="${thumb.naturalHeight}"`:''}><button type="button" class="chat-photo-close" data-photo-close aria-label="Close photo" autofocus><span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17"/></svg></span></button>`);
 showDialog(dialog);
}
// Photo previews are local UI and remain usable while a message or save is running.
document.addEventListener('click',event=>{const control=event.target.closest('[data-photo-id]');if(!control)return;event.preventDefault();openChatPhoto(control)});

function workoutGoalsForm(){return `<details class="settings-fold"><summary><span>Workout goals</span><small>${data.settings.workout_sessions_goal!=null?num(data.settings.workout_sessions_goal)+' sessions / week':'Not set'}</small></summary><form data-form="workout-goals"><div class="form-grid">${field('Sessions per week','workout_sessions_goal','number',data.settings.workout_sessions_goal??'','min="0" max="21" step="1"')}${field('Strength or consistency goal','workout_goal_notes','text',data.settings.workout_goal_notes||'')}</div><button class="btn">Save workout goals</button></form></details>`}
function workoutReview(w,expanded=true){return `<section class="workout-card compact-workout" aria-label="${E(w.activity)}">${expanded?`<p class="workout-detail-meta">${E(w.date||w.day||'')}${w.duration_minutes!=null?' · '+num(w.duration_minutes)+' min':''}</p>`:''}${workoutExercises(w).map(ex=>`<section class="compact-exercise"><header><h4>${E(ex.name)}</h4>${ex.sets.some(s=>workoutEstimate(s)!=null)?'<span>Est. 1RM · '+weightUnit()+'</span>':''}</header>${ex.sets.map((s,i)=>`<div class="compact-set"><span class="set-index">${s.set_number||i+1}</span><span>${workoutLoadText(s)}${s.duration_seconds!=null?' '+num(s.duration_seconds)+' sec':''}${s.distance!=null?' '+num(distanceValue(s.distance,s.distance_unit))+' '+distanceUnit():''}${s.set_type&&s.set_type!=='normal'?` <small>${E(s.set_type)}</small>`:''}</span><span class="set-estimate">${workoutEstimate(s)!=null?num(weightValue(workoutEstimate(s))):''}</span></div>`).join('')}</section>`).join('')}</section>`}



// Encode asynchronously so a full-resolution iPhone photo does not block taps.
// Keep the original dimensions when possible, then reduce quality/size to fit.
async function encodeChatPhoto(file){
 const image=new Image(),canvas=document.createElement('canvas');
 let loadTimer;
 try{
  const source=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error('Photo could not be read.'));reader.readAsDataURL(file)});
  await new Promise((resolve,reject)=>{loadTimer=setTimeout(()=>reject(new Error('Photo could not be opened. Try choosing it again.')),20000);image.onload=resolve;image.onerror=()=>reject(new Error('Photo could not be read. Try a JPEG or PNG.'));image.src=source});
  clearTimeout(loadTimer);
  let longest=Math.min(3200,Math.max(image.naturalWidth,image.naturalHeight));
  for(let sizeAttempt=0;sizeAttempt<6;sizeAttempt++,longest=Math.round(longest*.75)){
   const scale=longest/Math.max(image.naturalWidth,image.naturalHeight);
   canvas.width=Math.max(1,Math.round(image.naturalWidth*scale));canvas.height=Math.max(1,Math.round(image.naturalHeight*scale));
   const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(image,0,0,canvas.width,canvas.height);
   for(const quality of [.9,.78,.65]){
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',quality));
    if(!blob)throw new Error('Photo could not be prepared. Try choosing it again.');
    if(blob.size<=2000000)return await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(new Error('Photo could not be read.'));reader.readAsDataURL(blob)});
   }
  }
  throw new Error('Photo could not be prepared. Try a smaller image.');
 }finally{clearTimeout(loadTimer);image.src='';canvas.width=canvas.height=0}
}
async function attachChatFiles(input){if(chatUploading)return;try{const files=[...input];if(!files.length)return;if(files.some(f=>!f.type.startsWith('image/')&&f.type!=='application/pdf'&&!f.name.toLowerCase().endsWith('.pdf')))throw new Error('Attach an image or PDF.');if(chatPhotos.length+files.length>3)throw new Error('Attach up to three files at a time.');chatUploading=true;chatSending=true;render();for(const file of files){if(file.type==='application/pdf'||file.name.toLowerCase().endsWith('.pdf')){if(file.size>10000000)throw new Error('PDFs must be under 10 MB.');const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onerror=()=>reject(new Error('Could not read PDF.'));reader.onload=()=>resolve(reader.result.split(',')[1]);reader.readAsDataURL(file)});const result=await request('/api/chat/upload',{mime:'application/pdf',data:encoded});chatPhotos.push(result.id);persistChatDraft();continue}if(file.size>25000000)throw new Error('Choose a photo under 25 MB.');const encoded=await encodeChatPhoto(file);const result=await request('/api/chat/upload',{mime:'image/jpeg',data:encoded});chatPhotos.push(result.id);persistChatDraft()}}catch(error){toast(error.message)}finally{chatUploading=false;chatSending=false;render()}}
document.addEventListener('click',e=>{if(e.target.id==='chat-photos'&&!e.target.disabled)chatPickerOpen=true},true);
document.addEventListener('cancel',e=>{if(e.target.id==='chat-photos')chatPickerOpen=false},true);
document.addEventListener('change',e=>{if(e.target.id==='chat-photos'){chatPickerOpen=false;const files=[...e.target.files];e.target.value='';attachChatFiles(files)}});

function shiftMonth(month,delta){const [year,m]=month.split('-').map(Number);return new Date(Date.UTC(year,m-1+delta,1)).toISOString().slice(0,7)}
function workoutCalendar(source,month){const first=month+'-01',start=new Date(first+'T12:00:00Z').getUTCDay(),end=new Date(shiftMonth(month,1)+'-01T12:00:00Z');end.setUTCDate(0);const count=end.getUTCDate();const attended=new Set(source.workouts.filter(w=>w.day<=source.today).map(w=>w.day));return {offset:start,days:Array.from({length:count},(_,i)=>{const day=month+'-'+String(i+1).padStart(2,'0');return {day,number:i+1,state:day>source.today?'future':attended.has(day)?'attended':'absent',today:day===source.today,program:typeof programCalendarEntry==='function'?programCalendarEntry(source,day):null}})}}
function workoutCalendarView(){const current=data.today.slice(0,7),earliest=[...data.workouts.map(w=>w.day.slice(0,7)),...(data.training?.program_calendar||[]).map(w=>w.from.slice(0,7))].filter(m=>m<=current).sort()[0]||shiftMonth(current,-2),months=[];for(let m=earliest;m<=current;m=shiftMonth(m,1))months.push(m);const hasPrograms=(data.training?.program_calendar||[]).length;return `${hasPrograms?'<p class="calendar-program-key"><i aria-hidden="true"></i> Program active</p>':''}<div class="scroll-calendar"><div class="calendar-weekdays">${['S','M','T','W','T','F','S'].map(d=>`<span>${d}</span>`).join('')}</div>${months.map(month=>{const cal=workoutCalendar(data,month);return `<section class="calendar-month" data-month="${month}"><h3>${new Date(month+'-01T12:00:00').toLocaleDateString('en-US',{month:'short',year:'numeric'})}</h3><div class="calendar-days">${'<span></span>'.repeat(cal.offset)}${cal.days.map(d=>`<div class="calendar-cell"><button type="button" class="calendar-day ${d.state} ${d.today?'is-today':''} ${calendarProgramDay===d.day?'is-program-selected':''}" data-action="${d.program?'program-calendar-day':'workout-day'}" data-id="${d.day}" aria-label="${E(dateLabel(d.day))}${d.state==='attended'?', workout logged':''}${d.program?', '+E(d.program.name)+', '+E(d.program.detail):''}" ${d.state==='future'?'disabled':''}>${d.number}</button>${d.program?`<i class="calendar-program-mark ${d.program.restart?'is-period-start':''}" aria-hidden="true"></i>`:''}</div>`).join('')}</div></section>`}).join('')}${programCalendarSelection()}</div>`}

function workoutEstimate(s){const w=Number(s.weight),r=Number(s.reps),u=String(s.weight_unit||'').toLowerCase();if(!Number.isFinite(w)||w<=0||!Number.isInteger(r)||r<1||r>12||!['lb','lbs','kg'].includes(u)||/warm|assist/i.test(s.set_type||'')||/assisted/i.test(s.exercise||''))return null;return w*(u==='kg'?2.2046226218:1)*(r===1?1:1+r/30)}
function workoutExercises(w){const groups=new Map();for(const s of w.sets||[]){const key=String(s.exercise||'').trim().replace(/\s+/g,' ').toLowerCase();if(!key)continue;if(!groups.has(key))groups.set(key,{name:s.exercise,sets:[]});groups.get(key).sets.push(s)}return [...groups.values()]}
function workoutBest(sets){const candidates=sets.filter(s=>!/warm/i.test(s.set_type||''));return candidates.reduce((best,s)=>{const score=workoutEstimate(s)??(Number(s.weight)||0)*(Number(s.reps)||0),prev=best?(workoutEstimate(best)??(Number(best.weight)||0)*(Number(best.reps)||0)):-1;return score>prev||(score===prev&&s.weight===0&&(best.weight==null||s.reps>best.reps))?s:best},null)}
function strengthSeries(source){const groups=new Map();for(const w of source.workouts.filter(w=>w.day<=source.today)){for(const ex of workoutExercises(w)){const eligible=ex.sets.map((set,index)=>({set,index,value:workoutEstimate(set)})).filter(p=>p.value!==null);if(!eligible.length)continue;const best=eligible.reduce((a,b)=>b.value>a.value?b:a),key=ex.name.trim().replace(/\s+/g,' ').toLowerCase();if(!groups.has(key))groups.set(key,{name:ex.name,points:[],sessions:0});const g=groups.get(key);g.sessions++;const point={day:w.day,value:best.value,source_set:{weight:best.set.weight,weight_unit:best.set.weight_unit,reps:best.set.reps,set_number:best.set.set_number??best.index+1,session_id:w.id}},existing=g.points.find(p=>p.day===w.day);if(existing){if(point.value>existing.value)Object.assign(existing,point)}else g.points.push(point)}}return [...groups.values()].map(g=>({...g,points:g.points.sort((a,b)=>a.day.localeCompare(b.day))})).filter(g=>g.points.length>=1&&g.points.at(-1).day>=shiftDay(source.today,-60)).sort((a,b)=>b.sessions-a.sessions||b.points.at(-1).day.localeCompare(a.points.at(-1).day)||a.name.localeCompare(b.name))}
function strengthPointText(point){const date=new Date(point.day+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}),set=point.source_set;return date+' · Est. 1RM '+num(point.value)+' '+(point.unit||'lb')+(set?'\n'+weightText(set.weight,set.weight_unit)+' × '+set.reps+' reps · Set '+set.set_number:'')}

function strengthChart(g){const pts=g.points.map(p=>({...p,value:weightValue(p.value),unit:weightUnit()})),values=pts.map(p=>p.value),range=Math.max(...values)-Math.min(...values),rough=Math.max(range/3,Math.max(...values)*.04,1),power=10**Math.floor(Math.log10(rough)),step=[1,2,5,10].map(n=>n*power).find(n=>n>=rough),low=Math.max(0,Math.floor((Math.min(...values)-step*.4)/step)*step),high=Math.ceil((Math.max(...values)+step*.4)/step)*step;const first=Date.parse(pts[0].day),last=Date.parse(pts.at(-1).day),x=p=>pts.length===1?142:12+(Date.parse(p.day)-first)/(last-first||1)*260,y=v=>160-(v-low)/(high-low)*132;const ticks=[];for(let v=low;v<=high+.001;v+=step)ticks.push(v);return `<article class="strength-card"><div class="strength-chart-heading"><h3>${E(g.name)}</h3>${typeof strengthBenchmarkButton==='function'?strengthBenchmarkButton(g):''}</div><span class="strength-caption">Estimated 1RM · ${weightUnit()}${pts.length===1?' · 1 recorded day':''}</span><output class="strength-readout" aria-live="polite"></output><svg class="interactive-strength" data-chart="strength" data-points="${E(JSON.stringify(pts.map(p=>({...p,x:x(p),y:y(p.value)}))))}" tabindex="0" viewBox="0 0 340 200" role="img" aria-label="${E(g.name)} estimated one rep max in ${weightUnit()}"><title>Epley estimate from best working set, 1–12 reps. Each point is a day's best.</title>${ticks.map(v=>`<line x1="12" x2="272" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="282" y="${y(v)+5}">${num(v)}</text>`).join('')}<polyline points="${pts.map(p=>x(p)+','+y(p.value)).join(' ')}" fill="none" stroke="var(--chart-accent)" stroke-width="2.5"/>${pts.map(p=>`<circle cx="${x(p)}" cy="${y(p.value)}" r="3.5" fill="var(--paper,#fffdf6)" stroke="var(--chart-accent)" stroke-width="2"><title>${E(strengthPointText(p))}</title></circle>`).join('')}${(pts.length===1?[pts[0]]:[pts[0],pts.at(-1)]).map((p,i)=>`<text x="${x(p)}" y="190" text-anchor="${pts.length===1?'middle':i?'end':'start'}">${new Date(p.day+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric'})}</text>`).join('')}</svg></article>`}
function workoutsView(){const shown=data.workouts.filter(w=>w.day<=data.today&&(!workoutDay||w.day===workoutDay)).sort((a,b)=>b.day.localeCompare(a.day)),series=strengthSeries(data);let month='';return `<div class="history-toolbar">${workoutDay?btn(dateLabel(workoutDay)+' ×','workout-day',workoutDay,'secondary small'):'<span></span>'}${btn('Calendar','workout-calendar','','secondary small')}</div>${!workoutDay&&series.length?`<div class="strength-grid">${series.map(strengthChart).join('')}</div>`:''}<section class="workout-history">${shown.map(w=>{const m=w.day.slice(0,7),heading=m!==month?`<h2 class="history-month">${new Date(m+'-01T12:00:00').toLocaleDateString('en-US',{month:'long',year:'numeric'})}</h2>`:'';month=m;return heading+`<button type="button" class="workout-history-card" data-action="workout" data-id="${E(w.id)}"><strong>${E(w.activity)}</strong><span class="workout-card-date">${E(dateLabel(w.day))}${w.duration_minutes!=null?' · '+num(w.duration_minutes)+' min':''}</span><span class="workout-best-head"><span>Exercise</span><span>Best set</span></span>${workoutExercises(w).map(ex=>{const b=workoutBest(ex.sets);return `<span class="workout-best-row"><span>${ex.sets.length} × ${E(ex.name)}</span><span>${b?workoutLoadText(b):''}</span></span>`}).join('')}</button>`}).join('')||'<p class="muted">No workouts yet.</p>'}</section>`}


function nutritionGoalFields(){return `${field('TDEE (cal/day)','tdee','number',data.settings.tdee??'','min="0.1" step="any"')}${field('Calorie offset (cal/day)','calorie_offset','number',data.settings.calorie_offset??'','step="any" placeholder="e.g. -300 or +200"')}<p class="diet-target full" data-diet-target>${dietTargetText(data.settings.tdee,data.settings.calorie_offset)}</p>${[['Protein (g)','protein_goal_g'],['Sleep (hours)','sleep_goal_hours'],['Calories reserved for extras','calorie_reserve']].map(([l,k])=>field(l,k,'number',data.settings[k]??'','min="'+(k==='calorie_reserve'?'0':'0.1')+'" step="any"')).join('')}`}
function dietTargetText(tdee,offset){if(tdee==null&&offset==null)return `Daily target: ${foodNumber(data.settings.calorie_goal,'calories')} cal`;if(tdee==null||offset==null)return 'TDEE and offset required';const goal=Number(tdee)+Number(offset);return `Daily target: ${foodNumber(tdee,'calories')} ${Number(offset)<0?'−':'+'} ${foodNumber(Math.abs(offset),'calories')} = ${foodNumber(goal,'calories')} cal${goal<=0?' · target must be above zero':''}`}
document.addEventListener('input',e=>{if(!['tdee','calorie_offset'].includes(e.target.name))return;const f=e.target.closest('form');if(!f)return;const value=n=>f.elements[n].value===''?null:Number(f.elements[n].value);f.querySelector('[data-diet-target]').textContent=dietTargetText(value('tdee'),value('calorie_offset'))});

// Measure a detached-from-layout copy, never collapse the live editing surface.
const composerSizes=new WeakMap();
function sizeComposer(){const input=$('#chat-message');if(!input)return;const width=input.getBoundingClientRect().width,previous=composerSizes.get(input);if(previous?.value===input.value&&previous?.width===width)return;const measure=input.cloneNode(false);measure.removeAttribute('id');measure.removeAttribute('name');measure.setAttribute('aria-hidden','true');measure.tabIndex=-1;measure.value=input.value;Object.assign(measure.style,{position:'absolute',visibility:'hidden',pointerEvents:'none',width:width+'px',height:'0px',minHeight:'0px',maxHeight:'none',overflow:'hidden'});input.parentNode.append(measure);const style=getComputedStyle(input),height=Math.min(160,Math.max(parseFloat(style.minHeight)||30,measure.scrollHeight+(parseFloat(style.borderTopWidth)||0)+(parseFloat(style.borderBottomWidth)||0)));measure.remove();if(input.style.height!==height+'px')input.style.height=height+'px';composerSizes.set(input,{value:input.value,width})}
function workoutSummary(w){const count=new Set((w.sets||[]).map(s=>s.exercise)).size;return `<details class="workout-attachment"><summary><span class="workout-attachment-icon" aria-hidden="true"><svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M7 8v8M4 10v4M17 8v8M20 10v4M7 12h10"/></svg></span><span class="workout-attachment-title"><strong>${E(w.activity)}</strong><small>${E(w.date||w.day||'')}${w.duration_minutes!=null?' · '+num(w.duration_minutes)+' min':''}</small><span>${count} exercises · ${(w.sets||[]).length} sets</span></span><span class="workout-attachment-open" aria-hidden="true">↗</span></summary><div class="workout-attachment-body">${workoutReview(w,false)}</div></details>`}

function pantryProposal(p){const a=p.args;const item=id=>data.inventory.find(i=>i.item_id===id);if(p.action==='run_receive')return `<h3>Add delivery to pantry</h3>${(a.lines||[]).map(l=>`<p>${E(item(l.item_id)?.name||l.item_id)} · ${num(l.total_received_quantity)} ${E(l.unit||item(l.item_id)?.unit||'')}${l.location?' · '+E(l.location):''}</p>`).join('')}`;const i=a.expected_inventory||item(a.item_id);return `<h3>${p.action==='stock_change'?(a.kind==='remove'?'Remove from inventory':a.kind==='waste'?'Record waste':'Add groceries'):'Update pantry'}</h3><p>${E(i?.name||a.name||a.item_id)} · ${p.action==='pantry_confirm'?(a.available?'On hand':'Out'):a.quantity==='remaining'?'All remaining ('+(i?.unit==='serving'?servingCount(i.quantity):num(i?.quantity)+' '+E(i?.unit||''))+')':num(a.quantity)+' '+E(a.unit||i?.unit||'')}${a.location?' · '+E(a.location):''}</p>`}

function pendingReply(){return `<div class="pending-reply" role="status" aria-label="Sunday is thinking">${sunnyAvatar('thinking')}<span class="reply-dots" aria-hidden="true"><i></i><i></i><i></i></span></div>`}

// Account-scoped durable outbox. Older clients stored a single request.
function chatOutbox(account=data?.account.id){try{const value=JSON.parse(localStorage.getItem('sunday-chat-outbox:'+account)||'[]');return Array.isArray(value)?value:value?[value]:[]}catch{return []}}
function saveChatOutbox(rows,account=data?.account.id){const key='sunday-chat-outbox:'+account;if(rows.length)localStorage.setItem(key,JSON.stringify(rows));else localStorage.removeItem(key)}
function queueChatRequest(req,account=data.account.id){const rows=chatOutbox(account);if(!rows.some(r=>r.request_id===req.request_id))rows.push(req);saveChatOutbox(rows,account)}
function addQueuedChatTurn(req){
 if(chatState.turns.some(t=>t.id===req.request_id))return;
 chatState.turns.push({id:req.request_id,seq:Math.max(0,...chatState.turns.map(t=>t.seq||0))+1,user:req.message,chat_context:req.chat_context,attachment_ids:req.attachment_ids||[],status:req.cancelRequested?'cancelled':'queued',started_at:req.started_at||Date.now(),edit_of:req.edit_of,local:true,accepted:!!req.accepted});
}
function adoptChatHistory(fresh,sequence,checkSaved=true){
 if(sequence<chatAppliedSequence)return false;chatAppliedSequence=sequence;
 const previous=new Map(chatState.turns.map(t=>[t.id,t]));
 if(checkSaved&&fresh.turns.some(t=>(t.saved&&!previous.get(t.id)?.saved)||(t.connect_bodyspec&&!previous.get(t.id)?.connect_bodyspec))){chatStateNeedsRefresh=true;stateLoadedAt=0;stateEpoch++}
 const turns=fresh.turns.map(t=>{const old=previous.get(t.id);previous.delete(t.id);return old&&!old.save_error&&['complete','cancelled'].includes(old.status)&&['pending','queued'].includes(t.status)?old:t});
 // A send can precede the first history download. Keep it after the older replies
 // until the server assigns its sequence number.
 let last=turns.reduce((n,t)=>Math.max(n,t.seq||0),0);
 for(const turn of previous.values()){
  if(turn.local&&turn.status==='queued')turns.push({...turn,seq:++last});
  else turns.push(turn);
 }
 turns.sort((a,b)=>(a.seq||0)-(b.seq||0));
 const queued=chatOutbox().filter(r=>r.cancelRequested?!fresh.turns.some(t=>t.id===r.request_id&&['cancelled','complete'].includes(t.status)):!fresh.turns.some(t=>t.id===r.request_id));
 saveChatOutbox(queued);
 const before=JSON.stringify(chatState);chatState={...fresh,turns};queued.forEach(addQueuedChatTurn);
 return before!==JSON.stringify(chatState);
}
async function sendQueuedChat(req,account){
 const sendKey=account+':'+req.request_id;
 if(req.accepted&&!req.cancelRequested)return;
 if(chatSends.has(sendKey))return chatSends.get(sendKey);
 const sending=(async()=>{
  const id={account_id:account,request_id:req.request_id};
  const result=await request(req.cancelRequested?'/api/chat/cancel':'/api/chat/send',req.cancelRequested?id:{...id,message:req.message,attachment_ids:req.attachment_ids||[],...(req.chat_context?{chat_context:req.chat_context}:{}),...(req.edit_of?{edit_of:req.edit_of}:{})});
  const rows=chatOutbox(account),entry=rows.find(r=>r.request_id===req.request_id);
  if(entry){if(req.cancelRequested||result.status==='cancelled')saveChatOutbox(rows.filter(r=>r!==entry),account);else{entry.accepted=true;saveChatOutbox(rows,account)}}
  if(data?.account.id===account){const turn=chatState.turns.find(t=>t.id===req.request_id);if(turn){turn.accepted=true;if(result.status==='cancelled')turn.status='cancelled'}}
 })();
 chatSends.set(sendKey,sending);try{return await sending}finally{chatSends.delete(sendKey)}
}
const chatFlushes=new Map();
async function flushChatOutbox(account=data?.account.id){
 if(!account||!navigator.onLine)return;
 if(chatFlushes.has(account))return chatFlushes.get(account);
 const pending=(async()=>{for(;;){const req=chatOutbox(account).find(r=>!r.accepted||r.cancelRequested);if(!req)break;try{await sendQueuedChat(req,account)}catch(error){if(error.confirmed&&!req.cancelRequested){saveChatOutbox(chatOutbox(account).filter(r=>r.request_id!==req.request_id),account);if(data?.account.id===account){const turn=chatState.turns.find(t=>t.id===req.request_id);if(turn?.local){turn.status='failed';turn.delivery_error=error.message}render()}}throw error}}})();
 chatFlushes.set(account,pending);try{await pending}finally{chatFlushes.delete(account)}
}
async function submitChatMessage(form){
 if(!chatState.enabled||chatUploading)return;
 const account=data.account.id,message=new FormData(form).get('message')||'';
 if(!message.trim()&&!chatPhotos.length)return;
 const req={request_id:uid(),message,attachment_ids:[...chatPhotos],started_at:Date.now(),...(chatDraftContext?{chat_context:chatDraftContext}:{}),...(chatEditing?.id?{edit_of:chatEditing.id}:{})};
 queueChatRequest(req,account);addQueuedChatTurn(req);chatNotificationCommand('sent');
 chatDraft=chatEditing?.draft||'';chatPhotos=chatEditing?.photos||[];chatDraftContext=chatEditing?.draftContext||null;chatEditing=null;persistChatDraft();render({chatEnd:true});
 try{await flushChatOutbox(account);if(data?.account.id===account){render();await syncChat()}}
 catch(error){if(data?.account.id===account){render();toast(error.confirmed?error.message:'Message waiting for connection.',true)}}
}
async function stopChatTurn(turn){
 const account=data.account.id;
 if(!['pending','queued','failed'].includes(turn.status)&&!turn.save_error)return;
 // Tombstones also cover Cancel arriving before a timed-out Send reaches the server.
 const rows=chatOutbox(account);let req=rows.find(r=>r.request_id===turn.id);
 if(!req){req={request_id:turn.id,message:turn.user,attachment_ids:turn.attachment_ids||[],accepted:true};rows.push(req)}
 req.cancelRequested=true;saveChatOutbox(rows,account);
 const result=await request('/api/chat/cancel',{account_id:account,request_id:turn.id});
 if(data?.account.id!==account)return;
 saveChatOutbox(chatOutbox(account).filter(r=>r.request_id!==turn.id),account);
 turn.status=result.status;turn.local=false;
 await syncChat();
 if(result.status==='complete')toast(result.saved?'Reply already saved.':'Reply already completed.');
 render();
}
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-chat-control]');if(!button)return;event.preventDefault();
 const action=button.dataset.chatControl,account=data?.account.id;
 if(action==='cancel-edit'){chatDraft=chatEditing?.draft||'';chatPhotos=chatEditing?.photos||[];chatDraftContext=chatEditing?.draftContext||null;chatEditing=null;persistChatDraft();render();return}
 const turn=chatState.turns.find(t=>t.id===button.dataset.id);if(!turn)return;
 button.disabled=true;
 try{
  if(action==='stop')await stopChatTurn(turn);
  if(action==='edit'){
   const editContext=chatOutbox(account).find(req=>req.request_id===turn.id)?.chat_context||turn.chat_context;
   await stopChatTurn(turn);if(data?.account.id!==account)return;
   chatEditing={id:turn.id,draftContext:chatEditing?chatEditing.draftContext:chatDraftContext,draft:chatEditing?.draft??chatDraft,photos:chatEditing?.photos??[...chatPhotos]};
   chatDraftContext=editContext||null;chatDraft=turn.user;chatPhotos=[...(turn.attachment_ids||[])];persistChatDraft();render();
   $('#chat-message')?.focus({preventScroll:true});$('#chat-message')?.select();
  }
 }catch(error){toast(error.confirmed?error.message:'Couldn’t confirm the stop. Reconnecting…',true)}finally{button.disabled=false}
});
let chatPollBusy=false,chatStateRefresh=null;
async function refreshChatSavedState(){
 if(!data||!chatStateNeedsRefresh||busy)return;
 if(chatStateRefresh)return chatStateRefresh;
 const account=data.account.id,epoch=stateEpoch;
 const pending=(async()=>{
  const fresh=await request('/api/state');
  if(data?.account.id!==account||fresh.account.id!==account||epoch!==stateEpoch||busy)return;
  adoptState(fresh);chatStateNeedsRefresh=false;
  // Navigation does not invalidate saved data; preserve whichever page is now open.
  if(!$('#modal')?.open&&!document.querySelector('.main input:focus,.main select:focus,.main textarea:focus')&&!['more','training','train'].includes(view)){rememberPagePosition();render();restorePagePosition()}
 })();
 chatStateRefresh=pending;
 try{await pending}finally{if(chatStateRefresh===pending)chatStateRefresh=null}
}
let currentChatRead=null;
function readCurrentChat(account){
 if(currentChatRead?.account===account)return currentChatRead.promise;
 const sequence=++chatReadSequence;
 const etag=chatState.account_id===account&&!chatOutbox(account).length?chatState.etag:null;
 const promise=request('/api/chat',undefined,etag).then(history=>{
  if(data?.account.id!==account||(history?.account_id&&history.account_id!==account))return false;
  if(!history){focusNotificationReply();return true}
  const changed=adoptChatHistory(history,sequence);
  if(changed&&view==='chat')render();else focusNotificationReply();
  return true;
 }).finally(()=>{if(currentChatRead?.sequence===sequence)currentChatRead=null});
 currentChatRead={account,sequence,promise};
 return promise;
}
async function syncChat(){
 if(!data||document.hidden||chatPollBusy||(view!=='chat'&&!chatStateNeedsRefresh&&!chatState.turns.some(t=>['pending','queued'].includes(t.status))&&!chatOutbox().length))return;
 chatPollBusy=true;const account=data.account.id;
 try{
  // Retry delivery independently of history. The server checks the account on both writes.
  if(chatState.enabled&&chatOutbox(account).some(r=>!r.accepted||r.cancelRequested)){
   await flushChatOutbox(account).catch(()=>{});
   if(data?.account.id!==account)return;
  }
  if(!await readCurrentChat(account))return;
  chatNotificationCommand('status');
  if(data?.account.id!==account)return;
  await refreshChatSavedState();
  void markChatRead();
 }catch{if(data?.account.id===account&&view==='chat')render()}finally{chatPollBusy=false}
}
// Refreshes preserve active reading. A return from the background starts a new visit.
function resumeChat(){
 if(document.hidden)return;
 if(chatWasHidden&&view==='chat'&&!document.querySelector('dialog[open]')&&!chatPickerOpen){
  if(!focusNotificationReply())restoreChatPosition({atEnd:true});
 }
 chatWasHidden=false;
 void syncChat();
}
setInterval(syncChat,2000);
document.addEventListener('visibilitychange',()=>{if(document.hidden)chatWasHidden=true;else resumeChat()});
window.addEventListener('pagehide',()=>{chatWasHidden=true;captureChatDraft()});
window.addEventListener('pageshow',resumeChat);
window.addEventListener('online',syncChat);

// A new offline shell must never interrupt a picker, keyboard, gesture or save.
let shellRefreshPending=false,shellRefreshing=false,shellRefreshTimer=null,shellLastInteraction=0;
for(const event of ['pointerdown','pointerup','keydown','input'])document.addEventListener(event,()=>{shellLastInteraction=Date.now()},{capture:true,passive:true});
function queueShellRefresh(){shellRefreshPending=true;clearTimeout(shellRefreshTimer);shellRefreshTimer=setTimeout(refreshShellWhenIdle,1000)}
function refreshShellWhenIdle(){
 if(!shellRefreshPending||shellRefreshing)return;
 const editing=document.querySelector('dialog[open],input:focus,textarea:focus,select:focus');
 if(document.hidden||!navigator.onLine||busy||chatUploading||chatPickerOpen||chatSending||editing||(data&&liveWorkout())||Date.now()-shellLastInteraction<2000){queueShellRefresh();return}
 shellRefreshing=true;captureChatDraft();persistChatDraft();sessionStorage.setItem('sunday-view',view);location.reload();
}
if('serviceWorker' in navigator){const hadController=!!navigator.serviceWorker.controller;navigator.serviceWorker.addEventListener('controllerchange',()=>{if(hadController)queueShellRefresh()});document.addEventListener('visibilitychange',()=>{if(!document.hidden)navigator.serviceWorker.getRegistration().then(r=>r?.update()).catch(()=>{})})}

let chatDragDepth=0;
const isFileDrag=e=>Array.from(e.dataTransfer?.types||[]).includes('Files');
function clearChatDrop(){chatDragDepth=0;document.querySelector('.chat-workspace')?.classList.remove('file-dragging')}
document.addEventListener('dragenter',e=>{if(view!=='chat'||!isFileDrag(e))return;e.preventDefault();chatDragDepth++;document.querySelector('.chat-workspace')?.classList.add('file-dragging')});
document.addEventListener('dragover',e=>{if(view!=='chat'||!isFileDrag(e))return;e.preventDefault();e.dataTransfer.dropEffect=chatUploading?'none':'copy'});
document.addEventListener('dragleave',e=>{if(view!=='chat'||!isFileDrag(e))return;chatDragDepth=Math.max(0,chatDragDepth-1);if(!chatDragDepth)clearChatDrop()});
document.addEventListener('drop',e=>{if(view!=='chat'||!isFileDrag(e))return;e.preventDefault();const files=Array.from(e.dataTransfer.files);clearChatDrop();attachChatFiles(files)});
window.addEventListener('dragend',clearChatDrop);window.addEventListener('blur',clearChatDrop);

/* Live training: local edits survive navigation; server writes are serialized and retryable. */
let trainingTab='history',routineDraft=null,trainingBusy=false,trainingQueue=Promise.resolve(),trainingError='';
let trainingSyncRunning=false,trainingSyncWanted=false,trainingDebounce;
const liveKey=()=> 'sunday-live-workout:'+data.account.id;
const livePendingKey=()=>liveKey()+':pending';
const liveRestKey=()=>liveKey()+':rest';
function liveWorkout(){const server=data.training?.active;let local;try{local=JSON.parse(localStorage.getItem(liveKey()))}catch{}return local?._offlineNew?local:server&&local?.id===server.id?local:server;}
function keepLive(w){const seen=new Set();for(const row of w.sets){if(!row.client_set_id||seen.has(row.client_set_id))row.client_set_id=uid();seen.add(row.client_set_id)}localStorage.setItem(liveKey(),JSON.stringify(w));}
function liveGroups(w=liveWorkout()){const groups=new Map();(w?.sets||[]).forEach((row,index)=>{const id=row.exercise_group||row.movement_id||row.exercise;if(!groups.has(id))groups.set(id,{id,name:row.exercise,sets:[]});groups.get(id).sets.push({row,index})});return [...groups.values()]}
function livePrevious(index){const group=liveGroups().find(g=>g.sets.some(s=>s.index===index));return previousGroupSet(group,index)}
function queueTrainingSave(){trainingSyncWanted=true;if(!trainingSyncRunning){trainingQueue=syncTraining();trainingQueue.catch(()=>{})}return trainingQueue}
async function syncTraining(){
 trainingSyncRunning=true;const account=data.account.id,key=liveKey(),pendingKey=livePendingKey();
 try{while(trainingSyncWanted){trainingSyncWanted=false;if(data?.account?.id!==account)return;const w=liveWorkout();if(!w)return;if(!navigator.onLine){trainingError='Saved on this device · sync when connected';return}
  const ending=JSON.parse(sessionStorage.getItem('sunday-pending')||'null');if(ending?.action==='training_session'&&ending.original.id===w.id&&['finish','discard'].includes(ending.original.mode))return;
  let pending;try{pending=JSON.parse(localStorage.getItem(pendingKey))}catch{}
  if((pending?.workout?.id||pending?.id)!==w.id)pending=null;
  pending=pending||(w._offlineNew?{mode:'offline_commit',intent:'save',workout:structuredClone(w),request_id:uid()}:{...structuredClone(w),mode:'save',expected_revision:w.revision,request_id:uid()});
  localStorage.setItem(pendingKey,JSON.stringify(pending));
  const result=(await request('/api/action',{account_id:account,action:'training_session',args:pending})).result;
  if(readLocalJSON(pendingKey)?.request_id===pending.request_id)localStorage.removeItem(pendingKey);
  if(data?.account?.id!==account)return;
  const latest=liveWorkout();if(!latest||latest.id!==result.id)return;
  // A retry can acknowledge an older snapshot; send the current edits afterward.
  const sent=pending.workout||pending;const changed=JSON.stringify(latest.sets)!==JSON.stringify(sent.sets)||latest.activity!==sent.activity||JSON.stringify(latest.progression_decisions)!==JSON.stringify(sent.progression_decisions);
  delete latest._offlineNew;latest.revision=result.revision;localStorage.setItem(key,JSON.stringify(latest));data.training.active=result;trainingError='';
  if(changed)trainingSyncWanted=true;
 }}catch(e){trainingError=e.message;paintTrainingStatus();throw e}finally{trainingSyncRunning=false;paintTrainingStatus()}
}
function scheduleTrainingSave(){clearTimeout(trainingDebounce);trainingDebounce=setTimeout(()=>queueTrainingSave().catch(()=>{}),500)}
function paintTrainingStatus(){const el=$('#workout-sync');if(el){el.hidden=!trainingError;el.textContent=trainingError?'Saved on this device · Retry sync':''}}
function workoutInput(row,index,key,label,value,scope='live'){const replace=key==='weight'||key==='reps';return `<input type="${replace?'text':'number'}" inputmode="${key==='reps'||key==='duration_seconds'?'numeric':'decimal'}" ${replace?'autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false"':`min="0" step="${key==='duration_seconds'&&scope==='template'?'1':'any'}"`} data-${scope}-set="${index}" data-key="${key}" aria-label="${E(label)}" value="${E(value??'')}">`}
function workoutEntryValue(input){const text=input.value.trim();if(!text||(input.type!=='number'&&!/^(?:\d+(?:[.,]\d*)?|[.,]\d+)$/.test(text)))return null;const value=Number(text.replace(',','.'));return Number.isFinite(value)?value:null}
// Share replacement entry between workouts and templates, retaining the native keyboard.
const workoutValueSelector='input:is([data-live-set],[data-template-set]):is([data-key="weight"],[data-key="reps"])';
let workoutValuePress=null,workoutValueClick=null,workoutValueSelection=null;
function selectWorkoutValue(input){
 if(!input.matches?.(workoutValueSelector))return;
 const selection={input};workoutValueSelection=selection;input.select();
 // iOS can finish its native selection after the tap. Never reselect after typing.
 requestAnimationFrame(()=>{if(workoutValueSelection===selection&&document.activeElement===input)input.select()});
}
document.addEventListener('focusin',e=>selectWorkoutValue(e.target));
// WebKit may place its caret after click dispatch. Restore the highlight before
// the first edit, including digits entered before the next animation frame.
document.addEventListener('selectionchange',()=>{
 const input=workoutValueSelection?.input;
 if(input&&document.activeElement===input&&(input.selectionStart!==0||input.selectionEnd!==input.value.length))input.select();
});
for(const event of ['input','focusout'])document.addEventListener(event,e=>{if(workoutValueSelection?.input===e.target)workoutValueSelection=null});
document.addEventListener('keydown',e=>{
 if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key))workoutValueSelection=null;
 else if(workoutValueSelection?.input===e.target)e.target.select();
});
// A touch or pen tap must activate the input natively to open the iOS keyboard.
// For a mouse, defer focus until release so dragging a set can still reveal Delete.
document.addEventListener('pointerdown',e=>{
 workoutValueClick=null;workoutValuePress=null;
 if(e.pointerType!=='mouse'||!e.target.matches?.(workoutValueSelector)||e.button!==0||!e.isPrimary)return;
 workoutValuePress={input:e.target,id:e.pointerId,x:e.clientX,y:e.clientY};e.preventDefault();
},true);
document.addEventListener('pointermove',e=>{const p=workoutValuePress;if(p?.id===e.pointerId&&Math.hypot(e.clientX-p.x,e.clientY-p.y)>8)p.cancelled=true},true);
document.addEventListener('pointercancel',()=>{workoutValuePress=null},true);
document.addEventListener('pointerup',e=>{
 const p=workoutValuePress;if(!p||p.id!==e.pointerId)return;workoutValuePress=null;
 workoutValueClick={input:p.input,cancelled:p.cancelled,until:performance.now()+500};e.preventDefault();
 if(p.cancelled||!p.input.isConnected)return;
 p.input.focus({preventScroll:true});selectWorkoutValue(p.input);
},true);
document.addEventListener('click',e=>{
 if(e.isTrusted&&workoutValueClick?.input===e.target&&performance.now()<workoutValueClick.until){e.preventDefault();e.stopImmediatePropagation();const cancelled=workoutValueClick.cancelled;workoutValueClick=null;if(!cancelled)selectWorkoutValue(e.target);return}
 selectWorkoutValue(e.target);
},true);

function liveRestRow(row,index,name){const active=currentRest()?.set_index===index;return `<div class="workout-rest-slot" data-rest-set="${index}">${restTimeControl('live',index,row.rest_seconds??120,name,active)}${active?`<div class="workout-rest-timer" id="workout-rest-timer"><button class="text-btn" data-training="rest-less" aria-label="Subtract 10 seconds">−10s</button><span class="workout-rest-countdown"><small>Rest</small><span id="workout-rest-left" aria-label="Rest countdown"></span></span><button class="text-btn" data-training="rest-more" aria-label="Add 10 seconds">+10s</button><button class="text-btn rest-skip" data-training="rest-skip">Skip</button><progress id="workout-rest-progress" aria-label="Rest time remaining" max="1" value="1"></progress></div>`:''}</div>`}
function liveExercise(g){const previousSets=previousTemplateSets(g),kind=g.sets[0].row.tracking_type||'weight_reps',weighted=['weight_reps','assisted_reps'].includes(kind),timed=['duration','distance_duration'].includes(kind),distance=kind==='distance_duration';return `<section class="template-exercise live-exercise" ${supersetDecoration(g,'live')} data-live-group="${E(g.id)}"><div class="template-exercise-head"><h3>${E(g.name)}</h3>${supersetLink(g,'live')}${workoutOrderHandle('exercise','live',g.id,g.name)}<details class="template-options"><summary aria-label="Options for ${E(g.name)}">•••</summary><div>${g.sets.some(s=>!s.row.completed)?`<button data-training="swap-exercise" data-id="${E(g.id)}">Swap exercise</button>`:''}${setGroupOptions(g,'live')}<button data-training="remove-exercise" data-id="${E(g.id)}">Remove exercise</button></div></details></div>${supersetCaption(g,'live')}${repRangeControl(g,'live')}<div class="workout-set-head ${!weighted&&!distance?'single-target':''}"><span>Set</span><span>Previous</span>${weighted?`<span>${kind==='assisted_reps'?'− ':''}${weightUnit()}</span>`:distance?`<span>${distanceUnit()}</span>`:''}<span>${timed?'Seconds':'Reps'}</span><span aria-label="Completed">✓</span><span></span></div>${g.sets.map(({row,index},i)=>{const previous=previousSets[i];return swipeRow(`<div class="workout-set ${row.completed?'completed':''} ${!weighted&&!distance?'single-target':''}">${setNumberControl(row,index,i+1,'live')}<button class="template-previous" data-training="apply-previous" data-id="${index}" aria-label="${previous?'Apply '+E(previousSetText(previous))+' to '+E(g.name)+' set '+(i+1):'No previous set'}" ${previous?'':'disabled'}>${E(previousSetText(previous))||'—'}</button>${weighted?workoutInput(row,index,'weight',g.name+' set '+(i+1)+' weight in '+weightUnit(),displayInputWeight(row.weight,row.weight_unit)):distance?workoutInput(row,index,'distance',g.name+' set '+(i+1)+' distance in '+distanceUnit(),row.distance==null?'':Number(distanceValue(row.distance,row.distance_unit).toFixed(3))):''}${workoutInput(row,index,timed?'duration_seconds':'reps',g.name+' set '+(i+1)+(timed?' seconds':' reps'),timed?row.duration_seconds:row.reps)}<button type="button" class="workout-complete" data-training="complete-set" data-id="${index}" aria-pressed="${!!row.completed}" aria-label="Complete ${E(g.name)} set ${i+1}">${workoutCheckIcon}</button>${workoutOrderHandle('set','live',index,g.name+' set '+(i+1))}</div>${liveRestRow(row,index,g.name+' set '+(i+1))}`,`<button class="swipe-delete" data-training="remove-set" data-id="${index}">Delete</button>`,g.name+' set '+(i+1))}).join('')}<div class="progression-slot">${progressionMarkup(g)}</div><button class="template-add-set" data-training="add-set" data-id="${E(g.id)}">+ Add Set (${restLabel(g.sets.at(-1).row.rest_seconds??120)})</button></section>`}
function paintLiveSet(index){
 const w=liveWorkout(),row=w?.sets[index],button=$(`[data-training="complete-set"][data-id="${index}"]`);if(!row||!button)return;
 const set=button.closest('.workout-set');set.classList.toggle('completed',!!row.completed);button.setAttribute('aria-pressed',String(!!row.completed));
 for(const input of set.querySelectorAll('[data-live-set]')){const key=input.dataset.key,value=key==='weight'?displayInputWeight(row.weight,row.weight_unit):key==='distance'?(row.distance==null?'':Number(distanceValue(row.distance,row.distance_unit).toFixed(3))):row[key];if(input.value!==String(value??''))input.value=value??''}
 const rest=currentRest();
 for(const slot of document.querySelectorAll('.workout-rest-slot')){const i=Number(slot.dataset.restSet),running=rest?.set_index===i;
  if(running===!!slot.querySelector('#workout-rest-timer'))continue;
  const name=slot.querySelector('.rest-time-button')?.getAttribute('aria-label')?.replace(/ rest time$/,'')||w.sets[i].exercise;
  slot.outerHTML=liveRestRow(w.sets[i],i,name);
 }
 tickWorkoutClock();paintProgression();
}
// Keep the original control as the target while keyboards and keypads settle.
// WebKit suppresses the compatibility click after a prevented pointerdown, so
// activate once on pointerup and suppress only that gesture's following click.
let workoutControlPress=null,workoutControlClick=null,lastWorkoutTouch=null;
document.addEventListener('pointerdown',e=>{
 workoutControlClick=null;const el=e.target.closest('.workout-complete,.live-workout .template-previous');
 if(!el||el.disabled||e.button!==0||!e.isPrimary)return;
 workoutControlPress={el,id:e.pointerId,x:e.clientX,y:e.clientY,touch:e.pointerType==='touch'};e.preventDefault();
},true);
document.addEventListener('pointermove',e=>{const p=workoutControlPress;if(p?.id===e.pointerId&&Math.hypot(e.clientX-p.x,e.clientY-p.y)>14)p.cancelled=true},true);
document.addEventListener('pointercancel',()=>{if(workoutControlPress)workoutControlClick={el:workoutControlPress.el,until:performance.now()+500};workoutControlPress=null},true);
document.addEventListener('pointerup',e=>{
 const p=workoutControlPress;if(!p||p.id!==e.pointerId)return;workoutControlPress=null;if(!p.el.isConnected)return;e.preventDefault();
 const now=performance.now();workoutControlClick={el:p.el,until:now+500};if(p.cancelled)return;
 if(p.touch&&lastWorkoutTouch?.el===p.el&&now-lastWorkoutTouch.at<300)return;
 lastWorkoutTouch=p.touch?{el:p.el,at:now}:null;p.el.click();
},true);
document.addEventListener('keydown',()=>{workoutControlClick=null},true);
document.addEventListener('click',e=>{
 if(e.isTrusted&&workoutControlClick&&performance.now()<workoutControlClick.until){workoutControlClick=null;e.preventDefault();e.stopImmediatePropagation();return}
 if(e.isTrusted&&e.detail>1&&e.target.closest('.workout-complete')){e.preventDefault();e.stopImmediatePropagation()}
},true);

function workoutElapsed(w){const seconds=Math.max(0,Math.floor((Date.now()-Date.parse(w.started_at))/1000));return seconds>=3600?Math.floor(seconds/3600)+':'+restLabel(seconds%3600).padStart(5,'0'):restLabel(seconds)}
function trainView(){return templateHome()}
function activeWorkoutView(w){return `<section class="live-workout" tabindex="-1" autofocus><header class="workout-sheet-head"><button type="button" class="workout-sheet-grip" data-workout-sheet="minimize" aria-label="Minimize workout"><span></span></button><div class="workout-toolbar"><button class="text-btn workout-minimize" data-workout-sheet="minimize" aria-label="Minimize workout"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button><span id="workout-elapsed" aria-label="Elapsed workout time">${workoutElapsed(w)}</span><button type="button" class="btn small workout-finish" data-training="finish">Finish</button></div>${sessionStorage.getItem('sunday-pending')?`<p class="notice">A save needs confirmation. ${btn('Retry save','retry','','small')}</p>`:''}<button class="text-btn" id="workout-sync" data-training="sync" ${trainingError?'':'hidden'}>Saved on this device · Retry sync</button></header><div class="workout-sheet-body"><input id="live-name" class="workout-name" aria-label="Workout name" maxlength="200" value="${E(w.activity)}"><p class="workout-date">${E(dateLabel(w.date))}</p>${liveGroups(w).map(liveExercise).join('')}<button class="template-add-exercises" data-training="add-exercise">Add Exercise</button><button class="text-btn workout-discard" data-training="discard">Discard workout</button></div></section>`}
document.addEventListener('pointerdown',()=>{document.documentElement.dataset.inputModality='pointer'},true);
document.addEventListener('keydown',e=>{if(e.key==='Tab')document.documentElement.dataset.inputModality='keyboard'},true);
let workoutSheetExpanded=false,workoutSheetScroll=0;
function workoutResumeBar(){const w=liveWorkout();return w?`<button type="button" class="workout-resume" data-workout-sheet="open" aria-label="Resume workout"><span class="workout-resume-title">${E(w.activity)}</span><span class="workout-resume-time">${workoutElapsed(w)}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 15 6-6 6 6"/></svg><span class="workout-resume-progress" hidden></span></button>`:''}
function syncWorkoutSheet(redraw=false){
 let sheet=$('#workout-sheet');const w=data&&liveWorkout();
 if(!w){if(sheet?.open)closeDialog(sheet);sheet?.remove();workoutSheetExpanded=false;workoutSheetScroll=0;return}
 if(!sheet){sheet=document.createElement('dialog');sheet.id='workout-sheet';sheet.setAttribute('aria-label','Active workout');document.body.append(sheet);sheet.addEventListener('cancel',e=>{e.preventDefault();minimizeWorkout()})}
 if(redraw||sheet.dataset.workout!==w.id){const top=sheet.querySelector('.workout-sheet-body')?.scrollTop??workoutSheetScroll;setDialogContent(sheet,activeWorkoutView(w));sheet.dataset.workout=w.id;sheet.querySelector('.workout-sheet-body').scrollTop=top}
 if(workoutSheetExpanded&&!sheet.open){showDialog(sheet);sheet.querySelector('.workout-sheet-body').scrollTop=workoutSheetScroll;if(!matchMedia('(prefers-reduced-motion:reduce)').matches)sheet.animate([{transform:'translateY(100%)'},{transform:'translateY(0)'}],{duration:220,easing:'cubic-bezier(.2,.7,.2,1)'})}
 else if(!workoutSheetExpanded&&sheet.open)closeDialog(sheet);
 tickWorkoutClock();
}
function minimizeWorkout(){closeRestKeypad();const sheet=$('#workout-sheet');if(!sheet)return;workoutSheetScroll=sheet.querySelector('.workout-sheet-body')?.scrollTop||0;sheet.querySelector(':focus')?.blur();workoutSheetExpanded=false;closeDialog(sheet);sheet.style.transform='';tickWorkoutClock()}
document.addEventListener('click',e=>{const action=e.target.closest('[data-workout-sheet]')?.dataset.workoutSheet;if(action==='open'){workoutSheetExpanded=true;syncWorkoutSheet();getMovements().then(refreshLivePrevious).catch(()=>{})}if(action==='minimize')minimizeWorkout()});
let workoutSheetDrag=null,workoutSheetSuppressClickUntil=0;
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.workout-sheet-grip')||e.button!==0)return;const sheet=$('#workout-sheet');workoutSheetDrag={id:e.pointerId,y:e.clientY,sheet,dy:0};e.target.closest('.workout-sheet-grip').setPointerCapture(e.pointerId)});
document.addEventListener('pointermove',e=>{const drag=workoutSheetDrag;if(!drag||drag.id!==e.pointerId)return;drag.dy=Math.max(0,e.clientY-drag.y);drag.sheet.style.transform=`translateY(${drag.dy}px)`;e.preventDefault()},{passive:false});
function finishWorkoutSheetDrag(e){const drag=workoutSheetDrag;if(!drag||drag.id!==e.pointerId)return;workoutSheetDrag=null;if(drag.dy>8)workoutSheetSuppressClickUntil=performance.now()+400;drag.sheet.style.transform='';if(e.type!=='pointercancel'&&drag.dy>70)minimizeWorkout()}
document.addEventListener('pointerup',finishWorkoutSheetDrag);document.addEventListener('pointercancel',finishWorkoutSheetDrag);
// At the top of the list, pulling blank space down also minimizes the sheet.
let workoutPull=null;
document.addEventListener('touchstart',e=>{const body=e.target.closest('.workout-sheet-body');if(!body||body.scrollTop>0||e.touches.length!==1||e.target.closest('input,textarea,button,a,select,summary,.swipe-row'))return;workoutPull={body,x:e.touches[0].clientX,y:e.touches[0].clientY,dy:0}},{passive:true});
document.addEventListener('touchmove',e=>{const pull=workoutPull;if(!pull)return;if(e.touches.length!==1||pull.body.scrollTop>0){workoutPull=null;return}const dy=e.touches[0].clientY-pull.y,dx=e.touches[0].clientX-pull.x;if(!pull.dy&&(dy<0||Math.abs(dx)>Math.abs(dy))){workoutPull=null;return}if(dy>10&&e.cancelable){e.preventDefault();pull.dy=dy;$('#workout-sheet').style.transform=`translateY(${dy}px)`}},{passive:false});
function finishWorkoutPull(e){if(!workoutPull)return;const dy=workoutPull.dy;workoutPull=null;const sheet=$('#workout-sheet');if(sheet)sheet.style.transform='';if(e.type!=='touchcancel'&&dy>70)minimizeWorkout()}
document.addEventListener('touchend',finishWorkoutPull);document.addEventListener('touchcancel',finishWorkoutPull);

document.addEventListener('click',e=>{if(performance.now()<workoutSheetSuppressClickUntil&&e.target.closest('.workout-sheet-grip')){e.preventDefault();e.stopImmediatePropagation()}},true);

function routineEditor(){openTemplateEditor()}
function redrawTraining(){rememberPagePosition();render();restorePagePosition();syncWorkoutSheet(true)}
function refreshLivePrevious(){if(!liveWorkout())return;for(const g of liveGroups()){const previous=previousTemplateSets(g);document.querySelectorAll(`[data-live-group="${g.id}"] .template-previous`).forEach(el=>{const i=g.sets.findIndex(s=>s.index===Number(el.dataset.id)),prior=previous[i];el.textContent=previousSetText(prior)||'—';el.disabled=!prior;el.setAttribute('aria-label',prior?'Apply '+previousSetText(prior)+' to '+g.name+' set '+(i+1):'No previous set')})}}
let liveSwap=null;
function swapLiveMovement(m,w,swap){
 const group=liveGroups(w).find(g=>g.id===swap.group);
 if(w.id!==swap.workout||data.account.id!==swap.account||!group)throw Error('Reopen this workout to swap an exercise.');
 const replacement=uid(),baseline=workoutSetSlots(w.template_baseline?.sets||[],false),original=identifiedTemplateRows(w.template_baseline);
 const slots=workoutSetSlots(w.sets,false);
 for(const {row,index} of group.sets){
  if(row.completed)continue;
  const legacy=baseline.findIndex(s=>!s.client_set_id&&workoutExerciseKey(s)===workoutExerciseKey(row)&&isWorkoutWarmup(s)===isWorkoutWarmup(row)&&s.performance_set_index===slots[index].performance_set_index);
  w.sets[index]={exercise:m.name,movement_id:m.id,tracking_type:m.tracking_type,exercise_group:replacement,
   client_set_id:uid(),swap_for_set:row.swap_for_set||original[legacy]?.client_set_id||row.client_set_id,completed:false,
   weight:null,reps:null,weight_unit:weightUnit(),distance_unit:distanceUnit(),
   rest_seconds:row.rest_seconds??120,set_type:row.set_type||'normal',...(row.superset_id?{superset_id:row.superset_id}:{})};
 }
 keepLive(w);queueTrainingSave().catch(()=>{});closeDialog($('#movement-picker'));redrawTraining();
}
function addLiveMovement(id){const m=movementCatalogue.find(m=>m.id===id),w=liveWorkout();if(!m||!w)return;if(liveSwap){const swap=liveSwap;liveSwap=null;return swapLiveMovement(m,w,swap)}w.sets.push({exercise:m.name,movement_id:m.id,exercise_group:uid(),tracking_type:m.tracking_type,weight:null,reps:null,weight_unit:weightUnit(),distance_unit:distanceUnit(),rest_seconds:120,completed:false});keepLive(w);queueTrainingSave().catch(()=>{});closeDialog($('#movement-picker'));redrawTraining();$('.live-exercise:last-of-type')?.scrollIntoView({block:'nearest'})}
function currentRest(){try{const r=JSON.parse(localStorage.getItem(liveRestKey())),w=liveWorkout();if(!r||r.id!==w?.id)return null;
 // Older running timers did not record their set. Anchor them to the last completed row.
 if(!Number.isInteger(r.set_index)){r.set_index=w.sets.findLastIndex(s=>s.completed);localStorage.setItem(liveRestKey(),JSON.stringify(r))}
 return r.set_index>=0&&w.sets[r.set_index]?.completed?r:null}catch{return null}}
function tickWorkoutClock(){if(!data)return;const w=liveWorkout(),elapsed=$('#workout-elapsed'),panel=$('#workout-rest-timer');if(elapsed&&w)elapsed.textContent=workoutElapsed(w);const rest=currentRest(),remaining=rest?Math.max(0,rest.until-Date.now()):0,left=Math.ceil(remaining/1000),total=rest?.duration_ms||120000;if(panel){const active=left&&Number(panel.parentElement.dataset.restSet)===rest.set_index;panel.hidden=!active;panel.parentElement.querySelector('.template-rest').hidden=!!active;}if(left){const label=$('#workout-rest-left'),bar=$('#workout-rest-progress');if(label)label.textContent=restLabel(left);if(bar){bar.max=total;bar.value=Math.min(total,remaining)}}else if(rest){localStorage.removeItem(liveRestKey());playWorkoutRestSound();toast('Rest complete. Ready for your next set.')}const resume=$('.workout-resume');if(resume&&w){resume.querySelector('.workout-resume-title').textContent=w.activity;resume.querySelector('.workout-resume-time').textContent=left?'Rest '+restLabel(left):workoutElapsed(w);const bar=resume.querySelector('.workout-resume-progress');bar.hidden=!left;if(left)bar.style.width=Math.min(100,remaining/total*100)+'%'}paintWorkoutStates();publishNativeWorkout()}
setInterval(tickWorkoutClock,250);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)tickWorkoutClock()});
window.addEventListener('online',()=>{if(data&&liveWorkout())queueTrainingSave().catch(()=>{})});
function updateLiveInput(el){
 const w=liveWorkout();if(!w)return false;
 if(el.id==='live-name')w.activity=el.value;
 else if(el.dataset.liveSet!==undefined){
  const row=w.sets[Number(el.dataset.liveSet)];if(!row)return false;
  const key=el.dataset.key,value=workoutEntryValue(el);
  // A corrected entry can be checked immediately, even after a rejected tap.
  if(row[key]!==value)lastWorkoutTouch=null;
  row[key]=value;
  if(key==='weight')row.weight_unit=weightUnit();
  if(key==='distance')row.distance_unit=distanceUnit();
 }else return false;
 keepLive(w);scheduleTrainingSave();paintProgression();return true
}
document.addEventListener('input',e=>updateLiveInput(e.target));

document.addEventListener('click',async e=>{const el=e.target.closest('[data-training]');if(!el||trainingBusy)return;const a=el.dataset.training,id=el.dataset.id;trainingBusy=true;try{
 if(a==='new-routine'){routineDraft={name:'',sets:[]};routineEditor()}
 if(a==='edit-routine'){routineDraft=structuredClone(data.training.routines.find(r=>r.id===id));routineEditor()}
 if(a==='from-history'){const w=await action('workouts',{session_id:id},false);routineDraft={name:w.activity,sets:w.sets.map(r=>({...r,completed:false}))};closeDialog($('#modal'));routineEditor()}
 if(a==='start'){if(liveWorkout()){workoutSheetExpanded=true;closeDialog($('#modal'));syncWorkoutSheet();return}closeDialog($('#modal'));const w=offlineStartWorkout(id,el.dataset.pathId||null,el.dataset.planned||null);data.training.active=w;localStorage.removeItem(livePendingKey());localStorage.removeItem(liveRestKey());keepLive(w);routineDraft=null;trainingError='';workoutSheetExpanded=true;workoutSheetScroll=0;redrawTraining();queueTrainingSave().catch(()=>{});getMovements().then(refreshLivePrevious).catch(()=>{})}
 if(a==='add-exercise'||a==='swap-exercise'){
  const w=liveWorkout();if(!w)return;
  movementTarget='live';liveSwap=a==='swap-exercise'?{workout:w.id,account:data.account.id,group:id}:null;
  await openMovementPicker(true);
 }
 if(['add-set','remove-set','remove-exercise','apply-previous','complete-set'].includes(a)){
  const w=liveWorkout();if(!w)return;const rest=currentRest(),restRow=rest?w.sets[rest.set_index]:null;
  if(a==='add-set'){const g=liveGroups(w).find(g=>g.id===id),last=g.sets.at(-1);w.sets.splice(last.index+1,0,{...last.row,client_set_id:uid(),rpe:null,completed:false})}
  if(a==='remove-set')w.sets.splice(Number(id),1);
  if(a==='remove-exercise'){const g=liveGroups(w).find(g=>g.id===id),indices=new Set(g.sets.map(s=>s.index));w.sets=w.sets.filter((_,i)=>!indices.has(i))}
  if(a==='apply-previous'){const row=w.sets[Number(id)],prior=livePrevious(Number(id));if(prior){for(const key of ['weight','weight_unit','reps','duration_seconds','distance','distance_unit'])row[key]=prior[key]??(key==='weight_unit'?'lb':key==='distance_unit'?'km':null)}}
  if(a==='complete-set'){prepareWorkoutRestSound();const row=w.sets[Number(id)],timed=['duration','distance_duration'].includes(row.tracking_type);if(!row.completed){const value=row[timed?'duration_seconds':'reps'];if(value==null||!Number.isFinite(value)||value<=0)throw new Error(timed?'Enter a time first.':'Enter your reps first.');if(!timed&&!Number.isInteger(value))throw new Error('Reps must be whole numbers.');if(['weight_reps','assisted_reps',undefined].includes(row.tracking_type)&&(row.weight==null||row.weight<0))throw new Error('Enter your weight first.');if(row.tracking_type==='distance_duration'&&(row.distance==null||row.distance<0))throw new Error('Enter your distance first.');}row.completed=!row.completed;if(row.completed&&nextSupersetSet(w,Number(id))==null&&(row.rest_seconds??120)>0)localStorage.setItem(liveRestKey(),JSON.stringify({id:w.id,set_index:Number(id),until:Date.now()+(row.rest_seconds??120)*1000,duration_ms:(row.rest_seconds??120)*1000}));else if(row.completed||rest?.set_index===Number(id))localStorage.removeItem(liveRestKey())}
  // Keep the countdown attached to the same set when earlier rows are inserted or deleted.
  if(rest&&['add-set','remove-set','remove-exercise'].includes(a)){rest.set_index=w.sets.indexOf(restRow);if(rest.set_index<0)localStorage.removeItem(liveRestKey());else localStorage.setItem(liveRestKey(),JSON.stringify(rest))}
  keepLive(w);queueTrainingSave().catch(()=>{});if(a==='complete-set'||a==='apply-previous'){paintLiveSet(Number(id));if(a==='complete-set'&&document.activeElement?.matches('[data-live-set]'))document.activeElement.blur()}else redrawTraining();
 }
 if(a==='rest-skip'){localStorage.removeItem(liveRestKey());tickWorkoutClock()}
 if(a==='rest-more'||a==='rest-less'){const r=currentRest();if(r){const delta=a==='rest-more'?10000:-10000;r.until=Math.max(Date.now(),r.until+delta);r.duration_ms=Math.max(1,(r.duration_ms||120000)+delta);localStorage.setItem(liveRestKey(),JSON.stringify(r));publishNativeWorkout();tickWorkoutClock()}}
 if(a==='sync'){await queueTrainingSave();toast('Workout synced.')}
 if(a==='discard'){modal('Discard workout?',`<div class="workout-discard-actions"><button class="text-btn" data-action="close">Keep workout</button><button class="btn small" data-training="discard-confirm">Discard</button></div>`);return}
 if(a==='finish'||a==='discard-confirm'){
  const mode=a==='finish'?'finish':'discard';
  const w=liveWorkout();if(!w)return;
  if(a==='finish'&&!w.sets.some(s=>s.completed))throw new Error('Complete at least one set first.');
  const choice=el.dataset.templateUpdate;
  if(choice&&id!==w.id)return;
  const offer=mode==='finish'?templateUpdateOffer(w):null;
  if(offer&&!(choice==='keep'||choice==='update'||(choice==='values'&&offer.values))){
   chooseTemplateAtFinish(offer);return;
  }
  clearTimeout(trainingDebounce);
  const summary=mode==='finish'?makeWorkoutFinish(w,data.workouts,movementCatalogue):null;
  queueOfflineEnd(w,mode,{offer,choice});
  closeDialog($('#modal'));workoutSheetExpanded=false;trainingError='';
  if(mode==='finish'){view='stats';statsTab='strength'}
  redrawTraining();if(summary)showWorkoutFinish(summary);else toast('Workout discarded.');
 }
 }catch(err){if(sessionStorage.getItem('sunday-pending'))redrawTraining();if($('#modal [data-training="discard-confirm"]')){let error=$('#modal .form-error');if(!error){error=document.createElement('p');error.className='form-error';error.setAttribute('role','alert');$('#modal').append(error)}error.textContent=err.message}toast(err.message,true)}finally{trainingBusy=false}});

function selectedChartPoint(svg,clientX,index){const points=JSON.parse(svg.dataset.points);if(!points.length)return null;const box=svg.getBoundingClientRect(),x=(clientX-box.left)/box.width*svg.viewBox.baseVal.width;const point=index==null?points.reduce((a,b)=>Math.abs(b.x-x)<Math.abs(a.x-x)?b:a):points[Math.max(0,Math.min(points.length-1,index))];svg.dataset.selected=points.indexOf(point);return point}
// Single-value charts share selection, readout and point highlighting.
function inspectValueChart(svg,clientX,index,container,format,hollow=false,formatHTML=null){
 const point=selectedChartPoint(svg,clientX,index);if(!point)return;
 const output=svg.closest(container).querySelector('output');
 if(formatHTML)output.innerHTML=formatHTML(point);else output.textContent=format(point);
 svg.querySelectorAll('circle').forEach((c,i)=>{const selected=i===Number(svg.dataset.selected);c.setAttribute('r',selected?6:hollow?3.5:4);c.setAttribute('fill',selected||!hollow?'var(--chart-accent)':'var(--paper,#fffdf6)')});
}
function inspectStrength(svg,clientX,index){inspectValueChart(svg,clientX,index,'.strength-card',strengthPointText,true)}
function inspectScan(svg,clientX,index){inspectValueChart(svg,clientX,index,'.scan-chart',scanPointText,false,scanReadout)}
function progressReadout(point){const date=point?new Date(point.start+'T12:00:00').toLocaleDateString('en-US',{weekday:'long',month:'short',day:'numeric',year:'numeric'}):'';return `${date?`<span class="progress-date">${E(date)}</span>`:''}<span class="progress-metrics">${[['weight','Weight',point?.unit||weightUnit()],['calories','Calories','cal'],['protein','Protein','g']].map(([key,label,unit])=>`<span class="progress-metric"><span class="progress-metric-label">${label}<i style="background:var(--progress-${key})" aria-hidden="true"></i></span><span class="progress-metric-value">${point?.[key]!=null?`${key==='weight'?num(point[key]):foodNumber(point[key],key)} <small>${E(unit)}</small>`:''}</span></span>`).join('')}</span>`}
function progressPointText(point){return [new Date(point.start+'T12:00:00').toLocaleDateString('en-US',{weekday:'long',month:'short',day:'numeric',year:'numeric'}),point.weight!=null?num(point.weight)+' '+(point.unit||weightUnit()):null,point.calories!=null?foodNumber(point.calories,'calories')+' cal':null,point.protein!=null?foodNumber(point.protein)+' g protein':null].filter(v=>v!==null).join(' · ')}
function inspectProgress(svg,clientX,index){const point=selectedChartPoint(svg,clientX,index);if(!point)return;svg.closest('.lifetime').querySelector('output').innerHTML=progressReadout(point);const cursor=svg.querySelector('.progress-cursor');cursor.setAttribute('x1',point.x);cursor.setAttribute('x2',point.x);cursor.setAttribute('visibility','visible');svg.querySelectorAll('circle[data-day]').forEach(c=>c.setAttribute('r',c.dataset.day===point.start?6:4))}
const chartInspectors={strength:inspectStrength,progress:inspectProgress,scan:inspectScan};
function inspectChart(svg,x,index){chartInspectors[svg.dataset.chart]?.(svg,x,index)}
document.addEventListener('pointerdown',e=>{const svg=e.target.closest('svg[data-chart]');if(svg){svg.dataset.pointerFocus='true';inspectChart(svg,e.clientX);svg.setPointerCapture(e.pointerId)}});
document.addEventListener('pointermove',e=>{const svg=e.target.closest('svg[data-chart]');if(svg&&(e.buttons||svg.hasPointerCapture(e.pointerId)))inspectChart(svg,e.clientX)});
document.addEventListener('keydown',e=>{if(e.key==='Tab')document.querySelectorAll('[data-pointer-focus]').forEach(el=>delete el.dataset.pointerFocus);const svg=e.target.closest('svg[data-chart]');if(svg&&['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){delete svg.dataset.pointerFocus;e.preventDefault();const last=JSON.parse(svg.dataset.points).length-1,index=e.key==='Home'?0:e.key==='End'?last:svg.dataset.selected==null?(e.key==='ArrowLeft'?last:0):Number(svg.dataset.selected)+(e.key==='ArrowRight'?1:-1);inspectChart(svg,0,index)}});

function applyTheme(theme){setSundayTheme(theme)}
document.addEventListener('change',async e=>{if(e.target.id!=='theme-choice')return;const select=e.target,previous=data.settings.theme||'sunday',theme=select.value;select.disabled=true;applyTheme(theme);try{await action('settings',{theme});data.settings.theme=theme;toast('Appearance saved.')}catch(err){select.value=previous;applyTheme(previous);toast(err.message,true)}finally{select.disabled=false}});

let todaySyncBusy=false;
function canSyncToday(){
 const dialog=$('#modal');
 return !document.hidden&&!busy&&(dialog?.open?!!dialog.querySelector('#target-week'):view==='today');
}
async function syncToday(){
 if(!data||todaySyncBusy||!canSyncToday())return;
 const account=data.account.id,epoch=stateEpoch;
 todaySyncBusy=true;
 try{
  const fresh=await request('/api/state');
  if(epoch!==stateEpoch||data?.account.id!==account||fresh.account.id!==account||!canSyncToday())return;
  if(JSON.stringify(fresh)!==JSON.stringify(data)){rememberPagePosition();adoptState(fresh);render();restorePagePosition()}
 }catch{}finally{todaySyncBusy=false}
}
setInterval(syncToday,5000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncToday()});window.addEventListener('pageshow',syncToday);window.addEventListener('focus',syncToday);


// Keep the live textarea mounted: replacing a focused field can close the iOS keyboard.
function patchChatThread(current,next){
 const old=new Map([...current.children].filter(el=>el.dataset.turnId).map(el=>[el.dataset.turnId,el]));
 let cursor=current.firstElementChild;
 for(const incoming of [...next.children]){
  const existing=incoming.dataset.turnId?old.get(incoming.dataset.turnId):null;
  const node=existing||incoming;
  if(existing){
   existing.dataset.status=incoming.dataset.status;
   for(const selector of ['.chat-user-message','.chat-message-tools','.chat-assistant']){
    const before=existing.querySelector(selector),after=incoming.querySelector(selector);
    if(before&&after&&before.outerHTML!==after.outerHTML)before.replaceWith(after);
   }
  }
  if(node!==cursor)current.insertBefore(node,cursor);cursor=node.nextElementSibling;
 }
 while(cursor){const nextNode=cursor.nextElementSibling;cursor.remove();cursor=nextNode}
}
function patchChatSurface(html){const shell=$('.chat-shell');if(view!=='chat'||!shell||shell.dataset.account!==data.account.id)return false;const template=document.createElement('template');template.innerHTML=html;const next=template.content;for(const selector of ['.chat-thread','.compose-attachments']){const current=$(selector),replacement=next.querySelector(selector);if(current.innerHTML!==replacement.innerHTML){if(selector==='.chat-thread')patchChatThread(current,replacement);else current.innerHTML=replacement.innerHTML;}if(selector==='.chat-thread')current.setAttribute('aria-busy',replacement.getAttribute('aria-busy'))}const input=$('#chat-message'),fresh=next.querySelector('#chat-message');if(input.value!==chatDraft)input.value=chatDraft;input.disabled=fresh.disabled;$('.send-button').disabled=next.querySelector('.send-button').disabled;$('#chat-photos').disabled=next.querySelector('#chat-photos').disabled;$('.send-button').textContent=next.querySelector('.send-button').textContent;$('.chat-workspace').className=next.querySelector('.chat-workspace').className;const ref=$('.meal-reference');if(!ref.contains(document.activeElement)&&ref.outerHTML!==next.querySelector('.meal-reference').outerHTML)ref.replaceWith(next.querySelector('.meal-reference'));$('.header-tools [data-action=meal-reference]')?.setAttribute('aria-expanded',String(mealReferenceOpen));for(const selector of ['.main > .notice','.chat-layout > .notice']){document.querySelectorAll(selector).forEach(el=>el.remove());next.querySelectorAll(selector).forEach(el=>$(selector.startsWith('.main')?'.main':'.chat-layout').prepend(el.cloneNode(true)))}return true}
function captureChatDraft(){const input=$('#chat-message');if(input&&$('.chat-shell')?.dataset.account===data?.account?.id){chatDraft=input.value;persistChatDraft()}}
function dismissChatKeyboard(){captureChatDraft();$('#chat-message')?.blur()}
// The padded composer is part of the message field's tap target. Keep native
// caret placement/selection when the textarea itself is tapped.
document.addEventListener('click',e=>{if(e.target.matches('.chat-compose'))$('#chat-message')?.focus({preventScroll:true})});
let chatViewportBaseline={width:0,height:0};
function updateChatViewport(){
 const shell=$('.chat-shell');if(!shell)return;
 const viewport=window.visualViewport,mobile=matchMedia('(max-width:700px), (pointer: coarse)').matches;
 const layoutHeight=Math.max(window.innerHeight,document.documentElement.clientHeight);
 const editing=shell.contains(document.activeElement)&&document.activeElement.matches('textarea,input:not([type=file]),[contenteditable=true]');
 if(!mobile||!viewport||!editing||document.hidden){
  // WebKit can report the previous keyboard frame as the app reopens.
  // Outside text entry, let the full-screen CSS layout own the shell.
  shell.style.height='';shell.style.top='';delete shell.dataset.keyboardOpen;
  chatViewportBaseline={width:window.innerWidth,height:layoutHeight};
  return;
 }
 if(Math.abs(viewport.scale-1)>.01)return;
 // Focus can exist without a software keyboard. Wait for a real viewport reduction
 // before hiding navigation; moving the field during the initial tap disrupts iOS focus.
 const width=viewport.width,height=viewport.height;
 if(Math.abs(width-chatViewportBaseline.width)>40)chatViewportBaseline={width,height:Math.max(height,layoutHeight)};
 chatViewportBaseline.height=Math.max(chatViewportBaseline.height,height,layoutHeight);
 const open=String(chatViewportBaseline.height-height>100),heightStyle=height+'px',top=viewport.offsetTop+'px';
 if(shell.style.height!==heightStyle)shell.style.height=heightStyle;if(shell.style.top!==top)shell.style.top=top;if(shell.dataset.keyboardOpen!==open)shell.dataset.keyboardOpen=open}
let chatJumpPress=null;
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.chat-jump-bottom')||e.button!==0)return;e.preventDefault();chatJumpPress={id:e.pointerId,x:e.clientX,y:e.clientY}});
document.addEventListener('pointerup',e=>{const press=chatJumpPress;chatJumpPress=null;if(press?.id!==e.pointerId||!e.target.closest('.chat-jump-bottom')||Math.hypot(e.clientX-press.x,e.clientY-press.y)>12)return;e.preventDefault();restoreChatPosition({atEnd:true})});
document.addEventListener('pointercancel',()=>{chatJumpPress=null});
document.addEventListener('click',e=>{if(e.target.closest('.chat-jump-bottom'))restoreChatPosition({atEnd:true})});
document.addEventListener('pointerdown',e=>{if(e.target.closest('.keyboard-dismiss')){e.preventDefault();dismissChatKeyboard()}});
document.addEventListener('click',e=>{if(e.target.closest('.keyboard-dismiss'))dismissChatKeyboard();});
document.addEventListener('keydown',e=>{if(e.target.id==='chat-message'&&e.key==='Escape'){e.preventDefault();dismissChatKeyboard()}});
document.addEventListener('focusin',updateChatViewport);
window.visualViewport?.addEventListener('resize',updateChatViewport);window.visualViewport?.addEventListener('scroll',updateChatViewport);window.addEventListener('resize',updateChatViewport);window.addEventListener('pageshow',updateChatViewport);document.addEventListener('focusout',()=>requestAnimationFrame(updateChatViewport));
document.addEventListener('visibilitychange',()=>{if(document.hidden)dismissChatKeyboard();updateChatViewport()});

// Only a deliberate tap that starts in the conversation dismisses the keyboard.
// Selection drags and releases from the composer keep native text editing intact.
let chatDismissTap=null;
document.addEventListener('pointerdown',e=>{chatDismissTap=e.target.closest('.chat-thread')?{x:e.clientX,y:e.clientY,time:performance.now()}:null},{passive:true});
document.addEventListener('pointermove',e=>{if(chatDismissTap&&Math.hypot(e.clientX-chatDismissTap.x,e.clientY-chatDismissTap.y)>8)chatDismissTap=null},{passive:true});
document.addEventListener('pointercancel',()=>{chatDismissTap=null},{passive:true});
// Touch events continue during native scrolling after pointer events are cancelled.
// Observe the gesture without blocking scrolling or touching textarea gestures.
let chatKeyboardSwipe=null;
document.addEventListener('touchstart',e=>{chatKeyboardSwipe=null;if(e.touches.length!==1||document.activeElement?.id!=='chat-message'||!e.target.closest('.chat-thread')||e.target.closest('button,a,input,textarea,select,summary,[tabindex]'))return;const selection=window.getSelection();if(selection&&!selection.isCollapsed&&$('.chat-thread').contains(selection.anchorNode))return;const t=e.touches[0];chatKeyboardSwipe={id:t.identifier,x:t.clientX,y:t.clientY,time:performance.now()}},{passive:true});
document.addEventListener('touchmove',e=>{const start=chatKeyboardSwipe;if(!start)return;if(e.touches.length!==1||performance.now()-start.time>800){chatKeyboardSwipe=null;return}const t=e.touches[0];if(t.identifier!==start.id)return;const dx=t.clientX-start.x,dy=t.clientY-start.y;if(dy < -12||Math.abs(dx)>Math.max(20,Math.abs(dy))){chatKeyboardSwipe=null;return}if(dy>=40&&dy>Math.abs(dx)*1.3){chatKeyboardSwipe=null;chatDismissTap=null;dismissChatKeyboard()}},{passive:true});
for(const event of ['touchend','touchcancel'])document.addEventListener(event,()=>{chatKeyboardSwipe=null},{passive:true});
function dismissKeyboardFromThread(e){const tap=chatDismissTap;chatDismissTap=null;if(!tap||performance.now()-tap.time>750)return;if(e.target.closest('button,a,input,textarea,select,summary,[tabindex]'))return;const selection=window.getSelection();if(!selection||selection.isCollapsed||!e.currentTarget.contains(selection.anchorNode))dismissChatKeyboard()}


const goalMetrics=[['body_fat_pct','Body fat','%'],['lean_mass_lb','Lean mass','lb'],['fat_mass_lb','Fat mass','lb'],['weight_lb','Scan weight','lb'],['strength_weight','Working weight','lb'],['strength_e1rm','Estimated 1RM','lb']];
function goalValue(g,value){return value==null?'Not measured':(g.metric==='body_fat_pct'?num(value)+'%':weightText(value))+(g.metric==='strength_weight'?' × '+g.target_reps:'')}
function goalMetricLabel(g){return ({body_fat_pct:'Body Fat %',lean_mass_lb:'Lean Mass',fat_mass_lb:'Fat Mass',weight_lb:'Weight',strength_weight:'Working Weight',strength_e1rm:'Estimated 1RM'})[g.metric]||'Target'}
function goalCategory(g){const title=(g.title||'').trim(),category=title.includes(':')?title.split(':')[0].trim():title;return category.toLowerCase().replace(/[^a-z]/g,'')===goalMetricLabel(g).toLowerCase().replace(/[^a-z]/g,'')?'':category}
function goalRow(g){return `<button type="button" class="goal-row" data-action="goal-detail" data-id="${E(g.id)}"><span class="goal-row-heading"><strong>${E(goalMetricLabel(g))}: ${goalValue(g,g.target)}</strong></span>${g.exercise?`<span class="goal-exercise">${E(g.exercise)}</span>`:''}<span class="goal-current">${g.current?'Current: '+goalValue(g,g.current.value)+' · '+E(g.current.date):'No measurement yet'}${g.status!=='active'?' · '+E(g.status):g.target_met?' · Target reached':''}</span>${g.progress_percent!=null?`<svg viewBox="0 0 100 3" preserveAspectRatio="none" class="goal-progress" role="img" aria-label="${num(g.progress_percent)} percent of the change toward your goal"><rect width="100" height="3" fill="var(--line)"/><rect width="${Math.max(0,Math.min(100,g.progress_percent))}" height="3" fill="var(--sun)"/></svg>`:''}</button>`}
function goalGroups(goals){const groups=new Map();for(const g of goals){const category=goalCategory(g);if(!groups.has(category))groups.set(category,[]);groups.get(category).push(g)}return [...groups].map(([category,items])=>`<section class="goal-category">${category?`<h2>${E(category)}</h2>`:''}${items.map(goalRow).join('')}</section>`).join('')}
function goalsView(){const goals=data.goals||[],active=goals.filter(g=>['active','paused'].includes(g.status)),past=goals.filter(g=>!['active','paused'].includes(g.status));return `<header class="page-head goals-heading"><h1>Body goals</h1>${btn('Add goal','goal-new','','secondary small')}</header><section class="goals-list">${goalGroups(active)||'<p class="muted">No active goals.</p>'}</section>${past.length?`<details class="past-goals"><summary>Past goals</summary>${goalGroups(past)}</details>`:''}`}
function goalDetail(id){const g=(data.goals||[]).find(g=>g.id===id);if(!g)return;modal(goalCategory(g)||'Goal',`<div class="goal-detail"><div class="goal-target">${E(goalMetricLabel(g))}: ${goalValue(g,g.target)}</div>${g.exercise?`<p>${E(g.exercise)}${g.metric==='strength_e1rm'?' · Estimated 1RM':''}</p>`:''}<dl><div><dt>Starting</dt><dd>${goalValue(g,g.baseline?.value)}${g.baseline?' · '+E(g.baseline.date):''}</dd></div><div><dt>Latest</dt><dd>${goalValue(g,g.current?.value)}${g.current?' · '+E(g.current.date):''}</dd></div>${g.target_date?`<div><dt>Target date</dt><dd>${E(g.target_date)}</dd></div>`:''}</dl>${g.current?.set?`<p class="muted">${weightText(g.current.set.weight,g.current.set.weight_unit)} × ${num(g.current.set.reps)} reps${g.current.set.set_number?' · Set '+num(g.current.set.set_number):''}</p>`:''}${g.plan?`<p class="chat-text goal-plan">${E(g.plan)}</p>`:''}<div class="goal-actions">${btn('Edit','goal-edit',g.id,'secondary small')}${btn('Chat','nav','chat','secondary small')}<button class="btn secondary small" data-action="goal-status" data-id="${E(g.id)}" data-status="${g.status==='active'?'paused':'active'}">${g.status==='active'?'Pause':'Resume'}</button>${g.status!=='archived'?`<button class="btn secondary small" data-action="goal-status" data-id="${E(g.id)}" data-status="archived">Archive</button>`:''}</div></div>`)}
function goalForm(g){const exercises=[...new Set(data.workouts.flatMap(w=>w.sets||[]).map(s=>s.exercise))];modal(g?'Edit goal':'New goal',`<form data-form="goal"><input type="hidden" name="id" value="${E(g?.id||'')}">${field('Name','title','text',g?.title||'','required maxlength="180"')}<label class="field">Measure<select name="metric" id="goal-metric">${goalMetrics.map(([key,label])=>`<option value="${key}" ${g?.metric===key?'selected':''}>${label}</option>`).join('')}</select></label><div id="goal-exercise-fields">${field('Exercise','exercise','text',g?.exercise||'','list="goal-exercises"')}<datalist id="goal-exercises">${exercises.map(name=>`<option value="${E(name)}">`).join('')}</datalist><div id="goal-rep-field">${field('Reps','target_reps','number',g?.target_reps||'','min="1" max="100" step="1"')}</div></div><label class="field" id="goal-target-mode">Lean mass<select name="target_mode"><option value="absolute">Target weight</option><option value="gain">Gain from latest scan</option></select></label>${field('Target','target','number',g?.target==null?'':g.metric==='body_fat_pct'?g.target:displayInputWeight(g.target),'required min="0.001" step="any"')}<span class="goal-unit muted" id="goal-unit"></span>${field('Target date (optional)','target_date','date',g?.target_date||'')}<label class="field">Plan<textarea name="plan" rows="3" maxlength="6000">${E(g?.plan||'')}</textarea></label><button class="btn">Save goal</button></form>`);syncGoalFields()}
function syncGoalFields(){const metric=$('#goal-metric')?.value;if(!metric)return;const strength=metric.startsWith('strength');$('#goal-exercise-fields').hidden=!strength;$('#goal-rep-field').hidden=metric!=='strength_weight';$('#goal-target-mode').hidden=metric!=='lean_mass_lb';$('[name=exercise]').required=strength;$('[name=target_reps]').required=metric==='strength_weight';$('#goal-unit').textContent=metric==='body_fat_pct'?'%':weightUnit();}
document.addEventListener('change',e=>{if(e.target.id==='goal-metric')syncGoalFields()});

document.addEventListener('change',async e=>{if(e.target.id!=='unit-system')return;const select=e.target,previous=data.settings.unit_system||'imperial';select.disabled=true;try{await action('settings',{unit_system:select.value});data.settings.unit_system=select.value;render()}catch(err){select.value=previous;toast(err.message,true)}finally{select.disabled=false}});

// Short swipes reveal one directional action; full meal swipes perform it with Undo.
function swipeRow(content,actions,label,leading=''){return `<div class="swipe-row" ${leading?'data-swipe-commit="true"':''}><div class="swipe-actions swipe-trailing" inert>${actions}</div>${leading?`<div class="swipe-actions swipe-leading" inert>${leading}</div>`:''}<div class="swipe-surface">${content}</div><button type="button" class="swipe-toggle" aria-label="Actions for ${E(label)}" aria-expanded="false">•••</button></div>`}
// Update the shared daily totals immediately without interrupting the swiped row.
function paintMealProgress(){
 if(view!=='today')return;
 const next=document.createElement('template');next.innerHTML=todayView();
 for(const selector of ['.day-stats','.lifetime']){const current=$(selector),replacement=next.content.querySelector(selector);if(current&&replacement)current.replaceWith(replacement)}
}
function renderMealChange(){rememberPagePosition();render();restorePagePosition()}
async function commitPlannedMeal(id,eaten,row,selectedBatch){
 const meal=findPlannedMeal(id);if(!meal||meal.status!=='planned')throw new Error('This meal is no longer planned.');
 const original=structuredClone(meal),account=data.account.id,previous={daily:data.daily,plans:data.plans,inventory:data.inventory};
 const recipe=meal.recipe_override||data.recipes.find(r=>r.recipe_id===meal.recipe_id);
 const matches=eaten&&recipe?preparedFor(recipe,meal.date,meal.servings):[];
 if(eaten&&selectedBatch===undefined&&matches.length>1){
  modal('Choose a batch',matches.map(batch=>`<button type="button" class="prepared-batch-row" data-action="planned-batch-eat" data-slot-id="${E(id)}" data-id="${E(batch.item_id)}"><span>${E(targetDate(batch.prepared_date))}<small>${E(batchBalance(batch))}</small></span><span aria-hidden="true">›</span></button>`).join(''));
  return;
 }
 const batch=selectedBatch===undefined?matches[0]:matches.find(b=>b.item_id===selectedBatch);
 if(selectedBatch!==undefined&&!batch)throw new Error('This batch is no longer available.');
 const args=eaten?{event_id:uid(),date:meal.date,plan_slot:meal.slot,recipe_id:meal.recipe_id,expected_plan:original,prepared:batch?0:meal.servings,eaten:meal.servings,...(batch?{mode:'leftover',batch_id:batch.item_id}:{})}:{date:meal.date,slot:meal.slot,status:'skipped',expected_slot:original};
 const settling=animateMealSwipe(row,eaten?1:-1);let optimistic=true;
 if(batch)data.inventory=data.inventory.map(i=>i.item_id===batch.item_id?{...i,quantity:i.quantity-meal.servings}:i);
 data.plans=structuredClone(data.plans);findPlannedMeal(id).status=eaten?'cooked':'skipped';
 if(eaten&&recipe&&Number.isFinite(recipe.calories)&&Number.isFinite(recipe.protein)){
  data.daily=structuredClone(data.daily);let day=data.daily.find(d=>d.day===meal.date);
  if(!day){day={day:meal.date};data.daily.push(day)}
  day.calories=(day.calories||0)+recipe.calories*meal.servings;day.protein_g=(day.protein_g||0)+recipe.protein*meal.servings;
 }
 paintMealProgress();
 // Once the slide finishes, close the gap even on a slow connection.
 void settling.then(()=>{if(optimistic&&data?.account.id===account&&view==='today')renderMealChange()});
 let result;
 try{result=await action(eaten?'meal':'plan_slot',args)}catch(error){
  optimistic=false;await settling;
  if(data?.account.id===account){data.daily=previous.daily;data.plans=previous.plans;data.inventory=previous.inventory;renderMealChange()}
  throw error;
 }
 await settling;optimistic=false;if(data?.account.id!==account)return;
 if(eaten){
  // The acknowledgement is authoritative, including changes from another device.
  if(result.daily_totals){let day=data.daily.find(d=>d.day===meal.date);if(!day){day={day:meal.date};data.daily.push(day)}Object.assign(day,{calories:result.daily_totals.calories,protein_g:result.daily_totals.protein_g})}
  quickLogs.set(result.event_id,result);
 }else{data.plans=data.plans.map(p=>p.week===result.week?result:p)}
 closeDialog($('#modal'));renderMealChange();
 // A refresh failure must never undo an already acknowledged save.
 try{await refresh()}catch{stateLoadedAt=0}
 if(eaten)toast('Meal logged.',false,result.event_id);
 else{const removed=result.meals.find(m=>m.date===meal.date&&m.slot===meal.slot),token=uid();removedPlans.set(token,removed);toast('Removed from today.',false,token,'undo-plan-remove')}
}
function plannedSwipeCard(r){const id=r._plan.date+':'+r._plan.slot;return swipeRow(`<button type="button" class="meal-title-button meal-swipe-content" data-action="planned-detail" data-id="${E(id)}"><span class="today-meal-symbol"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4v5a3 3 0 0 0 6 0V4M8 4v16M17 4c-2 2-3 5-3 8h4M18 4v16"/></svg></span><span class="today-meal-copy"><strong>${E(r.name)}</strong><span class="recipe-meta">${foodNumber(r.calories,'calories')} cal · ${foodNumber(r.protein)}g protein</span></span></button>`,`<button class="swipe-delete" data-action="planned-remove" data-id="${E(id)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg><span>Remove</span></button>`,r.name,`<button class="swipe-eaten" data-action="planned-eat" data-id="${E(id)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg><span>Eaten</span></button>`)}
function swipeTray(row,direction){return row.querySelector(direction>0?'.swipe-leading':'.swipe-trailing')}
function swipeRevealWidth(row,tray){return row.dataset.swipeCommit?(parseFloat(getComputedStyle(row).getPropertyValue("--meal-swipe-reveal"))||88):tray?.offsetWidth||0}
function paintSwipe(row,offset){row.dataset.swipeOffset=offset;row.querySelector('.swipe-surface').style.transform=offset?`translate3d(${offset}px,0,0)`:'';row.dataset.swipeDirection=offset>0?'right':offset<0?'left':''}
function isSetSwipe(row){return !!row.closest('.template-exercise')}
function resistedSetOffset(travel,left){
 if(travel>0)return 0;
 if(travel>=-left)return travel;
 return -left-40*(1-Math.exp((travel+left)/40));
}
function revealSwipe(row,open,direction=-1){
 if(!row?.isConnected)return;
 document.querySelectorAll('.swipe-row.is-open').forEach(other=>{if(other!==row)revealSwipe(other,false)});
 const tray=swipeTray(row,direction);open=!!(open&&tray);
 if(isSetSwipe(row)&&!matchMedia('(prefers-reduced-motion:reduce)').matches){
  row.dataset.swipeSettleDirection=direction>0?'right':'left';row.classList.add('is-settling');
 }
 row.classList.toggle('is-open',open);row.querySelectorAll('.swipe-actions').forEach(el=>el.inert=!(open&&el===tray));
 row.querySelector('.swipe-toggle').setAttribute('aria-expanded',String(open));paintSwipe(row,open?direction*swipeRevealWidth(row,tray):0);
}
document.addEventListener('transitionend',e=>{if(e.propertyName==='transform'&&e.target.matches('.swipe-surface'))e.target.parentElement.classList.remove('is-settling')});
let rowSwipe=null,suppressSwipeClickUntil=0;
document.addEventListener('pointerdown',e=>{
 suppressSwipeClickUntil=0;const row=e.target.closest('.swipe-row');
 if(!row){document.querySelectorAll('.swipe-row.is-open').forEach(r=>revealSwipe(r,false));return}
 const workoutRow=isSetSwipe(row);if(e.target.closest('[data-order-kind]'))return;
 if(row.classList.contains('is-committing')||e.button!==0||!e.isPrimary||e.target.closest('select,textarea,.swipe-actions,.swipe-toggle')||(!workoutRow&&e.target.matches('input')&&e.target===document.activeElement))return;
 rowSwipe={row,workoutRow,pointer:e.pointerId,x:e.clientX,y:e.clientY,lastX:e.clientX,lastTime:e.timeStamp,velocity:0,active:false,origin:new DOMMatrixReadOnly(getComputedStyle(row.querySelector('.swipe-surface')).transform).m41,width:row.clientWidth,left:swipeRevealWidth(row,swipeTray(row,-1)),right:swipeTray(row,1)?swipeRevealWidth(row,swipeTray(row,1)):0,frame:0};
});
document.addEventListener('pointermove',e=>{
 const s=rowSwipe;if(!s||s.pointer!==e.pointerId)return;const dx=e.clientX-s.x,dy=e.clientY-s.y;
 if(!s.active){
  if(Math.abs(dy)>8&&Math.abs(dy)>Math.abs(dx)){rowSwipe=null;return}
  if(Math.abs(dx)<8||Math.abs(dx)<Math.abs(dy)*1.2)return;
  s.active=true;if(workoutControlPress?.id===e.pointerId)workoutControlPress.cancelled=true;
  s.row.classList.remove('is-settling');s.row.classList.add('is-dragging');s.row.setPointerCapture(e.pointerId);
 }
 e.preventDefault();const dt=e.timeStamp-s.lastTime;
 if(dt>0)s.velocity=.6*s.velocity+.4*(e.clientX-s.lastX)/dt;
 s.lastX=e.clientX;s.lastTime=e.timeStamp;
 // Remove the recognition threshold from set movement so it begins without a jump.
 s.travel=s.origin+(s.workoutRow?Math.sign(dx)*Math.max(0,Math.abs(dx)-8):dx);
 const limit=s.row.dataset.swipeCommit?s.width*.95:null;
 s.offset=s.workoutRow?resistedSetOffset(s.travel,s.left):Math.max(-(limit??s.left),Math.min(s.right?(limit??s.right):0,s.travel));
 if(!s.frame)s.frame=requestAnimationFrame(()=>{s.frame=0;if(s.row.isConnected)paintSwipe(s.row,s.offset)});
},{passive:false});
function finishRowSwipe(e){
 const s=rowSwipe;if(!s||s.pointer!==e.pointerId)return;rowSwipe=null;if(!s.active)return;
 cancelAnimationFrame(s.frame);paintSwipe(s.row,s.offset);
 // Commit the final finger position before starting the settling transition.
 if(s.workoutRow)s.row.querySelector('.swipe-surface').getBoundingClientRect();
 s.row.classList.remove('is-dragging');if(s.row.hasPointerCapture(e.pointerId))s.row.releasePointerCapture(e.pointerId);
 suppressSwipeClickUntil=performance.now()+350;
 if(e.type==='pointercancel'){revealSwipe(s.row,!!s.origin,Math.sign(s.origin)||-1);return}
 if(s.workoutRow){
  const dx=s.lastX-s.x,velocity=e.timeStamp-s.lastTime<100?s.velocity:0;
  const flick=Math.abs(dx)>18&&Math.abs(velocity)>.45;
  revealSwipe(s.row,flick?velocity<0:s.offset<-s.left*.4,-1);return;
 }
 const direction=Math.sign(s.offset),tray=swipeTray(s.row,direction);
 if(s.row.dataset.swipeCommit&&tray&&Math.abs(s.travel)>=Math.max(100,s.width*.35)&&!busy){s.row.classList.add('is-open');s.row.querySelectorAll('.swipe-actions').forEach(el=>el.inert=el!==tray);tray.querySelector('button').click();return}
 revealSwipe(s.row,!!tray&&Math.abs(s.offset)>Math.min(40,swipeRevealWidth(s.row,tray)/3),direction);
}
document.addEventListener('pointerup',finishRowSwipe);document.addEventListener('pointercancel',finishRowSwipe);
function animateMealSwipe(row,direction){if(!row)return Promise.resolve();row.classList.add('is-committing');row.dataset.swipeDirection=direction>0?'right':'left';if(matchMedia('(prefers-reduced-motion:reduce)').matches)return Promise.resolve();const surface=row.querySelector('.swipe-surface'),start=getComputedStyle(surface).transform,height=row.getBoundingClientRect().height;const slide=surface.animate([{transform:start==='none'?'translateX(0)':start},{transform:`translateX(${direction*row.clientWidth}px)`}],{duration:170,easing:'cubic-bezier(.2,.7,.2,1)',fill:'forwards'});const collapse=row.animate([{height:height+'px',opacity:1,offset:0},{height:height+'px',opacity:1,offset:.45},{height:'0px',opacity:0}],{duration:300,easing:'cubic-bezier(.2,.7,.2,1)',fill:'forwards'});row._swipeAnimations=[slide,collapse];return Promise.all([slide.finished,collapse.finished]).catch(()=>{})}
function restoreMealSwipe(row){if(!row)return;row._swipeAnimations?.forEach(a=>a.cancel());row.classList.remove('is-committing');if(row.isConnected)revealSwipe(row,false)}
document.addEventListener('click',e=>{const row=e.target.closest('.swipe-row');if(!row)return;if(performance.now()<suppressSwipeClickUntil&&!e.target.closest('.swipe-actions,.swipe-toggle')){e.preventDefault();e.stopImmediatePropagation();return}if(e.target.closest('.swipe-toggle')){revealSwipe(row,!row.classList.contains('is-open'),swipeTray(row,1)?1:-1);return}if(row.classList.contains('is-open')&&e.target.closest('.swipe-surface')){revealSwipe(row,false);if(!e.target.closest('.workout-complete')){e.preventDefault();e.stopImmediatePropagation()}}},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'){const surface=e.target.closest('dialog')||document,open=surface.querySelector('.swipe-row.is-open');if(open){e.preventDefault();e.stopPropagation();revealSwipe(open,false);open.querySelector('.workout-order-handle,.swipe-toggle').focus({preventScroll:true})}return}const row=e.target.closest('.swipe-row');if(!row||e.target.matches('input,textarea,select'))return;if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();const direction=e.key==='ArrowRight'?1:-1,tray=swipeTray(row,direction);revealSwipe(row,!!tray,direction);(tray?.querySelector('button')||row.querySelector('.workout-order-handle,.swipe-toggle')).focus({preventScroll:true})}});

// Keep page switching away from row swipes, interactive charts and text editing.
// A keyboard/picker can move the tab bar under a finger. A tab only responds
// when the same navigation control was pressed, never to a retargeted release.
let navigationPress=null;
document.addEventListener('pointerdown',e=>{navigationPress={control:e.target.closest('[data-action="nav"]'),id:e.pointerId,cancelled:false}},true);
document.addEventListener('pointercancel',e=>{if(navigationPress?.id===e.pointerId)navigationPress.cancelled=true},true);
document.addEventListener('click',e=>{
 const control=e.target.closest('[data-action="nav"]');
 if(!control||!e.isTrusted||e.detail===0)return;
 if(!navigationPress||navigationPress.cancelled||navigationPress.control!==control){e.preventDefault();e.stopImmediatePropagation()}
},true);
let pageTabGesture=null,pageTabSuppressClick=0;
document.addEventListener('pointerdown',e=>{const nav=e.target.closest('.page-tabs');if(!nav||e.button!==0)return;pageTabGesture={id:e.pointerId,x:e.clientX,y:e.clientY,nav};},{passive:true});
document.addEventListener('pointerup',e=>{const g=pageTabGesture;pageTabGesture=null;if(!g||g.id!==e.pointerId||!g.nav.contains(e.target))return;const dx=e.clientX-g.x,dy=e.clientY-g.y;if(Math.abs(dx)<42||Math.abs(dy)>24)return;const index=primaryPages.findIndex(([id])=>id===view),next=index+(dx<0?1:-1);if(index<0||next<0||next>=primaryPages.length)return;pageTabSuppressClick=Date.now()+400;navigate(primaryPages[next][0]);});
document.addEventListener('pointercancel',()=>{pageTabGesture=null},{passive:true});
document.addEventListener('click',e=>{if(Date.now()<pageTabSuppressClick&&e.target.closest('.page-tabs')){e.preventDefault();e.stopImmediatePropagation()}},true);

// Sunny reacts only while visible, with no device permissions or continuous JS loop.
const sunnyLife={node:null,observer:null,timer:null,finish:null,frame:null,animation:null,visible:false,lastScroll:0,lastHeight:0,idleMove:0};
const sunnyReducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
// Shared lifecycle; each character supplies its own gestures and movement response.
const sunnyPersonalities={
 sun:{moves:[['sunny-wave',1800],['sunny-adjust',1800]],tilt:10,force:.18,lift:2,duration:700,rebound:.25},
 moon:{moves:[['moon-nod',2200],['moon-side-eye',2600],['moon-doze',2800]],tilt:4,force:.08,lift:.8,duration:900,rebound:.1}
};
const sunnyGestureClasses=Object.values(sunnyPersonalities).flatMap(p=>p.moves.map(([name])=>name));
function sunnyPersonality(node=sunnyLife.node){return sunnyPersonalities[node?.classList.contains('sunny-moon')?'moon':'sun']}
function clearSunnyGesture(){clearTimeout(sunnyLife.finish);sunnyLife.node?.classList.remove(...sunnyGestureClasses)}
function stopSunnyMotion(){clearTimeout(sunnyLife.timer);clearSunnyGesture();cancelAnimationFrame(sunnyLife.frame);sunnyLife.timer=null;sunnyLife.frame=null;sunnyLife.animation?.cancel();sunnyLife.animation=null;if(sunnyLife.node)delete sunnyLife.node.dataset.motion}
function scheduleSunnyIdle(delay=12000){clearTimeout(sunnyLife.timer);if(!sunnyLife.node?.isConnected||!sunnyLife.visible||document.hidden||sunnyReducedMotion.matches||sunnyLife.node.dataset.state!=='idle')return;sunnyLife.timer=setTimeout(playSunnyIdle,delay)}
function playSunnyIdle(){const node=sunnyLife.node;if(!node?.isConnected||!sunnyLife.visible||document.hidden||sunnyReducedMotion.matches||node.dataset.state!=='idle')return;clearSunnyGesture();const moves=sunnyPersonality(node).moves,[move,duration]=moves[sunnyLife.idleMove++%moves.length];node.classList.add(move);sunnyLife.finish=setTimeout(()=>node.classList.remove(move),duration);scheduleSunnyIdle(18000+Math.random()*10000)}
function sunnyActivity(){clearSunnyGesture();scheduleSunnyIdle()}
function nudgeSunny(delta){
 sunnyActivity();if(!sunnyLife.visible||document.hidden||sunnyReducedMotion.matches||!sunnyLife.node?.isConnected)return;
 cancelAnimationFrame(sunnyLife.frame);sunnyLife.frame=requestAnimationFrame(()=>{
  if(document.hidden||sunnyReducedMotion.matches||!sunnyLife.visible){sunnyLife.frame=null;return}
  const node=sunnyLife.node,mover=node?.querySelector('.sunny-motion');if(!mover)return;
  const profile=sunnyPersonality(node),tilt=Math.max(-profile.tilt,Math.min(profile.tilt,delta*profile.force)),lift=Math.max(-profile.lift,Math.min(profile.lift,delta*.035)),start=getComputedStyle(mover).transform;
  sunnyLife.animation?.cancel();node.dataset.motion=delta>0?'down':'up';
  const animation=mover.animate([{transform:start==='none'?'rotate(0deg)':start},{transform:`translateY(${lift}px) rotate(${tilt}deg)`,offset:.2},{transform:`rotate(${-tilt*profile.rebound}deg)`,offset:.6},{transform:'translateY(0) rotate(0deg)'}],{duration:profile.duration,easing:'ease-out'});
  sunnyLife.animation=animation;animation.finished.then(()=>{if(sunnyLife.animation===animation){delete node.dataset.motion;sunnyLife.animation=null}}).catch(()=>{});sunnyLife.frame=null;
 });
}
function syncSunnyLife(){const node=document.querySelector('.sunny-footer .sunny');if(node===sunnyLife.node)return;stopSunnyMotion();sunnyLife.observer?.disconnect();sunnyLife.node=node;sunnyLife.visible=false;if(!node)return;sunnyLife.lastScroll=document.querySelector('.chat-thread')?.scrollTop||0;sunnyLife.lastHeight=window.visualViewport?.height||innerHeight;sunnyLife.observer=new IntersectionObserver(entries=>{sunnyLife.visible=entries[0]?.isIntersecting===true&&entries[0].intersectionRatio>=.5;if(sunnyLife.visible)scheduleSunnyIdle();else stopSunnyMotion()},{threshold:.5});sunnyLife.observer.observe(node)}
document.addEventListener('scroll',e=>{if(!e.target.matches?.('.chat-thread'))return;const top=e.target.scrollTop,delta=top-sunnyLife.lastScroll;sunnyLife.lastScroll=top;if(delta)nudgeSunny(delta)},{capture:true,passive:true});
for(const event of ['pointerdown','keydown','input'])document.addEventListener(event,sunnyActivity,{passive:true});
function sunnyViewportMove(){const height=window.visualViewport?.height||innerHeight,delta=height-sunnyLife.lastHeight;sunnyLife.lastHeight=height;if(delta)nudgeSunny(delta*.2)}
window.visualViewport?.addEventListener('resize',sunnyViewportMove,{passive:true});
window.addEventListener('resize',sunnyViewportMove,{passive:true});
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopSunnyMotion();else scheduleSunnyIdle()});
sunnyReducedMotion.addEventListener('change',()=>{stopSunnyMotion();scheduleSunnyIdle()});

let replyNotificationStatus='disabled',chatReadBusy=false;
const readChatReplies=new Set();
function chatNotificationCommand(kind,extra={}){if(data?.account.id)window.webkit?.messageHandlers?.sunday?.postMessage({action:'chatNotifications',kind,account:data.account.id,...extra})}
async function markChatRead(){
 if(view!=='chat'||document.hidden||chatReadBusy||!data?.account.id)return;
 const account=data.account.id,ids=chatState.turns.filter(t=>t.status==='complete'&&!readChatReplies.has(account+':'+t.id)).map(t=>t.id).slice(-200);
 if(!ids.length)return;
 chatReadBusy=true;
 try{await request('/api/chat/read',{turn_ids:ids});ids.forEach(id=>readChatReplies.add(account+':'+id));if(data?.account.id===account)chatNotificationCommand('read',{ids})}catch{}finally{chatReadBusy=false}
}
function selectNotificationChat(){
 if(view!=='chat'){
  if(data){rememberPagePosition();closeDialog($('#modal'))}
  view='chat';sessionStorage.setItem('sunday-view',view);
 }
}
function focusNotificationReply(){
 if(!pendingChatOpen||pendingChatOpen.account!==data?.account.id||view!=='chat'||document.hidden)return false;
 const thread=chatScroll.thread;
 const reply=thread?.querySelector('.chat-turn[data-status="complete"][data-turn-id="'+CSS.escape(pendingChatOpen.turn_id)+'"] .chat-assistant');
 if(!reply)return false;
 const opened=pendingChatOpen.turn_id;
 pendingChatOpen=null;
 chatWasHidden=false;
 if(opened===chatState.turns.at(-1)?.id)restoreChatPosition({atEnd:true});
 else{
  thread.scrollTop+=reply.getBoundingClientRect().top-thread.getBoundingClientRect().top;
  chatScroll.position=readChatPosition(thread);
  chatScroll.top=thread.scrollTop;
  updateChatJumpButton();
 }
 chatNotificationCommand('ack',{turn_id:opened});void markChatRead();
 return true;
}
// An envelope has already been authenticated against this WebView's session by iOS.
function useDeliveredReply(payload){
 const turn=payload.turn;
 if(!turn||turn.id!==payload.turn_id||turn.status!=='complete'||typeof turn.assistant!=='string')return false;
 if(!data){
  const cached=readLocalJSON(offlineCacheKey);
  if(cached?.account?.id!==payload.account){showReplyPreview(turn);return true}
  adoptState(cached,true);
 }
 selectNotificationChat();
 const previous=chatState.turns.find(row=>row.id===turn.id);
 if(previous?.status!=='complete'){
  const turns=chatState.turns.filter(row=>row.id!==turn.id);
  turns.push({...previous,...turn,local:false,job_status:'complete'});
  chatState={...chatState,enabled:true,turns:turns.sort((a,b)=>a.seq-b.seq)};
 }
 if(!focusNotificationReply())render();
 return true;
}
window.SundayChatNotifications={receive:async payload=>{
 if(payload.kind==='open'){
  if(!payload.turn_id||!payload.account||(data&&payload.account!==data.account.id))return false;
  pendingChatOpen=payload;
  if($('#modal')?.open)closeDialog($('#modal'));
  if(useDeliveredReply(payload)){
   if(!pendingChatOpen&&navigator.onLine)void readCurrentChat(payload.account).catch(()=>{});
   return true;
  }
  if(!data){showOpeningChat();return !pendingChatOpen}
  if(view!=='chat'){selectNotificationChat();render()}
  if(!pendingChatOpen||focusNotificationReply())return true;
  const joined=currentChatRead?.account===payload.account;
  try{
   await readCurrentChat(payload.account);
   // A poll started before the tap may have captured the turn while it was still pending.
   if(joined&&pendingChatOpen===payload&&data?.account.id===payload.account)await readCurrentChat(payload.account);
  }catch{/* Keep the tap pending for the next successful poll. */}
  return !pendingChatOpen;
 }
 if(!data?.account.id||payload.account!==data.account.id)return false;
 if(payload.kind==='status'){replyNotificationStatus=payload.status;const label=document.querySelector('[data-chat-notifications] span');if(label)label.textContent=payload.status==='enabled'?'On':payload.status==='denied'?'Settings':'Off';return true}
 if(payload.kind==='register'){try{const result=await request('/api/chat/device',payload);return !!result.configured}catch{return false}}
 return false;
}};
window.webkit?.messageHandlers?.sunday?.postMessage({action:'chatNotifications',kind:'ready'});
document.addEventListener('click',event=>{if(event.target.closest('[data-chat-notifications]'))chatNotificationCommand(replyNotificationStatus==='enabled'?'disable':'enable')});
