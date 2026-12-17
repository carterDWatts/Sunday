/* Shared set controls: contextual choices and a cancellable superset editor. */
const setKinds={normal:'Working set',warmup:'Warm-up',drop:'Drop set',failure:'Failure'};
const setMarks={normal:'1',warmup:'W',drop:'D',failure:'F'};
function setNumberControl(row,index,ordinal,target){return `<button type="button" class="template-set-number set-tools-number" data-kind="${row.set_type||'normal'}" data-set-tools="options" data-target="${target}" data-index="${index}" aria-label="Set ${ordinal} options">${row.set_type&&row.set_type!=='normal'?setMarks[row.set_type]:ordinal}${target==='live'&&row.rpe!=null?`<small>${row.rpe}</small>`:''}${target==='live'?'<small class="workout-next" hidden></small>':''}</button>`}
function setGroupOptions(g,target){return `<button type="button" data-set-tools="warmup-add" data-target="${target}" data-group="${E(g.id)}">Add warm-up set</button><button type="button" data-set-tools="superset" data-target="${target}" data-group="${E(g.id)}">${g.sets[0].row.superset_id?'Edit superset':'Create superset'}</button>`}
function supersetCaption(){return ''}
function supersetPeers(g,target){const groups=target==='live'?liveGroups():templateGroups(),id=g.sets[0]?.row.superset_id;return id?groups.filter(x=>x.sets[0].row.superset_id===id):[]}
function supersetDecoration(g,target){if(supersetPeers(g,target).length<2)return '';const groups=target==='live'?liveGroups():templateGroups(),ids=[...new Set(groups.map(x=>x.sets[0].row.superset_id).filter(Boolean))],index=ids.indexOf(g.sets[0].row.superset_id);return `data-superset="${index%3}"`}
function supersetLink(g,target){return supersetPeers(g,target).length>1?`<button type="button" class="superset-link" data-set-tools="superset" data-target="${target}" data-group="${E(g.id)}" aria-label="Edit superset for ${E(g.name)}">${menuIcon('link')}</button>`:''}
function setToolsRows(target){return target==='live'?liveWorkout()?.sets:routineDraft?.sets}
function saveSetTools(target,rows){if(target==='live'){const w=liveWorkout(),rest=currentRest(),restId=rest&&w.sets[rest.set_index]?.client_set_id;w.sets=rows;keepLive(w);if(rest){const index=rows.findIndex(r=>r.client_set_id===restId);if(index<0)localStorage.removeItem(liveRestKey());else localStorage.setItem(liveRestKey(),JSON.stringify({...rest,set_index:index}))}queueTrainingSave().catch(()=>{});redrawTraining()}else{routineDraft.sets=rows;persistTemplate();openTemplateEditor()}}
function nextSupersetSet(w,index){const row=w.sets[index];if(!row?.superset_id||row.set_type==='warmup')return null;const groups=liveGroups(w).filter(g=>g.sets[0].row.superset_id===row.superset_id),current=groups.findIndex(g=>g.sets.some(s=>s.index===index));if(current<0||current===groups.length-1)return null;const round=groups[current].sets.filter(s=>s.row.set_type!=='warmup').findIndex(s=>s.index===index);for(const g of groups.slice(current+1)){const next=g.sets.filter(s=>s.row.set_type!=='warmup')[round];if(next&&!next.row.completed)return next.index}return null}
let supersetDraft=null;
function openSupersetPicker(target,groupId){
 const rows=setToolsRows(target),groups=target==='live'?liveGroups({sets:rows}):templateGroups(),group=groups.find(g=>g.id===groupId);if(!group)return;
 const pair=group.sets[0].row.superset_id;
 supersetDraft={target,account:data.account.id,owner:target==='live'?liveWorkout().id:routineDraft,selected:new Set(groups.filter(g=>pair?g.sets[0].row.superset_id===pair:g.id===groupId).map(g=>g.id)),groups:groups.map(g=>({id:g.id,name:g.name}))};
 let d=$('#superset-picker');if(!d){d=document.createElement('dialog');d.id='superset-picker';d.setAttribute('aria-labelledby','superset-title');d.addEventListener('close',()=>{supersetDraft=null});document.body.append(d)}
 d.innerHTML=`<header class="compact-picker-head"><button type="button" data-superset="cancel">Cancel</button><h2 id="superset-title" tabindex="-1" autofocus>${pair?'Edit':'Create'} superset</h2><button type="button" data-superset="save">Save</button></header><div class="superset-choices">${groups.map(g=>`<button type="button" data-superset="toggle" data-group="${E(g.id)}" aria-pressed="${supersetDraft.selected.has(g.id)}"><span>${E(g.name)}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg></button>`).join('')}</div>${pair?'<button type="button" class="superset-remove" data-superset="remove">Remove superset</button>':''}`;
 supersetDraft.original=pair;d.querySelector('[data-superset=save]').disabled=supersetDraft.selected.size<2;showDialog(d);
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-superset]');if(!b||!supersetDraft)return;const draft=supersetDraft,d=$('#superset-picker');if(b.dataset.superset==='cancel'){closeDialog(d);return}
 if(b.dataset.superset==='toggle'){const id=b.dataset.group;draft.selected.has(id)?draft.selected.delete(id):draft.selected.add(id);b.setAttribute('aria-pressed',String(draft.selected.has(id)));d.querySelector('[data-superset=save]').disabled=draft.selected.size<2;return}
 if(data.account.id!==draft.account||(draft.target==='live'?liveWorkout()?.id!==draft.owner:routineDraft!==draft.owner)){closeDialog(d);return}
 const rows=setToolsRows(draft.target),groups=liveGroups({sets:rows}),selected=draft.selected;
 if(b.dataset.superset==='remove'){for(const r of rows)if(r.superset_id===draft.original)delete r.superset_id}
 else if(b.dataset.superset==='save'&&selected.size>=2){const pair=draft.original||uid();for(const g of groups)for(const s of g.sets){if(selected.has(g.id))s.row.superset_id=pair;else if(s.row.superset_id===pair)delete s.row.superset_id}}
 else return;
 // Removing an exercise from a pair cannot leave a one-exercise superset.
 const peers=new Map();for(const g of groups){const id=g.sets[0].row.superset_id;if(id)peers.set(id,(peers.get(id)||0)+1)}for(const row of rows)if(peers.get(row.superset_id)===1)delete row.superset_id;
 closeDialog(d);saveSetTools(draft.target,rows);
});
document.addEventListener('click',e=>{const b=e.target.closest('[data-set-tools]');if(!b)return;const action=b.dataset.setTools,target=b.dataset.target,rows=setToolsRows(target);if(!rows)return;const index=Number(b.dataset.index),row=rows[index];
 if(action==='options'){
  const ordinal=Number(b.getAttribute('aria-label')?.match(/\d+/)?.[0]||index+1);
  actionMenu('Set '+ordinal,`${Object.entries(setKinds).map(([kind,label])=>`<button type="button" data-set-tools="kind" data-target="${target}" data-index="${index}" data-value="${kind}" aria-label="${label}"><b class="set-kind-mark" data-kind="${kind}">${kind==='normal'?ordinal:setMarks[kind]}</b><span>${label}</span>${(row.set_type||'normal')===kind?'<i class="menu-check" aria-hidden="true">✓</i>':''}</button>`).join('')}${target==='live'?`<button type="button" class="menu-secondary-row" data-set-tools="rpe" data-target="${target}" data-index="${index}"><span>RPE${row.rpe==null?'':' · '+row.rpe}</span><i aria-hidden="true">›</i></button>`:''}`);return;
 }
 if(action==='rpe'){actionMenu('RPE',`<div class="set-effort-options">${[6,7,8,9,10].map(n=>`<button type="button" data-set-tools="effort" data-target="${target}" data-index="${index}" data-value="${n}" aria-label="RPE ${n} out of 10" aria-pressed="${row.rpe===n}"><span>${n} RPE</span><small>${n===6?"4+":10-n} left</small></button>`).join('')}</div>${row.rpe==null?'':`<button type="button" data-set-tools="effort" data-target="${target}" data-index="${index}" data-value="">Clear RPE</button>`}`);return}
 if(action==='kind'||action==='effort'){if(!row)return;if(action==='kind')row.set_type=b.dataset.value;else row.rpe=b.dataset.value===''?null:Number(b.dataset.value);closeDialog($('#action-sheet'));saveSetTools(target,rows);return}
 if(action==='superset'){openSupersetPicker(target,b.dataset.group);return}
 if(action==='warmup-add'){const groups=liveGroups({sets:rows}),g=groups.find(g=>g.id===b.dataset.group);if(!g)return;const first=g.sets.find(s=>s.row.set_type!=='warmup')||g.sets[0];rows.splice(first.index,0,{...first.row,client_set_id:uid(),weight:null,reps:null,duration_seconds:null,distance:null,completed:false,rpe:null,set_type:'warmup'});saveSetTools(target,rows)}
});

