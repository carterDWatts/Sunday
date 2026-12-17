/* Template building is separate from workout execution and historical records. */
let movementTarget='template';
let movementCatalogue=[],movementAccount=null,movementFetch=null,templateScreen='editor',pickerQuery='',pickerPart='',pickerType='',pickerDescending=false;
const templateDraftKey=()=> 'sunday-template-draft:'+data.account.id;
const templateTypes={weight_reps:'Weight & reps',reps:'Reps',assisted_reps:'Assisted weight & reps',duration:'Duration',distance_duration:'Distance & duration'};
const templateParts={arms:'Arms',back:'Back',chest:'Chest',shoulders:'Shoulders',core:'Core',legs:'Legs',glutes:'Glutes',hips:'Hips',full_body:'Full body'};
function persistTemplate(){if(!routineDraft)return;if(routineDraft._baseline===templateSignature(routineDraft)||(!routineDraft.name.trim()&&!routineDraft.sets.length))localStorage.removeItem(templateDraftKey());else localStorage.setItem(templateDraftKey(),JSON.stringify(routineDraft))}
function normaliseTemplate(){const groups=new Map();for(const row of routineDraft.sets){const key=row.exercise_group||row.exercise;if(!groups.has(key))groups.set(key,uid());row.exercise_group=row.exercise_group||groups.get(key);row.rest_seconds=row.rest_seconds??120;row.tracking_type=row.tracking_type||'weight_reps'}persistTemplate()}
function templateGroups(){const groups=new Map();routineDraft.sets.forEach((row,index)=>{const key=row.exercise_group;if(!groups.has(key))groups.set(key,[]);groups.get(key).push({row,index})});return [...groups].map(([id,sets])=>({id,name:sets[0].row.exercise,sets}))}

