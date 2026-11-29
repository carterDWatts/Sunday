/* Optional double progression. Pure decisions; loads change only on Apply. */
const progressionKey=row=>row.exercise_group||row.movement_id||row.exercise.trim().toLowerCase();
const progressionWeight=(value,from,to)=>value==null?null:Number(value)*(from===to?1:from==='kg'?2.2046226218488:1/2.2046226218488);
function progressionSuggestion(workout,group){
 const rows=group.sets.filter(s=>s.row.set_type!=='warmup'),config=rows[0]?.row.rep_range,kind=rows[0]?.row.tracking_type||'weight_reps';
 if(!config||!['weight_reps','assisted_reps'].includes(kind)||!config.increment)return null;
 const unit=config.unit,load=row=>progressionWeight(row.weight,row.weight_unit||'lb',unit),same=(a,b)=>a!=null&&b!=null&&Math.abs(a-b)<.001;
 const done=rows.filter(s=>s.row.completed),remaining=rows.filter(s=>!s.row.completed);if(!remaining.length)return null;
 let direction,base,targets;
 if(done.length){
  const last=done.at(-1);if(last.row.reps==null||last.row.reps>=config.min)return null;
  targets=remaining.filter(s=>s.index>last.index);base=load(last.row);
  if(!targets.length||base==null||targets.some(s=>!same(load(s.row),base)))return null;
  direction='down';
 }else{
  const previous=(workout.progression_previous||[]).filter(r=>r.exercise_key===progressionKey(rows[0].row)&&r.set_type!=='warmup');
  if(previous.length!==rows.length||previous.some(r=>!r.completed||r.reps==null||r.reps<config.max))return null;
  base=load(previous[0]);if(base==null||previous.some(r=>!same(load(r),base))||rows.some(s=>!same(load(s.row),base)))return null;
  direction='up';targets=remaining;
 }
 // Less assistance is harder; more assistance is a back-off.
 const sign=(direction==='up'?1:-1)*(kind==='assisted_reps'?-1:1),weight=Math.round(Math.max(0,base+sign*config.increment)*10000)/10000;
 if(same(weight,base))return null;
 const fingerprint=JSON.stringify([direction,config,rows.map(s=>[s.index,s.row.completed,s.row.weight,s.row.weight_unit,s.row.reps]),weight]);
 if(workout.progression_decisions?.[group.id]===fingerprint)return null;
 return {direction,weight,unit,reps:config.min,max:config.max,targets:targets.map(s=>s.index),fingerprint,assisted:kind==='assisted_reps'};
}
function applyProgression(workout,group,accept){
 const suggestion=progressionSuggestion(workout,group);if(!suggestion)return false;
 workout.progression_decisions={...workout.progression_decisions,[group.id]:suggestion.fingerprint};
 if(accept)for(const index of suggestion.targets){const row=workout.sets[index];if(row.completed)continue;row.weight=suggestion.weight;row.weight_unit=suggestion.unit;row.reps=suggestion.reps}
 return true;
}
function repRangeControl(g,scope){const row=g.sets[0].row;if(['duration','distance_duration'].includes(row.tracking_type))return '';const range=row.rep_range;return `<button type="button" class="rep-range-control" data-rep-range="${scope}" data-id="${E(g.id)}" aria-label="Rep range for ${E(g.name)}"><span>${range?range.min+'–'+range.max+' reps':'Set rep range'}<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m6 4 4 4-4 4"/></svg></span></button>`}
function progressionMarkup(g){const s=progressionSuggestion(liveWorkout(),g);if(!s)return '';const weight=weightText(s.weight,s.unit),target=s.targets.length===1?'Next set':'Remaining sets',title=s.direction==='up'?'Increase difficulty':'Reduce difficulty',text=`${weight}${s.assisted?' assistance':''} × ${s.direction==='up'?s.reps:s.reps+'–'+s.max} reps`;return `<div class="progression-offer"><p><span class="progression-label">${title} · ${target}</span><span>${E(text)}</span></p><div><button type="button" data-progression="apply" data-id="${E(g.id)}">Apply</button><button type="button" data-progression="dismiss" data-id="${E(g.id)}">Dismiss</button></div></div>`}
function paintProgression(){for(const g of liveGroups()){const section=[...document.querySelectorAll('[data-live-group]')].find(e=>e.dataset.liveGroup===g.id),slot=section?.querySelector('.progression-slot');if(slot)slot.innerHTML=progressionMarkup(g)}}
let repRangeEditing=null;
function openRepRange(scope,id){
 const group=(scope==='template'?templateGroups():liveGroups()).find(g=>g.id===id);if(!group)return;
 closeRestKeypad();repRangeEditing={scope,id};const row=group.sets[0].row,r=row.rep_range,weighted=(row.tracking_type||'weight_reps')!=='reps',unit=weightUnit();
 let dialog=$('#rep-range-sheet');if(!dialog){dialog=document.createElement('dialog');dialog.id='rep-range-sheet';dialog.setAttribute('aria-labelledby','rep-range-title');document.body.append(dialog)}
 const defaults={min:r?.min??8,max:r?.max??12,increment:r?.increment?Number(progressionWeight(r.increment,r.unit,unit).toFixed(4)):unit==='lb'?5:2.5};
 const field=(name,label,aria,minimum,maximum,step,mode)=>`<label>${label}<input name="${name}" aria-label="${aria}" type="number" inputmode="${mode}" min="${minimum}" max="${maximum}" step="${step}" placeholder="${defaults[name]}" data-default="${defaults[name]}" autocomplete="off"></label>`;
 dialog.innerHTML=`<header><h2 id="rep-range-title" tabindex="-1" autofocus>Rep range</h2><button type="button" data-range-close aria-label="Close rep range">×</button></header><form id="rep-range-form"><p class="range-movement">${E(group.name)}</p><div class="rep-range-fields ${weighted?'has-weight-step':''}">${field('min','Min reps','Minimum reps',1,100,1,'numeric')}${field('max','Max reps','Maximum reps',1,100,1,'numeric')}${weighted?field('increment',`Weight step (${unit})`,'Weight increment',0.01,100,'any','decimal'):''}</div><p class="form-error" role="alert"></p><footer>${r?'<button type="button" data-range-remove aria-label="Remove range">Remove</button>':''}<button type="submit" aria-label="Save range">Save</button></footer></form>`;
 showDialog(dialog);dialog.querySelector('h2').focus({preventScroll:true});positionRepRange();
}
function saveRepRange(range){const {scope,id}=repRangeEditing,groups=scope==='template'?templateGroups():liveGroups(),g=groups.find(g=>g.id===id);if(!g)return;const workout=scope==='live'?liveWorkout():null;for(const {index,row} of g.sets){const target=workout?workout.sets[index]:row;if(range)target.rep_range=structuredClone(range);else delete target.rep_range}closeDialog($('#rep-range-sheet'));if(workout){keepLive(workout);queueTrainingSave().catch(()=>{});redrawTraining()}else{persistTemplate();openTemplateEditor()}}
document.addEventListener('click',e=>{const range=e.target.closest('[data-rep-range]');if(range){openRepRange(range.dataset.repRange,range.dataset.id);return}if(e.target.closest('[data-range-close]'))closeDialog($('#rep-range-sheet'));if(e.target.closest('[data-range-remove]'))saveRepRange(null);const button=e.target.closest('[data-progression]');if(!button)return;const w=liveWorkout(),g=liveGroups(w).find(g=>g.id===button.dataset.id);if(g&&applyProgression(w,g,button.dataset.progression==='apply')){keepLive(w);queueTrainingSave().catch(()=>{});g.sets.forEach(s=>paintLiveSet(s.index));paintProgression()}});
document.addEventListener('submit',e=>{if(e.target.id!=='rep-range-form')return;e.preventDefault();const v=Object.fromEntries([...e.target.querySelectorAll('input[name]')].map(input=>[input.name,input.value===''?input.dataset.default:input.value])),range={min:Number(v.min),max:Number(v.max)};if(range.min>range.max){e.target.querySelector('.form-error').textContent='Minimum reps must be no higher than maximum reps.';return}if(v.increment)Object.assign(range,{increment:Number(v.increment),unit:weightUnit()});saveRepRange(range)});

// Keep this compact editor centered in the space above the software keyboard.
function positionRepRange(){const d=document.getElementById('rep-range-sheet');if(!d?.open)return;const v=window.visualViewport,height=v?.height||innerHeight,top=v?.offsetTop||0;d.style.maxHeight=Math.max(120,height-24)+'px';d.style.top=(top+Math.max(12,(height-d.getBoundingClientRect().height)/2))+'px'}
globalThis.window?.visualViewport?.addEventListener('resize',positionRepRange);
globalThis.window?.visualViewport?.addEventListener('scroll',positionRepRange);
globalThis.window?.addEventListener('resize',positionRepRange);