// Only user-approved writes survive the finish sheet. Older clients also kept
// dismissed suggestions and receipts here. Never touch the workout outbox.
const templateUpdateKey=account=>'sunday-template-updates:'+account;
function storeTemplateUpdates(account,items){
 if(items.length)localStorage.setItem(templateUpdateKey(account),JSON.stringify(items));
 else localStorage.removeItem(templateUpdateKey(account));
}
function templateUpdates(account=data.account.id){
 const stored=readLocalJSON(templateUpdateKey(account),[]);
 const pending=stored.filter(o=>o.choice==='update'||o.choice==='conflict');
 if(pending.length!==stored.length){
  try{storeTemplateUpdates(account,pending)}catch{/* Retry cleanup when storage is writable. */}
 }
 return pending;
}
function writeTemplateUpdate(offer,account=data.account.id){
 const pending=templateUpdates(account).filter(o=>o.id!==offer.id);
 if(offer.choice==='update'||offer.choice==='conflict')pending.push(offer);
 storeTemplateUpdates(account,pending);
}
function workoutStructure(sets){const pairs=new Map();return (sets||[]).map(s=>{if(s.superset_id&&!pairs.has(s.superset_id))pairs.set(s.superset_id,pairs.size+1);return {exercise:s.movement_id||s.exercise,group:s.exercise_group||s.movement_id||s.exercise,type:s.set_type||'normal',rest:s.rest_seconds??120,range:s.rep_range?{min:s.rep_range.min,max:s.rep_range.max,increment:s.rep_range.increment??null,unit:s.rep_range.unit??null}:null,pair:s.superset_id?pairs.get(s.superset_id):null}})}
function identifiedTemplateRows(template){
 const rows=template?.sets||[],used=new Set(rows.map(s=>s.client_set_id).filter(Boolean));
 return rows.map((r,i)=>{
  if(r.client_set_id)return r;
  let token='template-'+template.revision+'-'+i;
  while(used.has(token))token+='-';
  used.add(token);return {...r,client_set_id:token};
 });
}
function templateLayout(w){
 const baseline=new Map(identifiedTemplateRows(w.template_baseline).map(s=>[s.client_set_id,s])),seen=new Set();
 return w.sets.flatMap(row=>{
  const token=row.swap_for_set;
  if(!token)return [row];
  if(seen.has(token)||!baseline.has(token))return [];
  seen.add(token);return [baseline.get(token)];
 });
}
function templateChanges(w){
 if(!w.routine_id||!w.template_baseline)return [];
 const base=w.template_baseline.sets,layout=templateLayout(w),before=workoutStructure(base),after=workoutStructure(layout);
 if(JSON.stringify(before)===JSON.stringify(after)){
  const original=base.map(s=>s.client_set_id),current=layout.map(s=>s.client_set_id);
  return original.every(Boolean)&&original.some((token,i)=>token!==current[i])?['Set order']:[];
 }
 const changed=[];if(before.length!==after.length)changed.push('Set count');
 const values=(rows,key)=>JSON.stringify([...new Set(rows.map(s=>JSON.stringify([s.group,s[key]])))]);
 for(const [key,label] of [['exercise','Exercises / order'],['type','Set types'],['rest','Rest times'],['range','Rep ranges'],['pair','Supersets']])if(values(before,key)!==values(after,key))changed.push(label);
 return changed.length?changed:['Set order'];
}
const workoutValueFields=['weight','weight_unit','reps','duration_seconds','distance','distance_unit'];
function templateValueChanges(w){
 const baseline=w.template_baseline?.sets||[],byId=new Map(baseline.map(row=>[row.client_set_id,row]));
 let matched=false,changed=false;
 const slots=workoutSetSlots(baseline,false);
 for(const row of workoutSetSlots(w.sets,false)){
  if(!row.completed||row.swap_for_set)continue;
  const prior=byId.get(row.client_set_id)||slots.find(s=>!s.client_set_id&&workoutExerciseKey(s)===workoutExerciseKey(row)&&isWorkoutWarmup(s)===isWorkoutWarmup(row)&&s.performance_set_index===row.performance_set_index);
  if(!prior||(prior.movement_id||prior.exercise)!==(row.movement_id||row.exercise)||isWorkoutWarmup(prior)!==isWorkoutWarmup(row))continue;
  matched=true;
  if(workoutValueFields.some(k=>row[k]!=null&&row[k]!==prior[k]))changed=true;
 }
 return {matched,changed};
}
function templateUpdateOffer(w){
 if(!w.routine_id||!w.template_baseline)return;
 const changes=templateChanges(w),values=templateValueChanges(w);
 if(!changes.length&&!values.changed)return;
 return {id:w.id,routine_id:w.routine_id,name:w.template_baseline.name,revision:w.template_revision,changes,values:values.matched,choice:'ask'};
}
function showTemplateUpdate(o){
 if(!o)return;
 const account=data.account.id;
 const note=o.choice==='conflict'?o.error:o.choice==='update'?'Saved on this device · Sync pending':o.changes.join(' · ');
 const option=(choice,label)=>`<button type="button" data-menu-stay data-template-update="${choice}"><span>${E(label)}</span></button>`;
 const options=[];
 if(o.choice==='ask'){
  if(o.changes.length)options.push(option('update','Update template & values'));
  if(o.values!==false)options.push(option('values','Update values only'));
 }
 options.push(o.choice==='update'?option('retry','Retry sync'):option('keep','Keep template as is'));
 actionMenu(o.name,`${note?`<p class="action-menu-note">${E(note)}</p>`:''}${options.join('')}`);
 const sheet=$('#action-sheet');
 if(o.choice==='ask')sheet.querySelector('.action-sheet-cancel').remove();
 for(const button of sheet.querySelectorAll('[data-template-update]'))button.addEventListener('click',()=>{
  if(data?.account.id!==account){closeDialog(sheet);return}
  const choice=button.dataset.templateUpdate;
  if(choice==='retry'){closeDialog(sheet);void flushOfflineWorkouts();return}
  const save=choice==='values'||choice==='update';
  try{
   if(save)writeTemplateUpdate({...o,choice:'update',scope:choice==='values'?'values':'template'},account);
   else if(o.choice==='conflict')writeTemplateUpdate({...o,choice:'keep'},account);
  }catch{toast('Couldn’t save that choice. Please try again.',true);return}
  closeDialog(sheet);
  if(save||o.choice==='conflict')redrawTraining();
  if(save){toast(navigator.onLine?'Updating template…':'Template will update when connected.');void flushOfflineWorkouts()}
 });
}
function templateUpdateStatus(){
 const pending=templateUpdates(),conflicts=pending.filter(o=>o.choice==='conflict');
 // The workout sync button already retries both queues.
 if(!pending.length||(!conflicts.length&&workoutOutbox().length))return '';
 const label=conflicts.length
  ?(conflicts.length===1?'Template update needs review':conflicts.length+' template updates need review')
  :(pending.length===1?'Template update waiting to sync':pending.length+' template updates waiting to sync');
 return `<button type="button" class="text-btn offline-sync-status" data-template-update="open">${label}</button>`;
}
async function flushTemplateUpdates(account){for(const offer of templateUpdates(account).filter(o=>o.choice==='update')){if(data?.account.id!==account)return;
 // Another finish can join the queue while the previous workout is syncing.
 if(workoutOutbox(account).some(q=>q.workout.id===offer.id))continue;
 // Replay older queued requests with their original payload and request ID.
 const scope=['template','values'].includes(offer.scope)?{update_scope:offer.scope}:{};
 try{await request('/api/action',{account_id:account,action:'routine_save',args:{...scope,id:offer.routine_id,expected_revision:offer.revision,source_workout_id:'live:'+offer.id,request_id:'template-from-workout:'+offer.id}});writeTemplateUpdate({...offer,choice:'saved'},account)}
 catch(e){if(!e.confirmed)throw e;writeTemplateUpdate({...offer,choice:'conflict',error:e.message},account)}
}}
document.addEventListener('click',e=>{
 if(!e.target.closest('[data-template-update="open"]')||!data)return;
 const pending=templateUpdates();
 showTemplateUpdate(pending.find(o=>o.choice==='conflict')||pending[0]);
});
