/* Workout records compare completed working sets with earlier completed sessions.
   Normalize units before comparison. Ties and first observations are not PRs. */
function workoutRecordMetrics(workout,catalogue=[]){
 const normalize=s=>String(s||'').trim().replace(/\s+/g,' ').toLowerCase(),aliases=new Map();
 for(const m of catalogue)for(const name of [m.name,...(m.aliases||[])]){const key=normalize(name);aliases.set(key,aliases.has(key)&&aliases.get(key)!==m.id?null:m.id)}
 const groups=new Map(),valid=n=>typeof n==='number'&&Number.isFinite(n)&&n>0;
 for(const row of workout.sets||[]){
  if(row.completed===false||/warm/i.test(row.set_type||''))continue;
  const movementId=row.movement_id||aliases.get(normalize(row.exercise)),movement=catalogue.find(m=>m.id===movementId),kind=row.tracking_type||movement?.tracking_type||(/assist/i.test(row.set_type||'')?'assisted_reps':'weight_reps');
  const key=(movementId?'id:'+movementId:'name:'+normalize(row.exercise))+':'+kind;
  if(!groups.has(key))groups.set(key,{key,name:row.exercise,weight:null,volume:null,e1rm:null,reps:null});
  const g=groups.get(key);
  if(!valid(row.reps)||!Number.isInteger(row.reps))continue;
  if(kind==='reps'){g.reps=Math.max(g.reps||0,row.reps);continue}
  if(kind!=='weight_reps'||!Number.isFinite(row.weight)||row.weight<0||!['lb','kg'].includes(row.weight_unit))continue;
  const weight=row.weight*(row.weight_unit==='kg'?2.2046226218488:1);
  g.weight=Math.max(g.weight||0,weight);g.volume=(g.volume||0)+weight*row.reps;
  if(weight>0&&row.reps<=12)g.e1rm=Math.max(g.e1rm||0,weight*(row.reps===1?1:1+row.reps/30));
 }
 return [...groups.values()];
}
function workoutPersonalRecords(workout,history,catalogue=[]){
 const day=workout.date||workout.day,id=String(workout.id||'').replace(/^live:/,''),prior=new Map();
 // Source history is ordered by date, retaining session order within a day.
 const currentIndex=history.findIndex(w=>String(w.id).replace(/^live:/,'')===id);
 for(const [i,w] of history.entries()){
  if(String(w.id).replace(/^live:/,'')===id||(w.day||w.date)>day||(currentIndex>=0&&(w.day||w.date)===day&&i>=currentIndex))continue;
  for(const g of workoutRecordMetrics(w,catalogue)){
   if(!prior.has(g.key))prior.set(g.key,{});const best=prior.get(g.key);
   for(const metric of ['weight','volume','e1rm','reps'])if(g[metric]!=null)best[metric]=Math.max(best[metric]||0,g[metric]);
  }
 }
 return workoutRecordMetrics(workout,catalogue).map(g=>({...g,records:['weight','volume','e1rm','reps'].filter(k=>g[k]!=null&&prior.get(g.key)?.[k]!=null&&g[k]>prior.get(g.key)[k]+Math.max(.0001,prior.get(g.key)[k]*1e-9)).map(k=>({metric:k,value:g[k],previous:prior.get(g.key)[k]}))}));
}
function makeWorkoutFinish(workout,history,catalogue=[],finishedAt=Date.now()){
 const completed=(workout.sets||[]).filter(s=>s.completed),w={...workout,sets:completed};
 const exercises=workoutPersonalRecords(w,history,catalogue);
 return {id:workout.id,activity:workout.activity,date:workout.date,sets:completed.length,seconds:Math.max(0,Math.round((finishedAt-Date.parse(workout.started_at))/1000)),volume:exercises.reduce((n,g)=>n+(g.volume||0),0),exercises};
}
function workoutRecordBadge(record){
 const label={weight:'Weight',volume:'Volume',e1rm:'Est. 1RM',reps:'Reps'}[record.metric],value=record.metric==='reps'?num(record.value):weightText(record.value,'lb');
 return `<span class="workout-pr" role="img" aria-label="${E(label+' personal record: '+value)}"><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="7" r="4.5"/><path d="m6.5 11-1 6 4.5-2 4.5 2-1-6"/></svg><span>${label} PR <span class="workout-pr-value">${E(value)}</span></span></span>`;
}
function showWorkoutFinish(summary,offer){
 const account=data.account.id,records=summary.exercises.filter(g=>g.records.length),minutes=Math.floor(summary.seconds/60),duration=minutes+':'+String(summary.seconds%60).padStart(2,'0');
 modal('Workout complete',`<section class="workout-finish"><h3>${E(summary.activity)}</h3><dl class="workout-finish-totals"><div><dt>Time</dt><dd>${duration}</dd></div><div><dt>Sets</dt><dd>${summary.sets}</dd></div>${summary.volume>0?`<div><dt>Working volume</dt><dd>${E(weightText(summary.volume,'lb'))}</dd></div>`:''}</dl>${records.length?`<section class="workout-finish-records" aria-label="Personal records">${records.map(g=>`<div class="workout-finish-exercise"><h4>${E(g.name)}</h4><div class="workout-pr-list">${g.records.map(workoutRecordBadge).join('')}</div></div>`).join('')}</section>`:''}${!navigator.onLine?'<span class="workout-finish-sync" role="status">Saved offline</span>':''}<footer><button type="button" class="btn small" data-workout-finish="done">Done</button></footer></section>`);
 const dialog=$('#modal');dialog.classList.add('workout-finish-sheet');
 dialog.addEventListener('close',()=>{dialog.classList.remove('workout-finish-sheet');if(data?.account.id===account)showTemplateUpdate(offer)},{once:true});
}
document.addEventListener('click',event=>{if(event.target.closest('[data-workout-finish="done"]'))closeDialog($('#modal'))});
