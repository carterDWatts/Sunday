/* Lock-screen actions use stable set IDs and the same local save queue as the workout UI. */
let nativeWorkoutSignature='';
function nativeWorkoutRows(w){const groups=liveGroups(w),seen=new Set(),rows=[];for(const g of groups){if(seen.has(g.id))continue;const pair=g.sets[0].row.superset_id,peers=pair?groups.filter(x=>x.sets[0].row.superset_id===pair):[g];peers.forEach(x=>seen.add(x.id));rows.push(...peers.flatMap(p=>p.sets.filter(s=>s.row.set_type==='warmup')));const working=peers.map(p=>p.sets.filter(s=>s.row.set_type!=='warmup'));for(let i=0;i<Math.max(...working.map(x=>x.length));i++)for(const p of working)if(p[i])rows.push(p[i])}return rows}
function publishNativeWorkout(){
 if(!window.webkit?.messageHandlers?.sunday||!data)return;
 const w=liveWorkout(),rest=currentRest();let snapshot=null;
 if(w){
  for(const row of w.sets)row.client_set_id ||= uid();
  localStorage.setItem(liveKey(),JSON.stringify(w));
  snapshot={account:data.account.id,id:w.id,title:w.activity,started:Date.parse(w.started_at)/1000,dark:document.documentElement.dataset.theme==='evil-winter',sets:watchRows(w),restEnd:rest?.until/1000||null,restDuration:rest?.duration_ms/1000||null,restSet:rest?w.sets[rest.set_index]?.client_set_id:null};
  // The Watch can complete matching sets after losing its connection.
  if(templateChanges(w).length)snapshot.templateValueTokens=matchingTemplateSets(w).map(s=>s.client_set_id);
 }
 const signature=JSON.stringify(snapshot);if(signature===nativeWorkoutSignature)return;
 nativeWorkoutSignature=signature;window.webkit.messageHandlers.sunday.postMessage({action:'workout',snapshot});
}
window.SundayWorkoutNative={openWorkout(id){if(typeof data==='undefined'||!data)return false;if(liveWorkout()?.id===id){workoutSheetExpanded=true;syncWorkoutSheet()}return true},receive(actions){if(!data||!Array.isArray(actions))return;const w=liveWorkout(),ids=[];for(const a of actions){ids.push(a.id);if(a.account!==data.account.id||a.workoutID!==w?.id)continue;const row=w.sets.find(r=>r.client_set_id===a.setToken);if(a.action==='complete'){if(!row||!validWorkoutSet(row))continue;row.completed=true;}const index=w.sets.findIndex(r=>r.client_set_id===a.restSet);if(a.restEnd&&index>=0)localStorage.setItem(liveRestKey(),JSON.stringify({id:w.id,set_index:index,until:a.restEnd*1000,duration_ms:a.restDuration*1000}));else localStorage.removeItem(liveRestKey());keepLive(w)}if(ids.length){if(w){queueTrainingSave().catch(()=>{});syncWorkoutSheet(true)}window.webkit?.messageHandlers?.sunday.postMessage({action:'workout',kind:'ack',ids});nativeWorkoutSignature='';publishNativeWorkout()}}};
document.addEventListener('visibilitychange',()=>{if(!document.hidden)window.webkit?.messageHandlers?.sunday.postMessage({action:'workout',kind:'poll'})});

function validWorkoutSet(row){const timed=['duration','distance_duration'].includes(row.tracking_type),value=row[timed?'duration_seconds':'reps'];return Number.isFinite(value)&&value>0&&(timed||Number.isInteger(value))&&(!['weight_reps','assisted_reps',undefined].includes(row.tracking_type)||(Number.isFinite(row.weight)&&row.weight>=0))&&(row.tracking_type!=='distance_duration'||(Number.isFinite(row.distance)&&row.distance>=0))}

function watchRows(w){
 return nativeWorkoutRows(w).map(({row,index})=>{
  const kind=row.tracking_type||'weight_reps',timed=['duration','distance_duration'].includes(kind);
  const values={kind,weight:row.weight??null,weightUnit:row.weight_unit||'lb',reps:row.reps??null,seconds:row.duration_seconds??null,distance:row.distance??null,distanceUnit:row.distance_unit||'mi'};
  const detail=timed?restLabel(row.duration_seconds||0):[row.weight!=null?weightText(row.weight,row.weight_unit):'',row.reps!=null?row.reps+' reps':'Enter values'].filter(Boolean).join(' × ');
  return {token:row.client_set_id,group:row.exercise_group||row.movement_id||row.exercise,exercise:row.exercise,detail,completed:!!row.completed,valid:validWorkoutSet(row),rest:nextSupersetSet(w,index)==null?(row.rest_seconds??120):0,values};
 });
}

let watchLibraryData,watchLibrarySignature,watchLibraryRoutines;
function publishWatchLibrary(){
 if(!window.sundayNativeWorkoutSync||!data||(watchLibraryData===data&&watchLibraryRoutines===data.training?.routines))return;
 watchLibraryData=data;watchLibraryRoutines=data.training?.routines;
 const routines=(data.training?.routines||[]).map(r=>{
  const w=offlineStartWorkout(r.id),seen=new Set();
  for(const [i,row] of w.sets.entries()){
   if(!row.client_set_id||seen.has(row.client_set_id)){let token='watch-slot-'+i;while(seen.has(token))token+='-';row.client_set_id=token}
   seen.add(row.client_set_id);
  }
  const seed=JSON.stringify({routine_id:r.id,template_revision:r.revision,sets:w.sets,program_context:w.program_context});
  return {id:r.id,title:r.name,rows:watchRows(w),seed};
 });
 const payload={account:data.account.id,routines},signature=JSON.stringify(payload);
 if(signature!==watchLibrarySignature){
  watchLibrarySignature=signature;
  window.webkit.messageHandlers.sunday.postMessage({action:'watchLibrary',...payload});
 }
}