function templateFrame(title,actions,body){const popup=templateScreen!=='editor';let d=popup?$('#movement-picker'):$('#modal');if(!d){d=document.createElement('dialog');d.id='movement-picker';d.setAttribute('aria-labelledby','picker-title');document.body.append(d)}d.classList.remove('navigation-drawer');d.classList.add(popup?'movement-popup':'template-sheet');setDialogContent(d,`<header class="template-toolbar"><button class="template-icon" data-template="${popup?(templateScreen==='picker'?'close-picker':'back'):'exit'}" aria-label="${popup?(templateScreen==='picker'?'Close exercises':'Back'):'Close template'}">${!popup||templateScreen==='picker'?'×':'‹'}</button><h2 id="${popup?'picker-title':'modal-title'}" tabindex="-1" autofocus>${title}</h2><div class="template-toolbar-actions">${actions}</div></header><div class="template-body">${body}</div>`);if(!d.open)showDialog(d)}
function openTemplateEditor(){movementTarget='template';if(routineDraft._baseline===undefined){const saved=data.training?.routines?.find(r=>r.id===routineDraft.id);routineDraft._baseline=templateSignature(saved||{name:'',sets:[]})}normaliseTemplate();templateScreen='editor';templateFrame(routineDraft.id?'Edit template':'New template',`<button class="btn small" data-template="save">Save</button>`,`<input class="template-name" id="template-name" aria-label="Template name" placeholder="New template" maxlength="200" value="${E(routineDraft.name)}">${templateGroups().map(templateExercise).join('')}<button class="template-add-exercises" data-template="picker">Add Exercise</button>`);getMovements().then(refreshTemplatePrevious).catch(()=>{})}
const restLabel=s=>Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
function parseRest(text){const raw=text.trim();if(!/^\d{1,4}(:[0-5]\d)?$/.test(raw))return null;const parts=raw.split(':'),seconds=parts.length===2?Number(parts[0])*60+Number(parts[1]):Number(raw.padStart(3,'0').slice(0,-2))*60+Number(raw.slice(-2));return seconds<=3600&&Number(raw.slice(-2))<60?seconds:null}
// Preserve skipped positions while tracking working sets independently of warm-ups.
const workoutExerciseKey=row=>row.exercise_group||row.movement_id||row.exercise.trim().replace(/\s+/g,' ').toLowerCase();
const isWorkoutWarmup=row=>/warm/i.test(row.set_type||'');
function workoutSetSlots(sets,history=true){
 const groups=new Map();
 return sets.map(row=>{
  const key=workoutExerciseKey(row),counts=groups.get(key)||{physical:0,warm:0,work:0,separate:false};
  let physical=counts.physical;
  if(history&&Number.isInteger(row.exercise_set_index)&&row.exercise_set_index>=0)physical=row.exercise_set_index;
  else if(history&&Number.isInteger(row.set_number)&&row.set_number>0)physical=row.set_number-1;
  const warm=isWorkoutWarmup(row);
  if(history&&!warm&&counts.warm&&physical<counts.physical)counts.separate=true;
  let slot=warm?counts.warm:Math.max(counts.work,counts.separate?physical:physical-counts.warm);
  if(history&&Number.isInteger(row.performance_set_index)&&row.performance_set_index>=0)slot=row.performance_set_index;
  counts.physical=Math.max(counts.physical,physical+1);
  if(warm)counts.warm=slot+1;else counts.work=slot+1;
  groups.set(key,counts);
  return {...row,exercise_set_index:physical,performance_set_index:slot};
 });
}
function matchWorkoutGroups(rows,previous,current){
 const movement=row=>row.movement_id||row.exercise.trim().toLowerCase();
 function groups(sets){
  const result=new Map();
  for(const row of sets){
   const id=movement(row);
   if(!result.has(id))result.set(id,new Set());
   result.get(id).add(workoutExerciseKey(row));
  }
  return result;
 }
 const before=groups(previous),after=groups(current);
 return rows.map(row=>{
  const key=movement(row),target=after.get(key);
  if(before.get(key)?.size!==1||target?.size!==1)return row;
  return {...row,exercise_group:[...target][0]};
 });
}
function previousTemplateSets(g){
 const first=g.sets[0].row,movement=movementCatalogue.find(m=>m.id===first.movement_id),names=new Set([g.name,...(movement?.aliases||[])].map(n=>n.trim().replace(/\s+/g,' ').toLowerCase())),best=[];
 function score(s){
  const reps=Number(s.reps)||0;
  switch(first.tracking_type){
   case 'reps':return reps;
   case 'duration':return Number(s.duration_seconds)||0;
   case 'distance_duration':return Number(s.distance)*(s.distance_unit==='mi'?1609.344:s.distance_unit==='km'?1000:1)||0;
  }
  if(!Number.isFinite(s.weight)||s.weight<0||reps<=0)return -Infinity;
  const weight=s.weight*(s.weight_unit==='kg'?2.2046226218488:1);
  if(first.tracking_type==='assisted_reps')return -weight+reps*.00001;
  return weight*(reps===1?1:1+reps/30);
 }
 for(const w of data.workouts||[]){
  if(w.day>data.today)continue;
  for(const row of workoutSetSlots(w.sets||[])){
   if(row.completed===false||/(warm|assist)/i.test(row.set_type||''))continue;
   if(row.movement_id&&first.movement_id?row.movement_id!==first.movement_id:!names.has(row.exercise.trim().replace(/\s+/g,' ').toLowerCase()))continue;
   const slot=row.performance_set_index,prior=best[slot],value=score(row);
   if(value===-Infinity)continue;
   if(!prior||value>score(prior)||(row.weight===0&&prior.weight===0&&row.reps>prior.reps))best[slot]=row;
  }
 }
 return workoutSetSlots(g.sets.map(s=>s.row),false).map(row=>isWorkoutWarmup(row)?null:best[row.performance_set_index]||null)
}
function previousGroupSet(g,index){return g?previousTemplateSets(g)[g.sets.findIndex(s=>s.index===index)]||null:null}
function refreshTemplatePrevious(){if(!routineDraft||!$('#modal')?.open)return;for(const g of templateGroups()){const previous=previousTemplateSets(g);document.querySelectorAll(`[data-group="${g.id}"] .template-previous`).forEach(el=>{const i=g.sets.findIndex(s=>s.index===Number(el.dataset.id)),best=previous[i];el.textContent=previousSetText(best);el.disabled=!best;el.setAttribute('aria-label',best?'Apply '+previousSetText(best)+' to '+g.name+' set '+(i+1):'No previous set')})}}
function previousSetText(s){if(!s)return '';return [workoutLoadText(s),s.duration_seconds!=null?s.duration_seconds+' sec':'',s.distance!=null?num(distanceValue(s.distance,s.distance_unit))+' '+distanceUnit():''].filter(Boolean).join(' ')}
function templateExercise(g){
 const kind=g.sets[0].row.tracking_type,weighted=['weight_reps','assisted_reps'].includes(kind),timed=['duration','distance_duration'].includes(kind),distance=kind==='distance_duration',previous=previousTemplateSets(g);
 return `<section class="template-exercise" ${supersetDecoration(g,'template')} data-group="${E(g.id)}"><div class="template-exercise-head"><h3>${E(g.name)}</h3>${supersetLink(g,'template')}${workoutOrderHandle('exercise','template',g.id,g.name)}<details class="template-options"><summary aria-label="Options for ${E(g.name)}">•••</summary><div>${setGroupOptions(g,'template')}<button data-template="move-up" data-id="${E(g.id)}">Move up</button><button data-template="move-down" data-id="${E(g.id)}">Move down</button><button data-template="remove-exercise" data-id="${E(g.id)}">Remove exercise</button></div></details></div>${supersetCaption(g,'template')}${repRangeControl(g,'template')}<div class="template-set-head ${weighted||distance?'':'single-target'}"><span>Set</span><span>Previous</span>${weighted?`<span>${kind==='assisted_reps'?'- ':''}${weightUnit()}</span>`:distance?`<span>${distanceUnit()}</span>`:''}<span>${timed?'Seconds':'Reps'}</span><span></span></div>${g.sets.map(({row,index},i)=>swipeRow(`<div class="template-set ${weighted||distance?'':'single-target'}">${setNumberControl(row,index,i+1,'template')}<button type="button" class="template-previous" title="Apply best for set ${i+1}" data-template="apply-previous" data-id="${index}" aria-label="${previous[i]?'Apply '+E(previousSetText(previous[i]))+' to '+E(g.name)+' set '+(i+1):'No previous set'}" ${previous[i]?'':'disabled'}>${E(previousSetText(previous[i]))}</button>${weighted?workoutInput(row,index,'weight',g.name+' set '+(i+1)+' weight in '+weightUnit(),displayInputWeight(row.weight,row.weight_unit),'template'):distance?`<input type="number" inputmode="decimal" min="0" step="any" data-template-set="${index}" data-key="distance" aria-label="${E(g.name)} set ${i+1} distance in ${distanceUnit()}" value="${row.distance==null?'':Number(distanceValue(row.distance,row.distance_unit).toFixed(3))}">`:''}${workoutInput(row,index,timed?'duration_seconds':'reps',g.name+' set '+(i+1)+(timed?' seconds':' reps'),timed?row.duration_seconds:row.reps,'template')}${workoutOrderHandle('set','template',index,g.name+' set '+(i+1))}</div>${restTimeControl('template',index,row.rest_seconds,g.name+' set '+(i+1))}`,`<button class="swipe-delete" data-template="remove-set" data-id="${index}">Delete</button>`,`${g.name} set ${i+1}`)).join('')}<button class="template-add-set" data-template="add-set" data-id="${E(g.id)}">+ Add Set (${restLabel(g.sets.at(-1).row.rest_seconds)})</button></section>`
}
async function getMovements(){const account=data.account.id;if(movementAccount===account&&movementCatalogue.length)return movementCatalogue;if(movementFetch&&movementAccount===account)return movementFetch;movementAccount=account;movementCatalogue=readLocalJSON('sunday-movements:'+account,[]);if(!navigator.onLine&&movementCatalogue.length)return movementCatalogue;const pending=action('movements',{},false);movementFetch=pending;try{const rows=await pending;if(data?.account.id===account&&movementAccount===account){movementCatalogue=rows;localStorage.setItem('sunday-movements:'+account,JSON.stringify(rows))}return rows}catch(error){if(movementCatalogue.length)return movementCatalogue;throw error}finally{if(movementFetch===pending)movementFetch=null}}
function pickerRows(){const query=pickerQuery.toLowerCase().trim().split(/\s+/).filter(Boolean);let rows=movementCatalogue.filter(m=>(!pickerPart||m.body_parts.includes(pickerPart))&&(!pickerType||m.tracking_type===pickerType)&&query.every(q=>[m.name,...m.aliases,...m.search_terms,...m.primary_muscles,...m.secondary_muscles].join(' ').toLowerCase().includes(q)));rows.sort((a,b)=>a.name.localeCompare(b.name)*(pickerDescending?-1:1));let letter='';return rows.map(m=>{const l=m.name[0].toUpperCase(),heading=l!==letter?`<h3 class="movement-letter">${E(l)}</h3>`:'';letter=l;return heading+`<div class="movement-row"><button class="movement-choice" data-template="select-movement" data-id="${E(m.id)}"><span><strong>${E(m.name)}</strong><small>${E(m.body_parts.map(p=>templateParts[p]).filter(Boolean).join(', '))}</small></span></button><button class="movement-info" data-template="movement-info" data-id="${E(m.id)}" aria-label="About ${E(m.name)}">i</button></div>`}).join('')||'<p class="movement-empty">No matching exercises.</p>'}
function paintPickerRows(){const list=$('#movement-results');if(list)list.innerHTML=pickerRows()}
async function openMovementPicker(reset=false){if(reset){pickerQuery='';pickerPart='';pickerType=''}templateScreen='picker';templateFrame(movementTarget==='live'&&liveSwap?'Swap exercise':'Exercises',`<button class="text-btn" data-template="new-movement">New</button>`,`<div class="movement-filters"><input id="movement-search" type="search" autocomplete="off" aria-label="Search exercises or muscles" placeholder="Search exercises or muscles" value="${E(pickerQuery)}"><div><select id="movement-part" aria-label="Body part"><option value="">Any body part</option>${Object.entries(templateParts).map(([k,l])=>`<option value="${k}" ${pickerPart===k?'selected':''}>${l}</option>`).join('')}</select><select id="movement-type" aria-label="Exercise category"><option value="">Any category</option>${Object.entries(templateTypes).map(([k,l])=>`<option value="${k}" ${pickerType===k?'selected':''}>${l}</option>`).join('')}</select><button data-template="sort" aria-label="Reverse alphabetical order">↕</button></div></div><div id="movement-results" aria-live="polite">${movementAccount===data.account.id&&movementCatalogue.length?pickerRows():'<div class="movement-loading" role="status" aria-label="Loading exercises">•••</div>'}</div>`);try{await getMovements();if(templateScreen==='picker'&&$('#movement-picker')?.open)paintPickerRows()}catch(e){if(templateScreen==='picker')$('#movement-results').innerHTML='<button class="text-btn" data-template="picker-retry">Retry loading exercises</button>';toast(e.message,true)}}
function showMovementInfo(id){const m=movementCatalogue.find(m=>m.id===id);if(!m)return;templateScreen='info';templateFrame('Exercise','',`<h3 class="movement-detail-name">${E(m.name)}</h3>${m.description?`<p>${E(m.description)}</p>`:''}<dl class="movement-detail">${[['Body part',m.body_parts.map(p=>templateParts[p]).join(', ')],['Primary',m.primary_muscles.join(', ')],['Secondary',m.secondary_muscles.join(', ')],['Category',templateTypes[m.tracking_type]]].filter(([,v])=>v).map(([label,value])=>`<div><dt>${label}</dt><dd>${E(value)}</dd></div>`).join('')}</dl>`)}
function newMovementForm(){templateScreen='custom';templateFrame('New exercise','',`<form id="new-movement-form"><label class="field">Name<input name="name" required maxlength="200" autocomplete="off"></label><label class="field">Body part<select name="body_part">${Object.entries(templateParts).map(([k,l])=>`<option value="${k}">${l}</option>`).join('')}</select></label><label class="field">Category<select name="tracking_type">${Object.entries(templateTypes).map(([k,l])=>`<option value="${k}">${l}</option>`).join('')}</select></label><p class="form-error" role="alert"></p><button class="btn">Create exercise</button></form>`)}
function addMovement(id){if(movementTarget==='live'){addLiveMovement(id);return}const m=movementCatalogue.find(m=>m.id===id);if(!m)return;const group=uid();routineDraft.sets.push({exercise:m.name,movement_id:m.id,exercise_group:group,tracking_type:m.tracking_type,weight:null,reps:null,weight_unit:weightUnit(),distance_unit:distanceUnit(),rest_seconds:120,completed:false});closeDialog($('#movement-picker'));persistTemplate();openTemplateEditor();document.querySelector(`[data-group="${group}"]`).scrollIntoView({block:'nearest'})}
function templateInput(e){if(!routineDraft)return;const el=e.target;if(el.id==='template-name')routineDraft.name=el.value;else if(el.dataset.templateSet!==undefined){const row=routineDraft.sets[Number(el.dataset.templateSet)];if(!row)return;row[el.dataset.key]=workoutEntryValue(el);if(el.dataset.key==='weight')row.weight_unit=weightUnit();if(el.dataset.key==='distance')row.distance_unit=distanceUnit()}else return;persistTemplate()}
document.addEventListener('input',e=>{templateInput(e);if(e.target.id==='movement-search'){pickerQuery=e.target.value;paintPickerRows()}});
document.addEventListener('change',e=>{templateInput(e);if(e.target.id==='movement-part'){pickerPart=e.target.value;paintPickerRows()}if(e.target.id==='movement-type'){pickerType=e.target.value;paintPickerRows()}});
let templateBusy=false;
document.addEventListener('click',async e=>{const el=e.target.closest('[data-template]');if(!el||templateBusy)return;const a=el.dataset.template,id=el.dataset.id;try{
 if(a==='exit'){persistTemplate();closeDialog($('#modal'));render()}
 if(a==='resume'){routineDraft=JSON.parse(localStorage.getItem(templateDraftKey()));openTemplateEditor()}
 if(a==='close-picker'){closeDialog($('#movement-picker'));templateScreen='editor'}
 if(a==='back')await openMovementPicker();
 if(a==='picker'){movementTarget='template';await openMovementPicker(true);}
 if(a==='picker-retry')await openMovementPicker();
 if(a==='select-movement')addMovement(id);
 if(a==='sort'){pickerDescending=!pickerDescending;paintPickerRows()}
 if(a==='movement-info')showMovementInfo(id);
 if(a==='new-movement')newMovementForm();
 if(a==='remove-exercise'){routineDraft.sets=routineDraft.sets.filter(r=>r.exercise_group!==id);openTemplateEditor()}
 if(a==='add-set'){const indices=routineDraft.sets.map((r,i)=>r.exercise_group===id?i:-1).filter(i=>i>=0),last=indices.at(-1);routineDraft.sets.splice(last+1,0,{...routineDraft.sets[last],client_set_id:uid(),rpe:null,completed:false});openTemplateEditor()}
 if(a==='apply-previous'){const index=Number(id),row=routineDraft.sets[index],group=templateGroups().find(g=>g.id===row?.exercise_group),prior=previousGroupSet(group,index);if(prior){const kind=row.tracking_type;if(['weight_reps','assisted_reps'].includes(kind)){row.weight=weightValue(prior.weight,prior.weight_unit);row.weight_unit=weightUnit();row.reps=prior.reps??null}else if(kind==='reps')row.reps=prior.reps??null;else{row.duration_seconds=prior.duration_seconds??null;if(kind==='distance_duration'){row.distance=prior.distance==null?null:distanceValue(prior.distance,prior.distance_unit);row.distance_unit=distanceUnit()}}document.querySelectorAll(`[data-template-set="${index}"]`).forEach(input=>input.value=input.dataset.key==='weight'?displayInputWeight(row.weight,row.weight_unit):input.dataset.key==='distance'&&row.distance!=null?Number(row.distance.toFixed(3)):row[input.dataset.key]??'');persistTemplate()}}
 if(a==='remove-set'){routineDraft.sets.splice(Number(id),1);openTemplateEditor()}
 if(a==='move-up'||a==='move-down'){const groups=templateGroups(),index=groups.findIndex(g=>g.id===id),next=index+(a==='move-up'?-1:1);if(next>=0&&next<groups.length){[groups[index],groups[next]]=[groups[next],groups[index]];routineDraft.sets=groups.flatMap(g=>g.sets.map(s=>s.row));openTemplateEditor()}}
 if(a==='save'){if(!routineDraft.name.trim()){ $('#template-name').focus();throw new Error('Name your template.')}if(!routineDraft.sets.length)throw new Error('Add at least one exercise.');if(!$('#modal').querySelectorAll('input:invalid').length){templateBusy=true;el.disabled=true;const saved=await action('routine_save',{...routineDraft,expected_revision:routineDraft.revision||0});data.training.routines=[...data.training.routines.filter(r=>r.id!==saved.id),saved];localStorage.removeItem(templateDraftKey());routineDraft=null;closeDialog($('#modal'));render();toast('Template saved.')}else throw new Error('Check your set values.')}
 }catch(err){toast(err.message,true)}finally{templateBusy=false;el.disabled=false}});
