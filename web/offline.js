/* Durable account-local workout storage. No food or chat writes are queued here. */
const offlineCacheKey='sunday-offline-account';
const offlineQueueKey=account=>'sunday-workout-outbox:'+account;
let offlineFlush=null,offlineRetry=null,offlineBackoff=1000;
function readLocalJSON(key,fallback=null){try{return JSON.parse(localStorage.getItem(key))??fallback}catch{return fallback}}
function cacheOfflineState(state){try{localStorage.setItem(offlineCacheKey,JSON.stringify(state));return true}catch{return false}}
function restoreOfflineState(){const cached=readLocalJSON(offlineCacheKey);if(!cached?.account?.id)return false;const local=readLocalJSON('sunday-live-workout:'+cached.account.id);if(local)cached.training.active=local;adoptState(cached);view=(browserShell&&sitePage())||availablePage(sessionStorage.getItem('sunday-view')==='endurance'?'endurance':'train');render();return true}
function workoutOutbox(account=data.account.id){return readLocalJSON(offlineQueueKey(account),[])}
function overlayOfflineWorkouts(fresh){const account=fresh.account.id,queue=workoutOutbox(account),local=readLocalJSON('sunday-live-workout:'+account);if(queue.some(q=>q.workout.id===fresh.training?.active?.id))fresh.training.active=null;if(local?._offlineNew&&!queue.some(q=>q.workout.id===local.id))fresh.training.active=local;for(const q of queue){if(q.intent!=='finish')continue;const id='live:'+q.workout.id;const index=fresh.workouts.findIndex(w=>w.id===id);if(index<0||fresh.workouts[index].pending_sync){const history={...q.workout,id,day:q.workout.date,sets:workoutSetSlots(q.workout.sets,false).filter(s=>s.completed),pending_sync:true};if(index<0)fresh.workouts.push(history);else fresh.workouts[index]=history}}return fresh}
function workoutStartingSets(routineId){
 const routine=data.training.routines.find(r=>r.id===routineId);
 if(routineId&&!routine)throw Error('This template is not available on this device.');
 const previous=[...data.workouts].reverse().filter(w=>w.routine_id===routineId).sort((a,b)=>(b.day||b.date).localeCompare(a.day||a.date))[0];
 const sets=structuredClone(identifiedTemplateRows(routine));
 let progressionPrevious=data.training.previous_sets?.[routineId]||[];
 if(previous){
  const pending=workoutOutbox().find(q=>previous.id==='live:'+q.workout.id);
  const history=matchWorkoutGroups(workoutSetSlots(previous.sets).filter(r=>!r.swap_for_set),pending?.workout.sets||previous.sets,sets);
  const layout=workoutSetSlots(sets,false);
  // Synced templates already contain the server's effective values. Overlay only a newer local finish.
  if(pending)for(const [i,slot] of layout.entries()){
   const sameMovement=r=>workoutExerciseKey(r)===workoutExerciseKey(slot)&&(r.movement_id||r.exercise)===(slot.movement_id||slot.exercise)&&isWorkoutWarmup(r)===isWorkoutWarmup(slot);
   const prior=history.find(r=>slot.client_set_id&&r.client_set_id===slot.client_set_id&&sameMovement(r))||(!slot.client_set_id&&history.find(r=>sameMovement(r)&&r.performance_set_index===slot.performance_set_index));
   if(prior)for(const key of workoutValueFields)if(prior[key]!=null)sets[i][key]=prior[key];
  }
  progressionPrevious=history.map(r=>({...r,exercise_key:progressionKey(r)}));
 }
 return {routine,sets,progressionPrevious};
}
function offlineStartWorkout(routineId,pathId=null,plannedId=null){
 const {routine,sets,progressionPrevious}=workoutStartingSets(routineId);
 const context=offlineProgramContext(plannedId||routineId,pathId);
 if(plannedId){
  const scheduled=pathScheduledWorkout();
  if(!context||scheduled?.status!=='workout'||scheduled.routine_id!==plannedId||context.scheduled_day!==scheduled.date)throw Error('Today’s workout changed. Open it again to swap.');
  context.scheduled_routine_id=plannedId;
 }
 return {id:crypto.randomUUID(),routine_id:routineId||null,template_revision:routine?.revision??null,template_baseline:routine?{...structuredClone(routine),sets:structuredClone(identifiedTemplateRows(routine))}:null,activity:routine?.name||'Workout',date:new Intl.DateTimeFormat('en-CA',{timeZone:data.settings.timezone||'America/Los_Angeles',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),started_at:new Date().toISOString(),sets:sets.map(s=>({...s,rpe:null,completed:false})),revision:0,_offlineNew:true,progression_previous:progressionPrevious,progression_decisions:{},program_context:context}}
function queueOfflineEnd(w,intent,{finishedAt=new Date().toISOString(),offer,choice}={}){
 const account=data.account.id,queue=workoutOutbox(account);
 if(!queue.some(q=>q.workout.id===w.id)){
  const entry={request_id:'offline-end:'+w.id,intent,workout:structuredClone(w),pending_save:readLocalJSON(livePendingKey()),finished_at:finishedAt};
  // Commit the user's decision and workout in one local write, even offline.
  if(intent==='finish'&&offer?.id===w.id&&(choice==='update'||(choice==='values'&&offer.values))){
   entry.template_update={...offer,choice:'update',scope:choice==='values'?'values':'template'};
  }
  queue.push(entry);
 }
 localStorage.setItem(offlineQueueKey(account),JSON.stringify(queue));
 data.training.active=null;
 for(const key of [liveKey(),livePendingKey(),liveRestKey()])localStorage.removeItem(key);
 overlayOfflineWorkouts(data);cacheOfflineState(data);void flushOfflineWorkouts();
}
async function flushOfflineWorkouts(){if(!data||!navigator.onLine)return;if(offlineFlush)return offlineFlush.catch(()=>{});const account=data.account.id;clearTimeout(offlineRetry);let retry=false,synced=false;
 const pending=(async()=>{for(const entry of workoutOutbox(account)){
  if(data?.account.id!==account)return;
  if(entry.pending_save){await request('/api/action',{account_id:account,action:'training_session',args:entry.pending_save})}
  // The snapshot stays byte-for-byte stable for retries after a lost response.
  const {template_update,...commit}=entry;
  await request('/api/action',{account_id:account,action:'training_session',args:{mode:'offline_commit',...commit}});
  if(template_update)writeTemplateUpdate(template_update,account);
  const remaining=workoutOutbox(account).filter(q=>q.request_id!==entry.request_id);localStorage.setItem(offlineQueueKey(account),JSON.stringify(remaining));
 }
 if(data?.account.id===account){await flushTemplateUpdates(account);const fresh=await request('/api/state');if(data?.account.id===account){adoptState(fresh);if(liveWorkout())void queueTrainingSave().catch(()=>{});if(!busy&&!trainingBusy&&!$('#modal')?.open){rememberPagePosition();render();restorePagePosition()}}}
 })();offlineFlush=pending;try{await pending;synced=true;offlineBackoff=1000}catch(e){retry=!e.confirmed;if(data?.account.id===account)trainingError=e.confirmed?'Workout kept on this device: '+e.message:'Saved on this device · sync when connected';}finally{if(offlineFlush===pending)offlineFlush=null;if(synced&&data?.account.id===account&&(workoutOutbox(account).length||templateUpdates(account).some(o=>o.choice==='update')))offlineRetry=setTimeout(()=>void flushOfflineWorkouts(),0);if(retry&&data?.account.id===account&&(workoutOutbox(account).length||templateUpdates(account).some(o=>o.choice==='update'))){offlineBackoff=Math.min(30000,offlineBackoff*2);offlineRetry=setTimeout(()=>void flushOfflineWorkouts(),offlineBackoff)}}}
window.addEventListener('online',()=>void flushOfflineWorkouts());
window.addEventListener('pageshow',()=>{if(typeof data!=='undefined'&&data)void flushOfflineWorkouts()});

function offlineSyncStatus(){const count=workoutOutbox().length;return count?`<button type="button" class="text-btn offline-sync-status" data-offline-sync>${count} workout${count===1?'':'s'} saved on this device · ${navigator.onLine?'Retry sync':'Waiting for connection'}</button>${trainingError&&navigator.onLine?`<p class="program-hint" role="status">${E(trainingError)}</p>`:''}`:''}
document.addEventListener('click',e=>{if(e.target.closest('[data-offline-sync]'))void flushOfflineWorkouts()});
function offlineProgramContext(routineId,pathId=null,scheduledDay=null){const c=data.training.program_state,p=data.training.programs?.find(p=>p.id===c?.program_id);if(!p)return null;const day=scheduledDay||new Intl.DateTimeFormat('en-CA',{timeZone:data.settings.timezone||'America/Los_Angeles',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());if(day<c.start_date)return null;if(programBranch(p))return pathOfflineContext(p,c,day,routineId,pathId);const days=(a,b)=>Math.round((Date.parse(a+'T12:00Z')-Date.parse(b+'T12:00Z'))/86400000),period=p.mode==='flexible'&&p.reset_days?Math.max(0,Math.floor(days(day,c.reset_anchor_date||c.start_date)/p.reset_days)):0;let cursor=period!==(c.reset_period||0)?0:c.cursor;for(const q of workoutOutbox()){const ctx=q.workout.program_context;if(q.intent==='finish'&&ctx?.activation_id===c.activation_id&&ctx.period===period&&ctx.cursor===cursor){cursor++;const done=c.initial_period===period?c.initial_completed_indices||[]:[];for(let i=0;i<p.steps.length&&done.includes(cursor%p.steps.length);i++)cursor++}}
const index=p.mode==='weekly'?(new Date(day+'T12:00Z').getUTCDay()+6)%7:p.mode==='cycle'?(days(day,c.start_date)+c.start_index)%p.steps.length:cursor%p.steps.length;if(p.steps[index]?.routine_id!==routineId)return null;return {program_id:p.id,activation_id:c.activation_id,cursor,period,progress_epoch:c.progress_epoch||c.activation_id,index,scheduled_day:day}}
