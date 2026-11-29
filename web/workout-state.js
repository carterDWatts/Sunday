/* The same next-set order drives the sheet and the lock screen, including supersets. */
const workoutCheckIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m7.5 12 3 3 6-6"/></svg>';
function nextWorkoutSet(w){return w?nativeWorkoutRows(w).find(s=>!s.row.completed)?.index??null:null}
function paintWorkoutStates(){
 const w=liveWorkout();if(!w)return;
 const next=nextWorkoutSet(w),rest=currentRest(),running=rest&&rest.until>Date.now();
 for(const el of document.querySelectorAll('.workout-set')){
  const check=el.querySelector('.workout-complete'),index=Number(check?.dataset.id),row=w.sets[index];if(!row)continue;
  const current=index===next,state=row.completed?'completed':current?'current':'pending';
  el.dataset.state=state;el.classList.toggle('is-current',current);
  if(current)el.setAttribute('aria-current','step');else el.removeAttribute('aria-current');
  const label=el.querySelector('.workout-next');if(label){label.hidden=!current;label.textContent=running?'Next':'Now'}
  check.setAttribute('aria-description',row.completed?'Set completed':current?(running?'Next set after rest':'Current set'):'Set not completed');
 }
 for(const el of document.querySelectorAll('.workout-rest-slot')){
  const index=Number(el.dataset.restSet);el.dataset.state=running&&rest.set_index===index?'running':w.sets[index]?.completed?'completed':'pending';
 }
}

let workoutRestAudio=null;
function prepareWorkoutRestSound(){
 if(window.sundayNativeRestAlerts)return;
 const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)return;
 try{workoutRestAudio ||= new Audio();void workoutRestAudio.resume().catch(()=>{})}catch{}
}
function playWorkoutRestSound(){
 if(window.sundayNativeRestAlerts||document.hidden||workoutRestAudio?.state!=='running')return;
 // A short, soft two-note cue; no speech and no repeating alarm.
 const ctx=workoutRestAudio,start=ctx.currentTime;
 for(const [offset,frequency] of [[0,659.25],[.24,880]]){
  const oscillator=ctx.createOscillator(),gain=ctx.createGain();oscillator.frequency.value=frequency;
  gain.gain.setValueAtTime(0,start+offset);gain.gain.linearRampToValueAtTime(.12,start+offset+.015);gain.gain.exponentialRampToValueAtTime(.001,start+offset+.3);
  oscillator.connect(gain);gain.connect(ctx.destination);oscillator.start(start+offset);oscillator.stop(start+offset+.32);
 }
}
document.addEventListener('pointerdown',()=>{if(typeof data!=='undefined'&&data&&liveWorkout())prepareWorkoutRestSound()},{passive:true});