function applyWatchFields(row,event){
 const fields={weight:'weight',reps:'reps',seconds:'duration_seconds',distance:'distance'};
 for(const [key,field] of Object.entries(fields)){
  if(key==='weight'&&(row.weight_unit||'lb')!==event.values?.weightUnit)continue;
  if(key==='distance'&&(row.distance_unit||'mi')!==event.values?.distanceUnit)continue;
  if(event.values?.[key]===event.previousValues?.[key])continue;
  if((row[field]??null)===(event.previousValues?.[key]??null))row[field]=event.values?.[key]??null;
 }
}

window.SundayWorkoutNative.applyWatch=async function(batch){
 if(!data?.training||!batch.events?.length||batch.events.some(e=>e.account!==data.account.id))return null;
 const account=data.account.id,key='sunday-watch-receipt:'+account+':'+batch.writer;
 let last=Number(localStorage.getItem(key))||0;
 const initial=last,originalWorkout=liveWorkout()?.id,changedRows=new Set();let saveActive=false;
 for(const event of batch.events){
  if(event.number<=last)continue;
  if(data?.account.id!==account||trainingBusy)break;
  let w=liveWorkout();
  const ending=workoutOutbox(account).find(q=>q.workout.id===event.workoutID);
  const history=data.workouts.find(r=>r.id==='live:'+event.workoutID);
  if(ending||history){
   if(event.kind==='complete'&&(!ending||ending.intent==='finish')&&!history?.sets.some(s=>s.client_set_id===event.token)){
    // Let an in-flight finish settle before merging a late set into its original slot.
    if(ending||!navigator.onLine)break;
    await request('/api/action',{account_id:account,action:'training_session',args:{mode:'watch_completed_set',id:event.workoutID,token:event.token,values:event.values,request_id:'watch:'+batch.writer+':'+event.number}});
    if(data?.account.id!==account)return null;
    stateLoadedAt=0;void refreshNavigation();
   }
  }else if(event.kind==='start'){
   if(w&&w.id!==event.workoutID)break;
   if(!w){
    const r=event.routine,seed=JSON.parse(r.seed);
    const started=new Date(event.time*1000),day=new Intl.DateTimeFormat('en-CA',{timeZone:data.settings.timezone||'America/Los_Angeles',year:'numeric',month:'2-digit',day:'2-digit'}).format(started);
    const routine=data.training.routines.find(t=>t.id===seed.routine_id);
    w={...seed,id:event.workoutID,activity:r.title,date:day,started_at:started.toISOString(),template_baseline:routine?.revision===seed.template_revision?structuredClone(routine):null,
     revision:0,_offlineNew:true,progression_previous:data.training.previous_sets?.[r.id]||[],progression_decisions:{}};
    if(!routine){w.routine_id=null;w.template_revision=null;w.program_context=null}
    else if(seed.program_context?.scheduled_day!==day)w.program_context=offlineProgramContext(r.id,null,day);
    data.training.active=w;saveActive=true;localStorage.removeItem(livePendingKey());localStorage.removeItem(liveRestKey());keepLive(w);
   }
  }else if(w?.id===event.workoutID){
   const row=w.sets.find(s=>s.client_set_id===event.token),rest=currentRest(),restToken=rest?w.sets[rest.set_index]?.client_set_id:null;
   if(row)changedRows.add(w.sets.indexOf(row));
   if(event.kind==='edit'&&row&&!row.completed){applyWatchFields(row,event);saveActive=true;keepLive(w)}
   if(event.kind==='complete'&&row&&!row.completed&&validWorkoutSet(row)){
    row.completed=true;saveActive=true;keepLive(w);
    // A later set on the phone already owns its timer.
    if(!rest||restToken===event.token||rest.until-rest.duration_ms<=event.time*1000+1){
     if(event.end>Date.now()/1000)localStorage.setItem(liveRestKey(),JSON.stringify({id:w.id,set_index:w.sets.indexOf(row),until:event.end*1000,duration_ms:event.duration*1000}));
     else localStorage.removeItem(liveRestKey());
    }
   }
   if(event.kind==='rest'&&rest&&restToken===event.token&&Math.abs(rest.until-event.previousEnd*1000)<1){
    if(event.end>Date.now()/1000)localStorage.setItem(liveRestKey(),JSON.stringify({...rest,until:event.end*1000,duration_ms:event.duration*1000}));
    else localStorage.removeItem(liveRestKey());
   }
   if(event.kind==='finish'||event.kind==='discard'){
    if(event.kind==='finish'&&!w.sets.some(r=>r.completed))break;
    clearTimeout(trainingDebounce);
    queueOfflineEnd(w,event.kind,{finishedAt:new Date(event.time*1000).toISOString(),offer:templateUpdateOffer(w),choice:event.templateChoice});
    workoutSheetExpanded=false;
   }
  }else if(!w&&!data.training)break;
  last=event.number;localStorage.setItem(key,String(last));
 }
 if(last>initial&&data?.account.id===account){
  if(saveActive&&liveWorkout())void queueTrainingSave().catch(()=>{});
  if(liveWorkout()?.id!==originalWorkout)redrawTraining();
  else if(liveWorkout()){
   for(const index of changedRows)paintLiveSet(index);
   tickWorkoutClock();
  }
  publishNativeWorkout();
 }
 return {writer:batch.writer,number:last};
};