document.addEventListener('submit',async e=>{if(e.target.id!=='new-movement-form')return;e.preventDefault();if(templateBusy)return;templateBusy=true;const form=e.target,button=form.querySelector('button');button.disabled=true;const v=Object.fromEntries(new FormData(form));try{const movement=await action('movement_save',{name:v.name,tracking_type:v.tracking_type,body_parts:[v.body_part]});movementCatalogue.push(movement);addMovement(movement.id)}catch(err){form.querySelector('.form-error').textContent=err.message}finally{templateBusy=false;button.disabled=false}});
document.addEventListener('close',e=>{if(e.target.id==='modal'&&!e.target.open){const wasTemplate=e.target.classList.contains('template-sheet');e.target.classList.remove('template-sheet');if(wasTemplate&&data){persistTemplate();render()}}},true);



const folderIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h7l2 3h9v11H3Z"/><path d="M3 6V4h7l2 2h9v3"/></svg>';
let libraryBusy=false,libraryRearranging=false;
function templateSignature(r){return JSON.stringify({name:(r.name||'').trim(),sets:(r.sets||[]).map(s=>({exercise:s.exercise,movement_id:s.movement_id||null,tracking_type:s.tracking_type||'weight_reps',weight:s.weight??null,reps:s.reps??null,weight_unit:s.weight_unit||'lb',rest_seconds:s.rest_seconds??120,rep_range:s.rep_range||null,set_type:s.set_type||'normal',superset_id:s.superset_id||null,rpe:s.rpe??null,duration_seconds:s.duration_seconds??null,distance:s.distance??null,distance_unit:s.distance_unit||'mi'}))})}
function readTemplateDraft(){let draft;try{draft=JSON.parse(localStorage.getItem(templateDraftKey()))}catch{}if(!draft)return null;const signature=templateSignature(draft),saved=data.training?.routines||[];if((!draft.name?.trim()&&!draft.sets?.length)||draft._baseline===signature||saved.some(r=>(r.id===draft.id||(!draft.id&&r.name===draft.name))&&templateSignature(r)===signature)){localStorage.removeItem(templateDraftKey());return null}return draft}
function workoutLibrary(){const routines=data.training?.routines||[],layout=structuredClone(data.training?.library||{revision:0,folders:[{id:'workouts',name:'Workouts',routine_ids:[]}]}),seen=new Set();for(const f of layout.folders)f.routine_ids=f.routine_ids.filter(id=>routines.some(r=>r.id===id)&&!seen.has(id)&&seen.add(id));if(!layout.folders.length)layout.folders.push({id:'workouts',name:'Workouts',routine_ids:[]});layout.folders[0].routine_ids.push(...routines.filter(r=>!seen.has(r.id)).map(r=>r.id));return layout}
function workoutPreviewSets(sets){return sets.filter(row=>!isWorkoutWarmup(row))}
function workoutTemplateTile(r){
 const sets=workoutPreviewSets(r.sets),groups=liveGroups({sets});
 return `<article class="template-card workout-template" data-routine-tile="${E(r.id)}"><button class="workout-template-main" data-library="preview" data-id="${E(r.id)}"><strong>${E(r.name)}</strong><span>${E([...new Set(groups.map(g=>g.name))].join(', '))}</span><small>${groups.length} ${groups.length===1?'exercise':'exercises'} · ${sets.length} ${sets.length===1?'set':'sets'}</small></button><button class="workout-template-edit" data-library="options" data-id="${E(r.id)}" aria-label="Options for ${E(r.name)}">•••</button>${libraryRearranging?`<button class="template-drag-handle" aria-label="Drag ${E(r.name)}" data-drag-template="${E(r.id)}">⠿</button>`:''}</article>`
}
function templateHome(){const draft=readTemplateDraft(),layout=workoutLibrary();return `<section class="template-home workout-library ${libraryRearranging?'is-rearranging':''}"><button class="template-add-exercises workout-quick-start" data-training="start">+ Start empty workout</button>${offlineSyncStatus()}${templateUpdateStatus()}${programHome()}<div class="template-list-head"><h2>My workouts</h2><div class="library-tools"><button class="text-btn" data-training="new-routine">+ Template</button><button class="text-btn folder-new" data-library="new-folder" aria-label="New folder">${folderIcon}</button><button class="text-btn" data-library="rearrange">${libraryRearranging?'Done':'Arrange'}</button></div></div>${draft?`<div class="template-draft"><button data-template="resume">Resume ${draft.id?'changes to':'draft:'} <strong>${E(draft.name||'Untitled workout')}</strong></button><button data-library="discard-draft" aria-label="Discard unsaved draft">×</button></div>`:''}${layout.folders.map(f=>`<section class="workout-folder" data-folder="${E(f.id)}"><header><h3>${folderIcon}<span>${E(f.name)} <small>(${f.routine_ids.length})</small></span></h3><button data-library="folder-options" data-id="${E(f.id)}" aria-label="Options for folder ${E(f.name)}">•••</button></header><div class="template-grid">${f.routine_ids.map(id=>workoutTemplateTile(data.training.routines.find(r=>r.id===id))).join('')}</div>${!f.routine_ids.length?'<p class="folder-empty">Move a workout here</p>':''}</section>`).join('')}</section>`}
async function saveWorkoutLibrary(layout){if(libraryBusy)return;libraryBusy=true;const previous=data.training.library;data.training.library=layout;redrawTraining();try{const result=await action('training_library',{folders:layout.folders,expected_revision:layout.revision});data.training.library=result;redrawTraining()}catch(e){data.training.library=previous;toast(e.message,true);redrawTraining()}finally{libraryBusy=false}}
function moveLibraryTemplate(id,folderId,beforeId=null){const layout=workoutLibrary();const destination=layout.folders.find(f=>f.id===folderId);if(!destination||beforeId===id)return;for(const f of layout.folders)f.routine_ids=f.routine_ids.filter(x=>x!==id);const index=destination.routine_ids.indexOf(beforeId);destination.routine_ids.splice(index<0?destination.routine_ids.length:index,0,id);return saveWorkoutLibrary(layout)}
function workoutPreviewValues(rows){
 const loads=rows.map(s=>weightText(s.weight,s.weight_unit));
 if(loads.every(load=>load===loads[0])){
  const reps=rows.map(s=>num(s.reps));
  const hasReps=rows.some(s=>s.reps!=null);
  const summary=hasReps&&(reps.every(r=>r===reps[0])?reps[0]:reps.join(' / '));
  const detail=summary?(loads[0]?loads[0]+' × '+summary:summary+' reps'):loads[0];
  return E(detail);
 }
 return rows.map((s,i)=>`<span>${i?'· ':''}${E(workoutLoadText(s)||'—')}</span>`).join(' ');
}
function workoutPreviewExercise(group){
 const rows=group.sets.map(s=>s.row),range=rows[0].rep_range;
 const count=rows.length+(rows.length===1?' working set':' working sets');
 const target=range?(range.min===range.max?num(range.min):num(range.min)+'–'+num(range.max))+(range.max===1?' rep':' reps'):'';
 const values=workoutPreviewValues(rows);
 return `<section><h3>${E(group.name)}</h3><p class="preview-target">${count}${target?' · '+E(target):''}</p>${values?`<p class="preview-values">${values}</p>`:''}</section>`;
}
function previewWorkout(id,pathId=null,plannedId=null){
 if(!pathId&&!plannedId){
  const t=pathScheduledWorkout(),p=data.training.programs?.find(p=>p.id===t?.program_id),node=p&&programPathSteps(p,t.path_id)[t.index];
  if(node?.paths?.filter(p=>p.steps[0].routine_id===id).length>1){programPathPicker();return}
 }
 if(!data.training.routines.some(r=>r.id===id))return;
 const start=workoutStartingSets(id),groups=liveGroups({sets:workoutPreviewSets(start.sets)});
 modal(start.routine.name,`<div class="workout-preview">${groups.map(workoutPreviewExercise).join('')}<button class="btn preview-start" data-planned="${E(plannedId||'')}" data-path-id="${E(pathId||'')}" data-training="start" data-id="${E(id)}">Start workout</button></div>`);
}
function libraryNameForm(folder=null){modal(folder?'Rename folder':'New folder',`<form id="library-name-form" data-folder-id="${E(folder?.id||'')}"><label class="field">Folder name<input name="name" maxlength="100" required autocomplete="off" value="${E(folder?.name||'')}"></label><button class="btn">${folder?'Save':'Create folder'}</button></form>`)}
document.addEventListener('submit',async e=>{if(e.target.id!=='library-name-form')return;e.preventDefault();const name=new FormData(e.target).get('name').trim();if(!name)return;const layout=workoutLibrary(),id=e.target.dataset.folderId;if(id)layout.folders.find(f=>f.id===id).name=name;else layout.folders.push({id:uid(),name,routine_ids:[]});closeDialog($('#modal'));await saveWorkoutLibrary(layout)});
function libraryMenuButton(action,id,label,icon,destructive=false){return `<button type="button" data-library="${action}" data-id="${E(id)}" ${destructive?'class="is-destructive"':''}>${menuIcon(icon)}<span>${E(label)}</span></button>`}
document.addEventListener('click',async e=>{const el=e.target.closest('[data-library]');if(!el||libraryBusy)return;const {library:a,id}=el.dataset;const layout=workoutLibrary(),folder=layout.folders.find(f=>f.id===id),routine=data.training?.routines?.find(r=>r.id===id);
 if(a==='preview'&&!libraryRearranging)previewWorkout(id);
 if(a==='new-folder')libraryNameForm();
 if(a==='rearrange'){libraryRearranging=!libraryRearranging;redrawTraining()}
 if(a==='discard-draft'){localStorage.removeItem(templateDraftKey());routineDraft=null;redrawTraining()}
 if(a==='options'&&routine)actionMenu(routine.name,`${libraryMenuButton('preview',id,'Start workout','play')}${swapWorkoutOption(id)}${libraryMenuButton('edit',id,'Edit template','edit')}${libraryMenuButton('move',id,'Move to folder','folder')}${libraryMenuButton('delete',id,'Delete template','trash',true)}`);
 if(a==='delete'&&routine)actionMenu('Delete '+routine.name+'?',`${libraryMenuButton('delete-confirm',id,'Delete template','trash',true)}`);
 if(a==='delete-confirm'&&routine){libraryBusy=true;try{const result=await action('routine_delete',{id,expected_revision:routine.revision});data.training.routines=data.training.routines.filter(r=>r.id!==id);data.training.library=result.library;if(readTemplateDraft()?.id===id)localStorage.removeItem(templateDraftKey());if(routineDraft?.id===id)routineDraft=null;redrawTraining();toast('Template deleted.')}catch(err){toast(err.message,true)}finally{libraryBusy=false}}
 if(a==='edit'){closeDialog($('#modal'));routineDraft=structuredClone(routine);routineEditor()}
 if(a==='rearrange-close'){closeDialog($('#modal'));libraryRearranging=true;redrawTraining()}
 if(a==='move')actionMenu('Move to folder',layout.folders.map(f=>`<button data-library="move-to" data-id="${E(id)}" data-folder-id="${E(f.id)}">${menuIcon('folder')}<span>${E(f.name)}</span>${f.routine_ids.includes(id)?menuIcon('check'):''}</button>`).join(''));
 if(a==='move-to'){closeDialog($('#modal'));await moveLibraryTemplate(id,el.dataset.folderId)}
 if(a==='folder-options'&&folder)actionMenu(folder.name,`${libraryMenuButton('rename-folder',id,'Rename folder','edit')}${layout.folders.length>1?`${libraryMenuButton('folder-up',id,'Move up','up')}${libraryMenuButton('folder-down',id,'Move down','down')}${libraryMenuButton('remove-folder',id,'Remove folder','trash',true)}`:''}`);
 if(a==='rename-folder')libraryNameForm(folder);
 if(a==='folder-up'||a==='folder-down'){const i=layout.folders.indexOf(folder),j=i+(a==='folder-up'?-1:1);if(j>=0&&j<layout.folders.length){[layout.folders[i],layout.folders[j]]=[layout.folders[j],layout.folders[i]];closeDialog($('#modal'));await saveWorkoutLibrary(layout)}}
 if(a==='remove-folder'){layout.folders=layout.folders.filter(f=>f.id!==id);layout.folders[0].routine_ids.push(...folder.routine_ids);closeDialog($('#modal'));await saveWorkoutLibrary(layout)}
});
// A short hold lifts a tile; movement before the hold remains ordinary scrolling.
let libraryDrag=null,librarySuppressClick=0;
function beginLibraryPress(target,x,y,pointer,touch=false){
 if(libraryBusy||libraryDrag)return;const tile=target.closest('[data-routine-tile]');if(!tile||target.closest('[data-library=options]'))return;
 const rect=tile.getBoundingClientRect(),handle=target.closest('[data-drag-template]');
 const d=libraryDrag={id:tile.dataset.routineTile,pointer,touch,tile,x,y,startX:x,startY:y,offsetX:x-rect.left,offsetY:y-rect.top,folder:tile.closest('[data-folder]').dataset.folder,before:tile.dataset.routineTile,active:false};
 d.hold=setTimeout(()=>liftLibraryTile(d),handle?0:400);
}
function liftLibraryTile(d){if(libraryDrag!==d)return;d.active=true;document.activeElement?.blur();
 d.ghost=d.tile.cloneNode(true);d.ghost.removeAttribute('data-routine-tile');d.ghost.classList.add('library-drag-ghost');d.ghost.style.width=d.tile.offsetWidth+'px';d.layer=document.createElement('div');d.layer.className='workout-library library-drag-layer';d.layer.append(d.ghost);document.body.append(d.layer);d.tile.classList.add('is-dragging-template');document.body.classList.add('library-is-dragging');positionLibraryDrag(d);
 const scroll=()=>{if(libraryDrag!==d||!d.active)return;const main=$('.main'),r=main?.getBoundingClientRect();if(r){const speed=d.y>r.bottom-65?Math.min(12,(d.y-r.bottom+65)/4):d.y<r.top+65?-Math.min(12,(r.top+65-d.y)/4):0;if(speed){main.scrollTop+=speed;positionLibraryDrag(d)}}d.frame=requestAnimationFrame(scroll)};d.frame=requestAnimationFrame(scroll);
}
function positionLibraryDrag(d){
 d.ghost.style.left=(d.x-d.offsetX)+'px';d.ghost.style.top=(d.y-d.offsetY)+'px';
 const hit=document.elementFromPoint(d.x,d.y),folder=hit?.closest('[data-folder]'),tile=hit?.closest('[data-routine-tile]');
 document.querySelectorAll('.library-drop-target,.library-drop-after').forEach(el=>el.classList.remove('library-drop-target','library-drop-after'));
 d.valid=!!folder;if(!folder)return;d.folder=folder.dataset.folder;
 if(tile===d.tile){d.before=d.id;return}
 if(tile){const r=tile.getBoundingClientRect(),after=d.x>r.left+r.width/2;const tiles=[...folder.querySelectorAll('[data-routine-tile]')].filter(t=>t!==d.tile);const next=tiles[tiles.indexOf(tile)+1];d.before=after?(next?.dataset.routineTile||null):tile.dataset.routineTile;tile.classList.add('library-drop-target');tile.classList.toggle('library-drop-after',after)}else{d.before=null;folder.classList.add('library-drop-target')}
}
function moveLibraryDrag(x,y,e){const d=libraryDrag;if(!d)return;d.x=x;d.y=y;if(!d.active){if(Math.hypot(x-d.startX,y-d.startY)>10)finishLibraryDrag(true);return}if(e.cancelable)e.preventDefault();positionLibraryDrag(d)}
function finishLibraryDrag(cancel=false){const d=libraryDrag;if(!d)return;libraryDrag=null;clearTimeout(d.hold);cancelAnimationFrame(d.frame);d.layer?.remove();d.tile.classList.remove('is-dragging-template');document.body.classList.remove('library-is-dragging');document.querySelectorAll('.library-drop-target,.library-drop-after').forEach(el=>el.classList.remove('library-drop-target','library-drop-after'));if(d.active){librarySuppressClick=performance.now()+700;if(!cancel&&d.valid)void moveLibraryTemplate(d.id,d.folder,d.before)}}
document.addEventListener('touchstart',e=>{if(e.touches.length!==1){finishLibraryDrag(true);return}librarySuppressClick=0;const t=e.touches[0];beginLibraryPress(e.target,t.clientX,t.clientY,t.identifier,true)},{passive:true});
document.addEventListener('touchmove',e=>{if(!libraryDrag?.touch)return;const t=[...e.touches].find(t=>t.identifier===libraryDrag.pointer);if(t)moveLibraryDrag(t.clientX,t.clientY,e)},{passive:false});
document.addEventListener('touchend',e=>{if(libraryDrag?.touch){if(libraryDrag.active&&e.cancelable)e.preventDefault();finishLibraryDrag()}},{passive:false});
document.addEventListener('touchcancel',()=>{if(libraryDrag?.touch)finishLibraryDrag(true)});
document.addEventListener('pointerdown',e=>{if(e.pointerType==='touch'||e.button!==0)return;librarySuppressClick=0;beginLibraryPress(e.target,e.clientX,e.clientY,e.pointerId)});
document.addEventListener('pointermove',e=>{if(libraryDrag&&!libraryDrag.touch&&libraryDrag.pointer===e.pointerId)moveLibraryDrag(e.clientX,e.clientY,e)},{passive:false});
document.addEventListener('pointerup',()=>{if(libraryDrag&&!libraryDrag.touch)finishLibraryDrag()});
document.addEventListener('pointercancel',()=>{if(libraryDrag&&!libraryDrag.touch)finishLibraryDrag(true)});
document.addEventListener('contextmenu',e=>{if(e.target.closest('[data-routine-tile]'))e.preventDefault()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')finishLibraryDrag(true)});
document.addEventListener('click',e=>{if(performance.now()<librarySuppressClick){e.preventDefault();e.stopImmediatePropagation()}},true);
document.addEventListener('keydown',e=>{const handle=e.target.closest('[data-drag-template]');if(!handle||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();const layout=workoutLibrary(),id=handle.dataset.dragTemplate,f=layout.folders.find(f=>f.routine_ids.includes(id)),i=f.routine_ids.indexOf(id),j=i+(['ArrowUp','ArrowLeft'].includes(e.key)?-1:1);if(j>=0&&j<f.routine_ids.length){[f.routine_ids[i],f.routine_ids[j]]=[f.routine_ids[j],f.routine_ids[i]];void saveWorkoutLibrary(layout).then(()=>document.querySelector(`[data-drag-template="${CSS.escape(id)}"]`)?.focus())}});


// Keep a single dismiss control just above the visible keyboard, inside the active dialog.
const workoutNumberFields='input[data-live-set],input[data-template-set],#rep-range-form input[inputmode]';
let workoutKeyboardButton;
function syncWorkoutKeyboard(){
 const input=document.activeElement;
 if(workoutKeyboardButton&&input===workoutKeyboardButton)return;
 const dialog=input?.matches(workoutNumberFields)&&input.closest('dialog[open]');
 if(!dialog||!matchMedia('(pointer: coarse)').matches){
  workoutKeyboardButton?.remove();
  workoutKeyboardButton=null;
  return;
 }
 const footer=input.closest('#rep-range-form')?.querySelector('footer');
 const host=footer||dialog;
 if(workoutKeyboardButton?.parentElement!==host){
  workoutKeyboardButton?.remove();
  const button=document.createElement('button');
  button.type='button';
  button.className='workout-keyboard-dismiss';
  if(!footer)button.setAttribute('popover','manual');
  button.setAttribute('aria-label','Hide keyboard');
  button.innerHTML=keyboardDownIcon();
  button.addEventListener('pointerdown',event=>event.preventDefault());
  button.addEventListener('click',()=>{
   const field=document.activeElement;
   if(field===button||field?.matches(workoutNumberFields))field.blur();
   syncWorkoutKeyboard();
  });
  if(footer)footer.insertBefore(button,footer.querySelector('[type=submit]'));
  else{
   host.append(button);
   button.showPopover?.();
  }
  workoutKeyboardButton=button;
 }
 if(footer)return;
 const viewport=window.visualViewport;
 const bottom=viewport?Math.max(0,document.documentElement.clientHeight-viewport.offsetTop-viewport.height):0;
 workoutKeyboardButton.style.bottom=(bottom+6)+'px';
}
document.addEventListener('focusin',syncWorkoutKeyboard);
document.addEventListener('focusout',()=>requestAnimationFrame(syncWorkoutKeyboard));
window.visualViewport?.addEventListener('resize',syncWorkoutKeyboard);
window.visualViewport?.addEventListener('scroll',syncWorkoutKeyboard);

// Rest durations use buttons and a local keypad: no native text field, caret, or iOS focus zoom.
function restTimeControl(kind,index,seconds,name,hidden=false){return `<div class="template-rest" ${hidden?'hidden':''}><span></span><button type="button" class="rest-time-button" data-${kind}-rest="${index}" data-rest-kind="${kind}" data-rest-index="${index}" aria-label="${E(name)} rest time" aria-expanded="false">${restLabel(seconds??120)}</button><span></span></div>`}
let restKeypad=null;
function restKeypadSeconds(digits){const n=Number(digits||0);return Math.floor(n/100)*60+n%100}
function closeRestKeypad(commit=true){
 const pad=restKeypad;if(!pad)return;restKeypad=null;
 if(commit&&pad.changed&&pad.node.isConnected&&data?.account?.id===pad.account){
  const seconds=restKeypadSeconds(pad.digits);
  if(pad.kind==='live'){const w=liveWorkout();if(w?.id===pad.workout&&w.sets[pad.index]){w.sets[pad.index].rest_seconds=seconds;keepLive(w);scheduleTrainingSave()}}
  else if(routineDraft===pad.draft&&routineDraft.sets[pad.index]){routineDraft.sets[pad.index].rest_seconds=seconds;persistTemplate()}
  pad.source.textContent=restLabel(seconds);
  const section=pad.source.closest('.template-exercise'),group=pad.kind==='live'?liveGroups().find(g=>g.id===section.dataset.liveGroup):templateGroups().find(g=>g.id===section.dataset.group);
  if(group)section.querySelector('.template-add-set').textContent='+ Add Set ('+restLabel(group.sets.at(-1).row.rest_seconds??120)+')';
 }else if(pad.source.isConnected)pad.source.textContent=restLabel(pad.original);
 pad.source.setAttribute('aria-expanded','false');pad.node.remove();
}
function openRestKeypad(source){
 closeRestKeypad();document.activeElement?.blur();
 const kind=source.dataset.restKind,index=Number(source.dataset.restIndex),w=kind==='live'?liveWorkout():routineDraft,row=w?.sets[index];if(!row)return;
 const host=source.closest('.live-workout')||source.closest('.template-sheet'),node=document.createElement('section');
 node.className='rest-keypad';node.setAttribute('role','group');node.setAttribute('aria-label','Rest time keypad');
 node.innerHTML=`<div class="rest-keypad-head"><span>Rest time</span><output aria-label="Rest duration" aria-live="polite">${restLabel(row.rest_seconds??120)}</output><button type="button" data-rest-key="done" aria-label="Hide keyboard">${keyboardDownIcon()}</button></div><div class="rest-keypad-grid">${['1','2','3','4','5','6','7','8','9'].map(n=>`<button type="button" data-rest-key="${n}">${n}</button>`).join('')}<span></span><button type="button" data-rest-key="0">0</button><button type="button" data-rest-key="delete" aria-label="Delete digit"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5h11v14H9L2 12Z"/><path d="m11 9 6 6m0-6-6 6"/></svg></button></div>`;
 restKeypad={node,source,kind,index,workout:w.id,draft:routineDraft,account:data.account.id,original:row.rest_seconds??120,digits:'',changed:false};
 source.setAttribute('aria-expanded','true');host.append(node);
 // Only scroll the workout's list, never the whole webview or the sheet header.
 const scroller=source.closest('.workout-sheet-body,.template-body'),r=source.getBoundingClientRect(),bounds=scroller.getBoundingClientRect();
 if(r.bottom>bounds.bottom-12)scroller.scrollTop+=r.bottom-bounds.bottom+12;
 else if(r.top<bounds.top+12)scroller.scrollTop-=bounds.top-r.top+12;
}
function pressRestKey(key){
 const pad=restKeypad;if(!pad)return;
 if(key==='done'){const source=pad.source;closeRestKeypad();source.focus({preventScroll:true});return}
 if(key==='delete')pad.digits=pad.changed?pad.digits.slice(0,-1):'';
 else if(/^\d$/.test(key)){const next=(pad.changed?pad.digits:'')+key;if(next.length>4||restKeypadSeconds(next)>3600)return;pad.digits=next}
 else return;
 pad.changed=true;const text=restLabel(restKeypadSeconds(pad.digits));pad.node.querySelector('output').textContent=text;pad.source.textContent=text;
}
// Close after a click has a stable target; closing on pointerdown moved the list under the finger.
document.addEventListener('focusin',e=>{if(restKeypad&&e.target.matches('input,textarea,select'))closeRestKeypad()},true);
document.addEventListener('click',e=>{const source=e.target.closest('[data-rest-kind]'),key=e.target.closest('[data-rest-key]');if(source)openRestKeypad(source);else if(key)pressRestKey(key.dataset.restKey);else if(restKeypad&&!e.target.closest('.rest-keypad'))closeRestKeypad()},true);
document.addEventListener('keydown',e=>{if(!restKeypad||!restKeypad.node.isConnected)return;if(/^\d$/.test(e.key)||e.key==='Backspace'||e.key==='Delete'||e.key==='Escape'||e.key==='Enter'){e.preventDefault();e.stopImmediatePropagation();if(e.key==='Escape'){const source=restKeypad.source;closeRestKeypad(false);source.focus({preventScroll:true})}else pressRestKey(e.key==='Enter'?'done':['Backspace','Delete'].includes(e.key)?'delete':e.key)}},true);
