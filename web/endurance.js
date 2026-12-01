/* Running plans use the shared dialogs, theme and account-scoped offline shell. */
window.sundayEndurance=(()=>{
 let week=0,mode='current',saving=false,polling=false,pointerActive=false,pointerSettlesAt=0;
 document.addEventListener('pointerdown',()=>{pointerActive=true},true);
 for(const event of ['pointerup','pointercancel'])document.addEventListener(event,()=>{pointerActive=false;pointerSettlesAt=Date.now()+300},true);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pointerActive=false});
 const days=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
 const source=()=>data?.endurance||{plans:[],activities:[],active:null,state:{revision:0},analytics:{weeks:[]}};
 const active=()=>source().active;
 const key=account=>'sunday-endurance-outbox:'+account;
 function queue(account=data?.account?.id){try{return JSON.parse(localStorage.getItem(key(account))||'[]')}catch{return []}}
 function persist(rows,account=data.account.id){localStorage.setItem(key(account),JSON.stringify(rows))}
 const button=(label,action,id='',cls='text-btn',extra='')=>`<button type="button" class="${cls}" data-endurance="${action}" data-eid="${E(id)}" ${extra}>${label}</button>`;
 const time=s=>{s=Math.round(s);return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`};
 const distance=m=>`${num(distanceValue(m,'m'))} ${distanceUnit()}`;
 const fromDistance=v=>Number(v)*(metricUnits()?1000:1609.344);
 const paceUnit=()=>`min/${distanceUnit()}`;
 const paceTime=(secondsPerMetre,round=Math.round)=>time(round(secondsPerMetre*(metricUnits()?1000:1609.344)/5)*5);
 const observedPace=r=>r?.distance_m>0&&r?.moving_seconds>0?`${time(r.moving_seconds/distanceValue(r.distance_m,'m'))} ${paceUnit()}`:'';
 const paceTarget=p=>p.pace_target;
 const plannedTarget=p=>({...p,pace_target:active()?.pace_targets?.[p.intensity]||source().pace_profiles?.[p.intensity]});
 const targetPace=p=>{const t=paceTarget(p);return t?(t.source==='plan'?`${paceTime(t.seconds_per_m)} ${paceUnit()}`:`${paceTime(t.fast_seconds_per_m,Math.floor)}–${paceTime(t.slow_seconds_per_m,Math.ceil)} ${paceUnit()}`):null};
 const shortDate=d=>new Date(d+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric'});

 const duration=s=>{s=Math.round(s);return s<60?`${s} sec`:s%60===0?`${s/60} min`:s<120?`${s} sec`:`${Math.floor(s/60)} min ${s%60} sec`};
 const stepTarget=s=>s.seconds!=null?duration(s.seconds):distance(s.distance_m);
 function runTarget(p){
  const runs=p.steps.filter(s=>s.kind==='run'),first=p.steps.findIndex(s=>s.kind==='run'),last=p.steps.findLastIndex(s=>s.kind==='run'),middle=p.steps.slice(first,last+1),walks=middle.filter(s=>s.kind==='walk');
  const same=(rows)=>rows.every(s=>s.seconds===rows[0].seconds&&s.distance_m===rows[0].distance_m);
  const repeating=runs.length>1&&same(runs)&&walks.length===runs.length-1&&same(walks)&&middle.every((s,i)=>s.kind===(i%2?'walk':'run'));
  const total=runs.every(s=>s.seconds!=null)?duration(runs.reduce((n,s)=>n+s.seconds,0)):runs.every(s=>s.distance_m!=null)?distance(runs.reduce((n,s)=>n+s.distance_m,0)):null;
  const title=runs.length===1?'Run '+stepTarget(runs[0]):repeating?`Run ${stepTarget(runs[0])} × ${runs.length}`:total?`Run ${total} in ${runs.length} intervals`:`${runs.length} run intervals`;
  return {title,pace:targetPace(p)||({easy:'Easy pace',steady:'Steady pace',hard:'Hard effort'}[p.intensity]||'Easy pace'),recovery:repeating?`${stepTarget(walks[0])} walk between runs`:''};
 }
 function targetInfo(p){const target=runTarget(p);return `<div class="endurance-target-info"><span>${E(target.pace)}</span>${target.recovery?`<span>${E(target.recovery)}</span>`:''}</div>`}
 function breakdown(p){const target=paceTarget(p),metres=p.distance_m||p.steps.filter(s=>s.kind==='run').reduce((n,s)=>n+(s.distance_m||0),0);return `<details class="endurance-breakdown"><summary>Details</summary>${intervals(p)}${target?`<div class="endurance-detail-meta">${target.source==='plan'?'Planned pace':`Pace · ${target.samples} ${target.samples===1?'run':'runs'} · ${E(shortDate(target.last_date))}`}${metres?` · Target time ${time(metres*target.seconds_per_m)}`:''}</div>`:''}</details>`}

 function track(p){const timed=p.steps.every(s=>s.seconds!=null),weights=p.steps.map(s=>timed?s.seconds:1),total=weights.reduce((a,b)=>a+b,0);let x=0;return `<svg class="interval-track" viewBox="0 0 320 5" preserveAspectRatio="none" aria-hidden="true">${p.steps.map((s,i)=>{const width=weights[i]/total*320,rect=`<rect class="${s.kind}" x="${x}" width="${Math.max(.5,width-1)}" height="5" rx="1.5"/>`;x+=width;return rect}).join('')}</svg>`}
 function intervals(p){
  const steps=p.steps;let middle=steps,head='',tail='';
  if(steps[0]?.kind==='walk'){head=`<li><span>Warm-up walk</span><span>${stepTarget(steps[0])}</span></li>`;middle=steps.slice(1)}
  if(middle.at(-1)?.kind==='walk'){const s=middle.at(-1);tail=`<li><span>Cool-down walk</span><span>${stepTarget(s)}</span></li>`;middle=middle.slice(0,-1)}
  let rows=[];for(let i=0;i<middle.length;i++){const s=middle[i],value=stepTarget(s);if(i+1<middle.length&&s.kind==='run'&&middle[i+1].kind==='walk'){const walk=middle[i+1];let count=1;while(i+2*count+1<middle.length&&JSON.stringify(middle[i+2*count])===JSON.stringify(s)&&JSON.stringify(middle[i+2*count+1])===JSON.stringify(walk))count++;rows.push(`<li class="run-interval"><span>${count>1?count+' × ':''}Run ${value} / walk ${stepTarget(walk)}</span></li>`);i+=count*2-1}else rows.push(`<li class="${s.kind==='run'?'run-interval':''}"><span>${s.kind==='run'?'Run':'Walk'}</span><span>${value}</span></li>`)}
  return ` ${track(p)}<ul class="endurance-intervals">${head}${rows.join('')}${tail}</ul>`;
 }
 function pending(){const n=queue().length;return n?button(`${n} pending save${n===1?'':'s'}`,'pending','','endurance-pending'):''}
 function todaySummary(){
  const a=active(),attempt=a?.attempts.find(r=>r.date===data.today&&!r.skipped),scheduled=!a?.paused&&a?.schedule.find(r=>r.date===data.today),run=attempt?.activity||source().activities.find(r=>r.date===data.today);
  if(!attempt&&!scheduled&&!run)return null;
  const p=attempt?.prescription||scheduled?.prescription,label=p?runTarget(p).title:run.name,action=attempt?'review':scheduled?'session':'run',id=attempt?.id??scheduled?.workout_index??run.id;
  const status=attempt?(attempt.completion==='completed'?'Completed':attempt.completion==='shortened'?'Shortened':'Review run'):run?'Recorded':'';
  const detail=[status,run?distance(run.distance_m)+' · '+time(run.moving_seconds):[runTarget(p).pace,runTarget(p).recovery].filter(Boolean).join(' · ')].filter(Boolean).join(' · ');
  return {label,detail,action,id};
 }
 function today(){
  const summary=todaySummary();if(!summary)return '';
  const {label,detail,action,id}=summary;
  return `<section class="today-endurance" aria-label="Today’s run"><button type="button" data-endurance="${action}" data-eid="${E(id)}" class="today-workout-entry endurance-today-entry"><span class="today-workout-symbol">${navIcon('endurance')}</span><span class="today-workout-copy"><strong>${E(label)}</strong><small>${E(detail)}</small></span><span class="today-run-chevron" aria-hidden="true">›</span></button></section>`;
 }
 function weekView(){const start=shiftDay(data.today,-new Date(data.today+'T12:00:00').getDay()+week*7),a=active();return `<div class="endurance-week-head">${button('‹','week','-1','', 'aria-label="Previous week"')}<span>${E(shortDate(start))} – ${E(shortDate(shiftDay(start,6)))}</span>${button('›','week','1','','aria-label="Next week"')}</div><div class="endurance-week">${Array.from({length:7},(_,i)=>{const d=shiftDay(start,i),attempt=a?.attempts.find(r=>r.date===d&&!r.skipped),scheduled=a?.schedule.find(r=>r.date===d),run=source().activities.find(r=>r.date===d);return button(`<small>${['S','M','T','W','T','F','S'][i]}</small><span>${Number(d.slice(-2))}</span><i class="${attempt?.completion==='completed'?'done':attempt||run?'recorded':scheduled?'planned':''}"></i>`,'day',d,d===data.today?'is-today':'',`aria-label="${E(dateLabel(d))}${attempt?.completion==='completed'?', completed':attempt||run?', recorded':scheduled?', planned':''}"`) }).join('')}</div>`}
 // Program overview is a route: starting ability → current training → milestones.
 function startLabel(a){
  const p=a.plan,point=p.starting_point;
  if(point?.mode==='practice')return distance(point.distance_m)+' easy jog';
  if(point?.mode==='distance')return distance(point.distance_m)+' continuous';
  if(point?.mode==='time')return duration(point.seconds)+' continuous';
  if(point?.mode==='run_walk')return duration(point.seconds)+' run intervals';
  if(point?.mode==='new')return 'New to running';
  const first=p.workouts[a.start_index||0];
  return first?runTarget(first).title:'First run';
 }
 function stageLabel(a){
  if(a.goal_reached||a.complete&&!a.needs_distance)return 'Complete';
  if(a.progression)return 'Repeat '+distance(a.progression.distance_m);
  const p=a.schedule[0]?.prescription||a.plan.workouts[Math.min(a.cursor,a.plan.workouts.length-1)];
  if(a.needs_distance)return 'Continuous running';
  if(!p)return a.plan.training_stage==='distance'?'Building distance':'Run / walk';
  const runs=p.steps.filter(s=>s.kind==='run');
  return runs.some(s=>s.distance_m!=null)?'Building distance':runs.length===1?'Continuous running':'Run / walk';
 }
 function nextRun(a){
  const r=a.schedule[0];
  if(a.paused){const raw=a.plan.workouts[a.cursor],p=raw&&plannedTarget(raw);return `${p?button(`<span class="endurance-next-label">When resumed</span><span class="endurance-target">${E(runTarget(p).title)}</span>${targetInfo(p)}`,'session',a.cursor,'endurance-paused-preview'):''}<div class="endurance-status">${a.pause_reason&&a.pause_reason!=='Paused'?`<span>${E(a.pause_reason)}</span>`:'<span></span>'}${button('Resume','resume','','btn small')}</div>`}
  if(a.needs_distance)return `<div class="endurance-status">${button('Update in chat','chat','baseline','btn small')}</div>`;
  if(a.complete)return `<div class="endurance-status"><span>${a.goal_reached?'Goal reached':'Program complete'}</span>${button('Next goal','chat','next','btn small')}</div>`;
  if(!r)return '';
  return `<button type="button" data-endurance="session" data-eid="${r.workout_index}" class="endurance-next"><span class="endurance-next-label"><span>Next run</span><span>${E(r.date===data.today?'Today':r.date===shiftDay(data.today,1)?'Tomorrow':shortDate(r.date))}</span></span><span class="endurance-target">${E(runTarget(r.prescription).title)}</span>${targetInfo(r.prescription)}<span class="endurance-next-open">View run<span aria-hidden="true">›</span></span></button>`;
 }
 function growth(a){
  const timed=a.plan.goals.at(-1)?.metric==='continuous_seconds',metric=timed?'moving_seconds':'distance_m';
  const runs=a.attempts.filter(r=>r.completion==='completed'&&r.continuous&&!r.pain&&r.activity&&r.date<=data.today);
  if(!runs.length)return '';
  const best=Math.max(...runs.map(r=>r.activity[metric]||0)),point=a.plan.starting_point;
  const baseline=timed&&point?.mode==='time'?point.seconds:!timed&&point?.mode==='distance'?point.distance_m:0;
  const value=v=>timed?duration(v):distance(v),goal=a.plan.goals.at(-1);
  return button(`<span>Best continuous<span class="endurance-best-value">${E(value(best))}</span></span><span>${baseline&&best>baseline?`+${E(value(best-baseline))}<small>from start</small>`:'Since start'}<span class="endurance-chevron" aria-hidden="true">›</span></span><progress value="${Math.min(best,goal.target)}" max="${goal.target}" aria-label="Best continuous ${timed?'time':'distance'} toward ${E(goal.title)}"></progress>`,'goals','','endurance-growth');
 }
 function progressionStatus(a){
  const p=a.progression;if(!p||a.goal_reached)return '';
  const count=Math.min(p.comfortable_runs,p.required_runs);
  return button(`<span class="endurance-repeats"><span>${count} of ${p.required_runs} comfortable runs</span><span class="endurance-repeat-dots" aria-hidden="true">${Array.from({length:p.required_runs},(_,i)=>`<i class="${i<count?'done':''}"></i>`).join('')}</span></span>${p.next_distance_m?`<small>Next increase · ${E(distance(p.next_distance_m))}</small>`:''}<span class="endurance-chevron" aria-hidden="true">›</span>`,'progression','','endurance-progression-rule');
 }
 function followingRuns(a){
  if(a.complete||a.needs_distance)return '';
  const rows=a.plan.workouts.map((p,i)=>({p,i})).filter(r=>r.i>a.cursor&&(!a.progression||r.p.phase===a.progression.phase)).slice(0,2);
  if(!rows.length)return '';
  return `<div class="endurance-following"><small>Following runs${a.progression?'':' · projected'}</small>${rows.map(r=>button(`<span>${E(runTarget(plannedTarget(r.p)).title)}</span><small>${E(runTarget(plannedTarget(r.p)).pace)}</small>`,'session',r.i,'endurance-following-run')).join('')}</div>`;
 }
 function programPath(a){
  const last=a.milestones.at(-1);
  return `<ol class="endurance-route" aria-label="Current training"><li class="endurance-route-start"><span class="endurance-route-dot" aria-hidden="true"></span><div><small>${a.plan.starting_point?.mode==='practice'?'Starting run':a.plan.starting_point?'Starting point':'First session'} · ${E(shortDate(a.start_date))}</small><div>${E(startLabel(a))}</div></div></li><li class="endurance-route-current ${a.complete&&!a.needs_distance?'is-done':''}" ${!a.complete?'aria-current="step"':''}><span class="endurance-route-dot" aria-hidden="true"></span><div><div class="endurance-stage"><span>${E(stageLabel(a))}</span><small>${a.paused?'Paused':a.complete&&!a.needs_distance?'Done':'Current stage'}</small></div>${nextRun(a)}${followingRuns(a)}${progressionStatus(a)}${growth(a)}</div></li></ol>${last?button(`<span><small>Long-term goal</small><span>${E(last.title)}</span></span><span class="endurance-chevron" aria-hidden="true">›</span>`,'goals','','endurance-route-link endurance-long-goal'):''}`;
 }
 function progressionDetails(){
  const p=active()?.progression;if(!p)return;
  open('Repeat '+distance(p.distance_m),`<dl class="endurance-rule-details"><div><dt>Ready to build</dt><dd>${p.required_runs} consecutive comfortable runs</dd></div><div><dt>Run</dt><dd>Completed, no walking</dd></div><div><dt>Effort</dt><dd>Kinda easy or Very easy</dd></div><div><dt>Progress</dt><dd>${Math.min(p.comfortable_runs,p.required_runs)} of ${p.required_runs}</dd></div>${p.next_distance_m?`<div><dt>Next distance</dt><dd>${distance(p.next_distance_m)}</dd></div>`:''}<div><dt>Pace</dt><dd>Easy</dd></div></dl>`);
 }
 function emptyProgram(){
  const starter=source().beginner_available;
  return `<section class="endurance-program-empty"><h2>${starter?'Beginner 5K':'Running program'}</h2>${starter?`<div class="endurance-empty" role="status">${navigator.onLine?'Preparing program…':'Program setup pending sync'}</div>`:''}${button(starter?'Adjust in chat':'Plan in chat','chat','','endurance-chat-link')}${starter&&queue().some(r=>r.error)?button('Retry','retry','','text-btn'):''}</section>`;
 }
 function chatSetup(topic='',id=''){
  const plan=source().plans.find(p=>p.id===id)||active()?.plan;
  const message=topic==='days'?'Help me change the days I run.':topic==='baseline'?'Help me update my current running distance.':topic==='next'?'Help me choose my next running goal.':id&&plan?'Help me use my '+plan.name+' running program.':'Help me adjust my running program.';
  openChatDraft(message);
 }
 function coachingStatus(){
  const c=source().coaching;if(!c)return '';
  const label=c.enabled===false?'Automatic adjustments paused':['queued','running'].includes(c.status)?'Reviewing your runs…':['retry','failed'].includes(c.status)?'Automatic review delayed':c.latest?(c.latest.changed?'Plan updated':'Plan reviewed'):'';
  return label?button(`<span>${E(label)}</span><span aria-hidden="true">›</span>`,'coaching-review','','endurance-coach-status'):'';
 }
 function coachingDetails(){const c=source().coaching;open('Automatic adjustments',`${c?.latest?`<p>${E(c.latest.message)}</p>`:''}<div class="endurance-footer">${button(c?.enabled===false?'Enable automatic adjustments':'Pause automatic adjustments','coaching-toggle','','text-btn')}</div>`)}
 function home(){
  const s=source(),a=active(),reviews=a?.attempts.filter(r=>!r.skipped&&!r.completion)||[];
  return `<section class="endurance-home">${pending()}${a?`<section class="endurance-program" aria-label="Running program"><div class="endurance-program-head"><div><small>Running program</small><h2>${E(a.plan.name)}</h2></div>${button('•••','menu','','text-btn','aria-label="Running plan actions"')}</div>${button(a.plan.weekdays.map(d=>days[d]).join(' · ')+'<span aria-hidden="true">›</span>','chat','days','endurance-program-days','aria-label="Change run days in chat"')}${reviews.map(r=>button(`<span>Review run<small>${E(shortDate(r.date))}</small></span><span aria-hidden="true">›</span>`,'review',r.id,'endurance-row review-run')).join('')}${programPath(a)}${coachingStatus()}${button(navIcon('chat')+'<span>Adjust in chat</span>','chat','','endurance-chat-link')}${a.adjustments.length?`<small class="endurance-change">${E(a.adjustments.at(-1).reason)}</small>`:''}</section><section class="endurance-calendar" aria-label="Running week"><div class="endurance-heading"><h2>${week===0?'This week':week===1?'Next week':week===-1?'Last week':'Week'}</h2>${button('Schedule','schedule')}</div>${weekView()}</section>`:emptyProgram()}<section class="endurance-history"><div class="endurance-heading"><h2>Recent runs</h2>${button('+ Log','log')}</div>${s.activities.length?`<div class="endurance-run-list">${s.activities.slice(0,5).map(r=>button(`<span>${E(r.name)}<small>${E(shortDate(r.date))}</small></span><span>${distance(r.distance_m)}<small>${time(r.moving_seconds)} · ${observedPace(r)}</small></span>`,'run',r.id,'endurance-row')).join('')}</div>`:'<div class="endurance-empty">No recorded runs</div>'}<div class="endurance-inline">${button('Weekly totals','stats')}${s.activities.length>5?button('All runs','history'):''}${!a&&s.plans.length?button('Previous programs','plans'):''}${data.strava?.available?`<button type="button" class="text-btn" data-strava-open>Strava${data.strava.connected?' · Connected':''}</button>`:''}</div></section></section>`;
 }
 function history(){open('Runs',source().activities.map(r=>button(`<span>${E(r.name)}<small>${E(shortDate(r.date))}</small></span><span>${distance(r.distance_m)}<small>${time(r.moving_seconds)}</small></span>`,'run',r.id,'endurance-row')).join(''))}
 function open(title,html){modal(title,`<div class="endurance-overlay">${html}</div>`)}
 function session(index){
  const a=active(),i=Number(index),r=a?.schedule.find(r=>r.workout_index===i),p=r?.prescription||(a?.plan.workouts[i]?plannedTarget(a.plan.workouts[i]):null);
  if(!p||!Number.isInteger(i)||i<a.cursor)return;
  open(runTarget(p).title,`${targetInfo(p)}<div class="endurance-detail-meta">${a.paused?'Paused':r?E(dateLabel(r.date)):''} · Run ${i+1}</div>${breakdown(p)}${a.paused?'':`<div class="endurance-inline">${button('Move','move',i)}${i===a.cursor?button('Skip this date','skip'):''}${button('Link a run','link')}</div><div class="endurance-footer">${button('Log run','log','','btn small')}</div>`}`);
 }
 function showDay(day){const a=active(),r=a?.schedule.find(r=>r.date===day),attempt=a?.attempts.find(r=>r.date===day&&!r.skipped),runs=source().activities.filter(r=>r.date===day);if(attempt)return review(attempt.id);if(r)return session(r.workout_index);open(dateLabel(day),runs.length?runs.map(r=>button(`${E(r.name)} · ${distance(r.distance_m)}`,'run',r.id,'endurance-row')).join(''):`<div class="endurance-empty">${a&&day>=a.start_date?'Running rest day':'No recorded runs'}</div>`)}
 function menu(){const a=active();actionMenu(a.plan.name,`${button(menuIcon('edit')+'<span>Adjust in chat</span>','chat')}${button(menuIcon('edit')+'<span>Schedule</span>','schedule')}${button(menuIcon('check')+`<span>${a.paused?'Resume':'Pause'}</span>`,a.paused?'resume':'pause')}${button(menuIcon('check')+`<span>${source().coaching?.enabled===false?'Enable':'Pause'} automatic adjustments</span>`,'coaching-toggle')}${button(menuIcon('folder')+'<span>Previous programs</span>','plans')}${button(menuIcon('trash')+'<span>Delete program</span>','delete',a.plan_id,'is-destructive')}`)}
 function plans(){open('Running programs',source().plans.map(p=>button(`<span>${E(p.name)}<small>${p.weekdays.map(d=>days[d]).join(' · ')}</small></span><span>${p.id===active()?.plan_id?'Active':'›'}</span>`,'plan',p.id,'endurance-row')).join('')+`<div class="endurance-footer">${button('Plan in chat','chat','','btn small')}</div>`)}
 function planDetail(id){const p=source().plans.find(p=>p.id===id);if(!p)return;open(p.name,`<div>${p.weekdays.map(d=>days[d]).join(' · ')}</div><div class="endurance-footer">${button('Delete','delete',id)}${button(p.id===active()?.plan_id?'Adjust in chat':'Use with chat','chat-plan',id,'btn small')}</div>`)}
 function scheduleView(){const a=active();if(!a)return;const rows=mode==='original'?a.original_schedule:a.schedule;open('Run schedule',`<nav class="log-tabs">${button('Current','schedule-mode','current','',mode==='current'?'aria-current="page"':'')}${button('Original','schedule-mode','original','',mode==='original'?'aria-current="page"':'')}</nav>${mode==='current'?a.attempts.map(r=>button(`<span>${E(shortDate(r.date))}<small>Run ${r.workout_index+1}</small></span><span>${r.skipped?'Skipped':r.completion==='completed'?'Done':r.completion==='shortened'?'Shortened':'Review'}</span>`,'review',r.id,'endurance-row',r.skipped?'disabled':'')).join(''):''}${rows.map(r=>button(`<span>${E(shortDate(r.date))}<small>Run ${r.workout_index+1}${r.projected?' · Projected':''}</small></span><span>${E(runTarget(r.prescription).title)}${r.prescription.pace_target?`<small>${E(targetPace(r.prescription))}</small>`:''}</span>`,'session',r.workout_index,'endurance-row',mode==='original'?'disabled':'')).join('')}${a.paused?'<div class="endurance-empty">Paused</div>':''}`)}
 function goals(){const a=active();open('Milestones',a.milestones.map(m=>`<section class="endurance-milestone"><div>${E(m.title)}<span>${m.achieved_date?'Reached':'In progress'}</span></div><progress value="${Math.min(m.best,m.target)}" max="${m.target}" aria-label="${E(m.title)}"></progress><dl><div><dt>Best confirmed</dt><dd>${m.metric==='continuous_seconds'?time(m.best):distance(m.best)}</dd></div><div><dt>Original</dt><dd>${m.original_date?E(shortDate(m.original_date)):'—'}</dd></div><div><dt>${m.achieved_date?'Reached':'Projected'}</dt><dd>${m.achieved_date||m.projected_date?E(shortDate(m.achieved_date||m.projected_date)):'—'}</dd></div></dl></section>`).join(''))}
 function review(id){const r=active()?.attempts.find(r=>r.id===id);if(!r||r.skipped)return;const run=r.activity;open('Review run',`<div class="endurance-detail-meta">${E(dateLabel(r.date))}${run?' · '+distance(run.distance_m)+' · '+time(run.moving_seconds):''}</div><div>${E(runTarget(r.prescription).title)}</div><form data-endurance-form="review" data-eid="${E(id)}"><fieldset class="endurance-options"><legend>Session</legend>${[['completed','As planned'],['shortened','Shortened']].map(([v,l])=>`<label><input type="radio" name="completion" value="${v}" ${r.completion===v?'checked':''} required><span>${l}</span></label>`).join('')}</fieldset><fieldset class="endurance-options difficulty"><legend>Effort <small>Optional</small></legend>${['Very hard','Kinda hard','Kinda easy','Very easy'].map((l,i)=>`<label><input type="radio" name="difficulty" value="${i+1}" ${r.difficulty===i+1?'checked':''}><span>${l}</span></label>`).join('')}</fieldset><label class="endurance-checkbox"><input type="checkbox" name="pain" ${r.pain?'checked':''}>Pain during the run</label><label class="endurance-checkbox"><input type="checkbox" name="continuous" ${r.continuous?'checked':''}>No walking in the recorded activity</label><div class="endurance-footer">${button('Unlink','unlink',id)}<button class="btn">Save</button></div></form>`)}
 function runDetail(id){const r=source().activities.find(r=>r.id===id);if(!r)return;const attempt=active()?.attempts.find(a=>a.activity_id===id);if(attempt)return review(attempt.id);open(r.name,`<div class="endurance-detail-meta">${E(dateLabel(r.date))}</div><div class="endurance-run-metrics"><span>${distance(r.distance_m)}</span><span>${time(r.moving_seconds)}</span><span>${observedPace(r)}</span></div><form data-endurance-form="run-review" data-eid="${E(id)}">${paceFields(source().run_reviews?.[id])}<div class="endurance-footer"><button class="btn">Save</button></div></form>${active()?`<div class="endurance-footer">${button('Link to next session','match',r.id)}</div>`:''}`)}
 function link(){const used=new Set(active()?.attempts.map(r=>r.activity_id));const rows=source().activities.filter(r=>!used.has(r.id));open('Link a run',rows.length?rows.map(r=>button(`<span>${E(r.name)}<small>${E(shortDate(r.date))}</small></span><span>${distance(r.distance_m)}</span>`,'match',r.id,'endurance-row')).join(''):'<div class="endurance-empty">No unlinked runs</div>')}
 function paceFields(r={}){return `<label class="field">Effort<select name="intensity" aria-label="Run effort"><option value="">Not recorded</option>${[['easy','Easy'],['steady','Steady'],['hard','Hard']].map(([v,l])=>`<option value="${v}" ${r?.intensity===v?'selected':''}>${l}</option>`).join('')}</select></label><label class="endurance-checkbox"><input type="checkbox" name="continuous" ${r?.continuous?'checked':''}>No walking in the recorded activity</label>`}
 function log(){open('Log run',`<form data-endurance-form="log">${field('Date','date','date',data.today,'max="'+data.today+'" required')}${field('Name','name','text','','placeholder="Run" maxlength="120"')}<div class="form-grid">${field('Distance ('+distanceUnit()+')','distance','number','','step="any" min="0" required')}${field('Moving time (min)','minutes','number','','step="any" min="0" required')}</div><details class="endurance-breakdown"><summary>Run details</summary>${paceFields()}</details><div class="endurance-footer"><button class="btn">Save</button></div></form>`)}
 function stats(){const rows=source().analytics.weeks,max=Math.max(1,...rows.map(r=>r.distance_m));open('Weekly totals',`<div class="endurance-chart" aria-label="Weekly running distance">${rows.map((r,i)=>button(`<span>${num(distanceValue(r.distance_m,'m'))}</span><svg viewBox="0 0 12 85" width="12" height="85" aria-hidden="true"><rect x="0" y="${85-Math.max(2,r.distance_m/max*85)}" width="12" height="${Math.max(2,r.distance_m/max*85)}" rx="4"/></svg><small>${E(shortDate(r.date))}</small>`,'stat-week',i,'',`aria-label="Week of ${E(shortDate(r.date))}: ${distance(r.distance_m)}"`)).join('')}</div><small>${distanceUnit()} · Sunday–Saturday</small>`)}
 function proposal(p){const a=p.args||{},plan=a.plan||a,old=source().plans.find(r=>r.id===(a.id||a.plan_id));const title=plan.name||old?.name||'Running plan';const labels={endurance_start:'Start plan',endurance_plan_save:a.expected_revision?'Update plan':'Create plan',endurance_activate:a.plan_id?'Use plan':'Deactivate plan',endurance_plan_delete:'Delete plan',endurance_feedback:'Review run',endurance_run_save:'Log run',endurance_adjust:{pause:'Pause plan',resume:'Resume plan',move:'Move run',skip:'Skip date',match:'Link run',unlink:'Unlink run'}[a.mode]};const rows=[plan.weekdays?.map(d=>days[d]).join(', '),plan.workouts?.length?plan.workouts.length+' runs':null,a.start_date?dateLabel(a.start_date):a.date?dateLabel(a.date):null,a.distance_m?distance(a.distance_m):null,a.moving_seconds?time(a.moving_seconds):null,a.completion==='completed'?'As planned':a.completion==='shortened'?'Shortened':null];return `<h3>${E(labels[p.action]||'Cardio')}</h3><p>${E(title)}</p>${rows.filter(Boolean).map(v=>`<p>${E(v)}</p>`).join('')}${plan.workouts?`<details><summary>Sessions</summary>${plan.workouts.map((w,i)=>`<div class="endurance-proposal-session">${i+1}. ${E(runTarget(w).title)}${targetInfo(w)}${breakdown(w)}</div>`).join('')}</details>`:''}`}
 function repaint(){if((view==='endurance'||view==='today')&&!document.querySelector('dialog[open]'))withStableScroll(()=>render())}
 async function reload(background=false){const account=data?.account.id;if(!account)return;const fresh=await request('/api/endurance');if(account!==data?.account.id)return;if(background&&(pointerActive||Date.now()<pointerSettlesAt||document.querySelector('dialog[open]')))return;if(background&&JSON.stringify(fresh)===JSON.stringify(data.endurance))return;data.endurance=fresh;cacheOfflineState(data);repaint();if(fresh.beginner_available)queueMicrotask(sync)}
 async function sync(){
  if(!data?.account)return;
  if(source().beginner_available&&!queue().length){
   const id='endurance-beginner-v1';
   persist([{id,body:{account_id:data.account.id,action:'endurance_beginner',args:{request_id:id}}}]);
  }
  await flush();
 }
 async function flush(){if(saving||!navigator.onLine||!data?.account||!queue().length)return;saving=true;const account=data.account.id;try{while(account===data?.account.id){const rows=queue(account),item=rows[0];if(!item||item.error)break;try{await request('/api/endurance/action',item.body);const latest=queue(account);if(latest[0]?.id===item.id){latest.shift();persist(latest,account)}}catch(error){if(error.confirmed){const latest=queue(account);if(latest[0]?.id===item.id){latest[0].error=error.message;persist(latest,account)}}break}}if(account===data?.account.id)await reload()}catch{}finally{saving=false;if(account===data?.account.id&&navigator.onLine&&queue(account).length&&!queue(account)[0].error)setTimeout(flush,3000)}}
 async function save(action,args){const account=data.account.id,rows=queue(account);if(rows.some(r=>r.error))throw new Error('Resolve the pending save first.');const id=uid();rows.push({id,body:{account_id:account,action,args:{...args,request_id:id}}});persist(rows,account);await flush();const remaining=queue(account).find(r=>r.id===id);if(remaining?.error){persist(queue(account).filter(r=>r.id!==id),account);throw new Error(remaining.error);}closeDialog($('#modal'));repaint();toast(remaining?'Saved on this phone · sync pending':'Saved');return !remaining}
 function pendingView(){const rows=queue();open('Pending saves',rows.map(r=>`<div class="endurance-pending-item"><span>${E(r.body.action.replace('endurance_','').replaceAll('_',' '))}</span><small>${E(r.error||'Waiting to sync')}</small>${r.error?button('Discard','discard-pending',r.id):''}</div>`).join('')+button('Retry','retry','','btn small'))}
 const adjust=(mode,args={})=>save('endurance_adjust',{mode,enrollment_id:active().id,expected_revision:active().revision,...args});
 document.addEventListener('click',async e=>{const b=e.target.closest('[data-endurance]');if(!b||b.disabled)return;e.preventDefault();const action=b.dataset.endurance,id=b.dataset.eid;try{switch(action){
  case 'open':navigate('endurance');break;
  case 'chat':chatSetup(id);break;case 'coaching-toggle':await adjust('coaching',{enabled:source().coaching?.enabled===false});break;case 'coaching-review':coachingDetails();break;case 'chat-plan':chatSetup('',id);break;
  case 'history':history();break;case 'menu':menu();break;case 'plans':plans();break;case 'plan':planDetail(id);break;
  case 'session':session(id);break;case 'day':showDay(id);break;case 'week':week+=Number(id);repaint();break;
  case 'schedule':scheduleView();break;case 'schedule-mode':mode=id;scheduleView();break;case 'goals':goals();break;case 'progression':progressionDetails();break;
  case 'log':log();break;case 'run':runDetail(id);break;case 'review':review(id);break;case 'link':link();break;
  case 'stats':stats();break;case 'stat-week':{const w=source().analytics.weeks[Number(id)];open(shortDate(w.date)+' – '+shortDate(shiftDay(w.date,6)),`<div class="endurance-run-metrics"><span>${w.runs} runs</span><span>${distance(w.distance_m)}</span><span>${time(w.seconds)}</span></div>`);break}
  case 'move':open('Move run',`<form data-endurance-form="move" data-eid="${id}">${field('Date','date','date',active().schedule.find(r=>r.workout_index===Number(id)).date,'min="'+data.today+'" required')}<div class="endurance-footer"><button class="btn">Move</button></div></form>`);break;
  case 'pause':case 'resume':await adjust(action);break;case 'skip':await adjust('skip');break;case 'match':await adjust('match',{activity_id:id});break;case 'unlink':await adjust('unlink',{attempt_id:id});break;
  case 'delete':open('Delete running program',`<p>${E(source().plans.find(p=>p.id===id)?.name)}</p><div class="endurance-footer">${button('Cancel','plans')}${button('Delete program','confirm-delete',id,'btn danger')}</div>`);break;
  case 'confirm-delete':{const p=source().plans.find(p=>p.id===id);await save('endurance_plan_delete',{id,expected_revision:p.revision,expected_state_revision:source().state.revision});break}
  case 'pending':pendingView();break;case 'discard-pending':persist(queue().filter(r=>r.id!==id));pendingView();break;case 'retry':{const rows=queue();for(const row of rows)delete row.error;persist(rows);await flush();pendingView();break}
 }}catch(error){toast(error.message,true)}});
 document.addEventListener('submit',async e=>{const f=e.target;if(!f.matches('[data-endurance-form]'))return;e.preventDefault();e.stopImmediatePropagation();const submit=e.submitter;if(submit?.disabled||f.dataset.saving==='true')return;f.dataset.saving='true';if(submit)submit.disabled=true;const values=new FormData(f),id=f.dataset.eid;try{switch(f.dataset.enduranceForm){
  case 'review':{const r=active().attempts.find(r=>r.id===id);await save('endurance_feedback',{id,expected_revision:r.revision,completion:values.get('completion'),difficulty:values.has('difficulty')?Number(values.get('difficulty')):null,pain:values.has('pain'),continuous:values.has('continuous')});break}
  case 'move':await adjust('move',{workout_index:Number(id),date:values.get('date')});break;
  case 'log':await save('endurance_run_save',{id:'manual:'+uid(),date:values.get('date'),name:values.get('name'),distance_m:fromDistance(values.get('distance')),moving_seconds:Number(values.get('minutes'))*60,continuous:values.has('continuous'),intensity:values.get('intensity')||null});break;
  case 'run-review':await save('endurance_run_review',{id,expected_revision:source().run_reviews?.[id]?.revision||0,continuous:values.has('continuous'),intensity:values.get('intensity')||null});break;

 }}catch(error){toast(error.message,true)}finally{delete f.dataset.saving;if(submit)submit.disabled=false}},true);
 async function poll(){if(polling||document.hidden||!data||!navigator.onLine)return;if(queue().length){await flush();return}if(!['today','endurance'].includes(view)||document.querySelector('dialog[open]')||busy)return;polling=true;try{await reload(true)}catch{}finally{polling=false}}
 setInterval(poll,15000);addEventListener('online',sync);document.addEventListener('visibilitychange',()=>{if(!document.hidden)void poll()});
 return {home,today,todaySummary,proposal,sync};
})();
