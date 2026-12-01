"""Account-local running plans, immutable baselines and evidence-gated progression."""
import copy
from datetime import date, timedelta
import time
import uuid
from grocery import require, checked_date, number
from endurance_plans import make_plan, prescription
from endurance_pace import learn_paces, apply_paces
from endurance_goals import starting_suggestion, reached, distance_workouts, practice_workouts, practice_settings

WRITE_ACTIONS={'endurance_beginner','endurance_start','endurance_plan_save','endurance_plan_delete','endurance_activate','endurance_adjust','endurance_feedback','endurance_run_save','endurance_run_review'}

BEGINNER_ID='sunday-beginner-5k'


def beginner_available(s,db):
    # An explicitly stopped/deleted program must never reappear on refresh.
    return state(s,db)['revision']==0 and not db.execute(
        "SELECT 1 FROM documents WHERE kind IN ('endurance_plan','endurance_enrollment') LIMIT 1").fetchone()


def beginner(s,db,a):
    """Atomic first-use default. A concurrent chat setup always takes precedence."""
    if not beginner_available(s,db):return {'created':False}
    units=s.get(db,'meta','settings',{}).get('unit_system','imperial')
    plan=start(s,db,{'expected_state_revision':0,'plan':{
        'id':BEGINNER_ID,'expected_revision':0,'kind':'goal','name':'Beginner 5K',
        'goal_type':'5k','starting_point':{'mode':'new'},'weekdays':[0,2,4],
        'distance_units':'metric' if units=='metric' else 'imperial'}})
    return {'created':True,'plan_id':plan['id']}


def plus(day, days):return (date.fromisoformat(day)+timedelta(days=days)).isoformat()
def state(s,db):return s.get(db,'endurance_state','current',{'revision':0,'enrollment_id':None})
def enrollment(s,db):
    current=state(s,db)
    return s.get(db,'endurance_enrollment',current['enrollment_id']) if current['enrollment_id'] else None


def activities(s,db,today):
    return {r['id']:r for r in s.all(db,'endurance_activity') if r.get('date','')<=today and
            (r.get('source')!='strava' or r.get('fetched_at',0)>time.time()-7*86400)}


def attempts(s,db,e):
    return sorted([r for r in s.all(db,'endurance_attempt') if r['enrollment_id']==e['id']],key=lambda r:(r['date'],r['id']))


def paces(s,db,today,exclude=()):
    return learn_paces(activities(s,db,today),{r['id']:r for r in s.all(db,'endurance_run_review')},
                       s.all(db,'endurance_attempt'),today,exclude)


def revision(old,args,label='Plan'):
    require(args.get('expected_revision')==old.get('revision',0),label+' changed; refresh first')


def bump(s,db,e):
    e['revision']+=1;s.put(db,'endurance_enrollment',e['id'],e)


def next_day(start,weekdays,blocked=()):
    for i in range(370):
        day=plus(start,i)
        if date.fromisoformat(day).weekday() in weekdays and day not in blocked:return day
    require(False,'No available run day; change your selected days or leg-day spacing')


def practice_stage(e, rows, cursor):
    policy=e['plan'].get('progression_policy')
    if not policy or policy.get('kind')!='repeat_then_build':return None
    workouts=e['plan']['workouts'];index=min(cursor,len(workouts)-1);phase=workouts[index]['phase']
    distance=prescription(workouts[index])['continuous_distance_m']
    eligible=[r for r in rows if not r.get('excluded') and not r.get('skipped')
              and r['prescription'].get('phase')==phase and r.get('completion')=='completed'
              and r.get('continuous') and not r.get('pain') and r.get('difficulty') in (3,4)]
    # Count consecutive comfortable exposures at this level. A hard/shortened run resets the count.
    count=0
    for r in rows:
        if r.get('excluded') or r.get('skipped') or r['prescription'].get('phase')!=phase:continue
        if r in eligible:count+=1
        elif r.get('completion') is not None:count=0
    following=next((prescription(w)['continuous_distance_m'] for w in workouts[index+1:] if w['phase']>phase),None)
    required=policy['comfortable_runs']
    for rule in policy.get('rules',[]):
        if rule['from_index']<=index:required=rule['comfortable_runs']
    return {'phase':phase,'distance_m':distance,'comfortable_runs':count,
            'required_runs':required,'next_distance_m':following}


def progress(e,rows):
    cursor=e['start_index'];reasons=[];hard=[]
    for position,row in enumerate(rows):
        if row.get('excluded') or row.get('skipped'):continue
        if row['workout_index']!=cursor:continue
        if (e['plan'].get('progression_policy') and cursor<len(e['plan']['workouts'])
                and row['prescription'].get('phase')!=e['plan']['workouts'][cursor]['phase']):continue
        rating=row.get('difficulty');completed=row.get('completion')=='completed'
        if row.get('pain'):
            reasons.append({'date':row['date'],'reason':'Pain reported'});continue
        if not completed:
            reasons.append({'date':row['date'],'reason':'Shortened run' if row.get('completion')=='shortened' else 'Awaiting review'});continue
        easy=row['prescription']['intensity']=='easy'
        hard.append(rating==1)
        if easy and rating in (1,2):
            if len(hard)>=2 and all(hard[-2:]):
                cursor=max(e['start_index'],cursor-1);hard=[]
                reasons.append({'date':row['date'],'reason':'Step back after repeated difficulty'})
            else:reasons.append({'date':row['date'],'reason':'Repeat after a difficult run'})
            continue
        stage=practice_stage(e,rows[:position+1],cursor)
        next_index=cursor+1
        edit_boundary=any(rule['from_index']==next_index for rule in e['plan'].get('progression_policy',{}).get('rules',[]))
        if stage and not edit_boundary and next_index<len(e['plan']['workouts']) and e['plan']['workouts'][next_index]['phase']>stage['phase'] and stage['comfortable_runs']<stage['required_runs']:
            reasons.append({'date':row['date'],'reason':f"{stage['comfortable_runs']} of {stage['required_runs']} comfortable runs"})
            continue
        cursor+=1;hard=[]
    return min(cursor,len(e['plan']['workouts'])),reasons


def schedule(e,rows,today,blocked=(),runs=None):
    cursor,reasons=progress(e,rows)
    if reached(e,rows,runs or {}):return [],len(e['plan']['workouts']),reasons
    if e['plan'].get('kind')=='goal' and e['plan'].get('training_stage')=='distance' and cursor>=len(e['plan']['workouts']):
        cursor=len(e['plan']['workouts'])-1
    latest=max([r['date'] for r in rows if not r.get('excluded')],default=None)
    earliest=max(e['start_date'],plus(latest,2) if latest else e['start_date'])
    nominal=next_day(earliest,e['plan']['weekdays'])
    if nominal<today and cursor<len(e['plan']['workouts']):
        reasons.append({'date':today,'reason':'Missed session','from':nominal})
    if e.get('paused'):return [],cursor,reasons
    start=max(today,earliest);out=[]
    for index in range(cursor,len(e['plan']['workouts'])):
        override=e.get('moves',{}).get(str(index))
        day=override if override and override>=start and override not in blocked else next_day(start,e['plan']['weekdays'],blocked)
        row={'id':e['id']+':'+str(index),'workout_index':index,'date':day,
             'prescription':prescription(e['plan']['workouts'][index]),'projected':index>cursor}
        out.append(row);start=plus(day,2)
    return out,cursor,reasons


def plan_save(s,db,a):
    ident=a.get('id') or str(uuid.uuid4());require(isinstance(ident,str) and 0<len(ident)<=150,'Invalid plan')
    old=s.get(db,'endurance_plan',ident);revision(old or {'revision':0},a)
    plan={'id':ident,**make_plan(a,old),'revision':(old or {}).get('revision',0)+1}
    e=enrollment(s,db)
    if old and e and e['plan_id']==ident:
        cursor,_=progress(e,attempts(s,db,e))
        require(len(plan['workouts'])>=cursor and plan['workouts'][:cursor]==old['workouts'][:cursor],'Completed sessions cannot be changed; edit upcoming runs')
        # The original prescription and calendar are immutable, including after edits.
        e['plan']=copy.deepcopy(plan);bump(s,db,e)
    s.put(db,'endurance_plan',ident,plan)
    return plan


def start(s,db,a):
    require(a.get('expected_state_revision')==state(s,db)['revision'],'Active plan changed; refresh first')
    require(isinstance(a.get('plan'),dict),'Choose a plan')
    plan=plan_save(s,db,a['plan'])
    activate(s,db,{'plan_id':plan['id'],'plan_revision':plan['revision'],'expected_revision':a['expected_state_revision'],
                    'start_date':a.get('start_date',s.current_day(db)),'start_index':a.get('start_index',0),
        **({'paused':a['paused']} if 'paused' in a else {})})
    return plan


def plan_delete(s,db,a):
    plan=s.get(db,'endurance_plan',a.get('id'));require(plan,'Plan not found');revision(plan,a)
    current=state(s,db);require(a.get('expected_state_revision')==current['revision'],'Active plan changed; refresh first')
    e=enrollment(s,db)
    if e and e['plan_id']==plan['id']:
        current.update(enrollment_id=None,revision=current['revision']+1);s.put(db,'endurance_state','current',current)
    db.execute("DELETE FROM documents WHERE kind='endurance_plan' AND id=?",(plan['id'],))
    return {'deleted':plan['id']}


def activate(s,db,a):
    current=state(s,db);revision(current,a,'Active plan')
    if a.get('plan_id') is None:
        current.update(enrollment_id=None,revision=current['revision']+1);s.put(db,'endurance_state','current',current);return current
    plan=s.get(db,'endurance_plan',a.get('plan_id'));require(plan,'Plan not found')
    require(a.get('plan_revision')==plan['revision'],'Plan changed; refresh first')
    today=s.current_day(db);start=checked_date(a.get('start_date',today))
    require(plus(today,-365)<=start<=plus(today,365),'Choose a start date within one year')
    index=a.get('start_index',0);require(type(index) is int and 0<=index<len(plan['workouts']),'Choose a starting session')
    previous=enrollment(s,db);paused=a.get('paused',bool(previous and previous.get('paused')))
    require(type(paused) is bool,'Paused must be true or false')
    e={'id':str(uuid.uuid4()),'plan_id':plan['id'],'plan':copy.deepcopy(plan),'original_plan':copy.deepcopy(plan),
       'start_date':start,'start_index':index,'paused':False,'revision':1,'moves':{},'ignored':[],
       'auto_adjust':(previous or {}).get('auto_adjust',True)}
    e['original_schedule']=apply_paces(schedule(e,[],start)[0],paces(s,db,today))
    e['paused']=paused;e['pause_reason']=(previous or {}).get('pause_reason') or 'Paused' if paused else None
    s.put(db,'endurance_enrollment',e['id'],e)
    current.update(enrollment_id=e['id'],revision=current['revision']+1);s.put(db,'endurance_state','current',current)
    reconcile(s,db)
    return current


def add_attempt(s,db,e,run,scheduled):
    scheduled=copy.deepcopy(scheduled)
    apply_paces([scheduled],paces(s,db,run['date'],exclude=(run['id'],)),e.get('pace_targets'))
    row={'id':str(uuid.uuid4()),'enrollment_id':e['id'],'activity_id':run['id'],
         'date':run['date'],'scheduled_date':scheduled['date'],'workout_index':scheduled['workout_index'],
         'prescription':copy.deepcopy(scheduled['prescription']),'completion':None,'difficulty':None,'pain':False,'continuous':False,'revision':1}
    s.put(db,'endurance_attempt',row['id'],row);bump(s,db,e);return row


def reconcile(s,db):
    """Import matching is durable, account-local and independent of an open phone."""
    e=enrollment(s,db)
    if not e or e.get('paused'):return
    today=s.current_day(db);runs=activities(s,db,today);rows=attempts(s,db,e)
    if reached(e,rows,runs):return
    if any(not r.get('excluded') and not r.get('skipped') and r.get('completion') is None for r in rows):return
    used={r.get('activity_id') for r in s.all(db,'endurance_attempt') if not r.get('excluded')}
    candidates=[r for r in runs.values() if r['id'] not in used and r['id'] not in e.get('ignored',[]) and r['date']>=e['start_date']]
    for run in sorted(candidates,key=lambda r:(r['date'],r.get('started_at',''),r['id'])):
        # Two recordings that day require an explicit choice; do not guess which run.
        if sum(r['date']==run['date'] for r in candidates)>1:continue
        latest=max([r['date'] for r in rows if not r.get('excluded')],default=None)
        earliest=next_day(max(e['start_date'],plus(latest,2) if latest else e['start_date']),e['plan']['weekdays'])
        if not earliest<=run['date']<=plus(earliest,7):continue
        forecast,_,_=schedule(e,rows,earliest,runs=runs)
        if not forecast:break
        if run['date']<forecast[0]['date']:continue
        rows.append(add_attempt(s,db,e,run,forecast[0]));break


def feedback(s,db,a):
    row=s.get(db,'endurance_attempt',a.get('id'));require(row and not row.get('excluded') and not row.get('skipped'),'Run not found')
    revision(row,a,'Run review')
    completion=a.get('completion',row.get('completion'));require(completion in (None,'completed','shortened'),'Choose completed or shortened')
    difficulty=a.get('difficulty',row.get('difficulty'));require(difficulty is None or type(difficulty) is int and 1<=difficulty<=4,'Choose a difficulty from 1 to 4')
    pain=a.get('pain',row.get('pain',False));continuous=a.get('continuous',row.get('continuous',False))
    require(type(pain) is bool and type(continuous) is bool,'Invalid run review')
    run=activities(s,db,s.current_day(db)).get(row['activity_id'])
    e=s.get(db,'endurance_enrollment',row['enrollment_id'])
    practice=bool(e['plan'].get('progression_policy'))
    if completion=='completed' and run and (practice or row.get('completion')!='completed'):
        target=row['prescription']
        require(run['moving_seconds']>=target['run_seconds']*.8 and run['distance_m']>=(target.get('distance_m') or 0)*(.98 if practice else .9),
                'Recorded run is shorter than this session. Choose Shortened or link the correct run.')
    row.update(completion=completion,difficulty=difficulty,pain=pain,continuous=continuous,revision=row['revision']+1,updated_at=time.time())
    s.put(db,'endurance_attempt',row['id'],row)
    if pain:e['paused']=True;e['pause_reason']='Pain reported'
    rows=attempts(s,db,e)
    if (state(s,db)['enrollment_id']==e['id'] and e['plan'].get('kind')=='goal' and e['plan'].get('training_stage')=='run_walk'
            and progress(e,rows)[0]>=len(e['plan']['workouts']) and not pain and continuous
            and row['workout_index']==len(e['plan']['workouts'])-1 and completion=='completed'
            and run and not reached(e,rows,activities(s,db,s.current_day(db)))):
        extend_distance(s,db,e,run['distance_m'])
    bump(s,db,e)
    reconcile(s,db)
    return row


def extend_distance(s,db,e,baseline):
    plan=copy.deepcopy(e['plan'])
    plan['workouts']+=distance_workouts(baseline,plan['target_distance_m'],plan['distance_units'])
    plan['training_stage']='distance';plan['revision']+=1
    plan['distance_stage_baseline_m']=baseline
    e['plan']=plan
    # Past attempts and the original calendar remain immutable.
    if s.get(db,'endurance_plan',e['plan_id']):s.put(db,'endurance_plan',e['plan_id'],plan)


def revise_progression(s,db,e,rows,cursor,a):
    plan=copy.deepcopy(e['plan']);old=plan.get('progression_policy')
    require(old and old.get('kind')=='repeat_then_build','Progression changes require a repeat-and-build program')
    require(cursor<len(plan['workouts']),'This program is complete')
    require(not any(not r.get('excluded') and not r.get('skipped') and r.get('completion') is None for r in rows),
            'Review the pending run before changing progression')
    require(any(k in a for k in ('distance_m','comfortable_runs','increase_m')),'Choose a progression change')
    stage=practice_stage(e,rows,cursor)
    policy=practice_settings({k:a.get(k,old.get(k)) for k in ('comfortable_runs','increase_m')})
    distance=number(a.get('distance_m',stage['distance_m']),'Next running distance',0)
    same=abs(distance-stage['distance_m'])<.001
    upcoming=practice_workouts(distance,plan['target_distance_m'],plan['distance_units'],policy)
    # New prescriptions get unique phases so old attempts cannot satisfy a changed dose.
    next_phase=max([w['phase'] for w in plan['workouts']]+[r['prescription'].get('phase',0) for r in rows])+1
    first_phase=stage['phase'] if same else next_phase
    if not same:next_phase+=1
    credited=stage['comfortable_runs'] if same else 0
    skip=min(credited,policy['comfortable_runs']-1)
    upcoming=upcoming[skip:]
    for w in upcoming:w['phase']=first_phase if w['phase']==1 else next_phase+w['phase']-2
    rules=[r for r in old.get('rules',[{'from_index':0,'comfortable_runs':old['comfortable_runs']}]) if r['from_index']<cursor]
    rules.append({'from_index':cursor,'comfortable_runs':policy['comfortable_runs']})
    policy['rules']=rules
    plan.update(workouts=plan['workouts'][:cursor]+upcoming,progression_policy=policy,revision=plan['revision']+1)
    e['plan']=plan
    e['moves']={k:v for k,v in e.get('moves',{}).items() if int(k)<cursor}
    s.put(db,'endurance_plan',plan['id'],plan)


def adjust(s,db,a):
    e=enrollment(s,db);require(e,'Choose an active plan');revision(e,a,'Schedule')
    require(a.get('enrollment_id')==e['id'],'Active plan changed; refresh first')
    mode=a.get('mode');today=s.current_day(db);rows=attempts(s,db,e)
    runs=activities(s,db,today)
    forecast,cursor,_=schedule(e,rows,today,runs=runs)
    if mode in ('pause','resume'):
        e['paused']=mode=='pause';e['pause_reason']='Paused' if e['paused'] else None
    elif mode=='coaching':
        require(type(a.get('enabled')) is bool,'Choose automatic adjustments on or off')
        e['auto_adjust']=a['enabled']
        from cardio_coach import KIND
        job=s.get(db,KIND,'current')
        if job and not e['auto_adjust']:
            job.update(status='disabled',token=str(uuid.uuid4()),lease_until=0)
            s.put(db,KIND,'current',job)
    elif mode=='progression':
        require(not reached(e,rows,runs),'This running goal is already reached')
        revise_progression(s,db,e,rows,cursor,a)
    elif mode=='pace':
        intensity=a.get('intensity','easy');require(intensity in ('easy','steady','hard'),'Choose a running effort')
        targets=e.setdefault('pace_targets',{})
        if 'seconds_per_m' in a:
            require('target_seconds' not in a and 'distance_m' not in a,'Use pace or a distance and target time')
            pace=a['seconds_per_m']
        else:
            seconds=number(a.get('target_seconds'),'Target running time',0)
            distance=number(a.get('distance_m'),'Target running distance',0)
            require(seconds>0 and distance>0,'Enter a target time and distance')
            pace=seconds/distance
        if pace is None:targets.pop(intensity,None)
        else:
            pace=number(pace,'Target running pace',0)
            require(180<=pace*1609.344<=1800,'Choose a pace between 3 and 30 minutes per mile')
            targets[intensity]={'seconds_per_m':pace,'fast_seconds_per_m':pace,'slow_seconds_per_m':pace,'source':'plan'}
    elif mode=='baseline':
        require(e['plan'].get('kind')=='goal' and e['plan'].get('training_stage')=='run_walk'
                and cursor>=len(e['plan']['workouts']) and not reached(e,rows,runs),'A current distance is not needed')
        extend_distance(s,db,e,number(a.get('distance_m'),'Comfortable continuous distance',0))
    elif mode=='move':
        index=a.get('workout_index');require(type(index) is int and cursor<=index<len(e['plan']['workouts']),'Choose an upcoming run')
        day=checked_date(a.get('date'));require(today<=day<=plus(today,365),'Choose today or a future date')
        previous=[r['date'] for r in rows if not r.get('excluded')]+[r['date'] for r in forecast if r['workout_index']<index]
        require(not previous or day>=plus(max(previous),2),'Leave a rest day after the preceding run')
        e['moves']={k:v for k,v in e.get('moves',{}).items() if int(k)<index};e['moves'][str(index)]=day
    elif mode=='skip':
        require(forecast,'No upcoming run')
        scheduled=forecast[0]
        row={'id':str(uuid.uuid4()),'enrollment_id':e['id'],'date':max(today,scheduled['date']),
             'scheduled_date':scheduled['date'],'workout_index':cursor,'prescription':scheduled['prescription'],'skipped':True,'revision':1}
        s.put(db,'endurance_attempt',row['id'],row)
        e.get('moves',{}).pop(str(cursor),None)
    elif mode=='match':
        rows=[r for r in rows if not r.get('excluded')]
        require(not any(not r.get('skipped') and r.get('completion') is None for r in rows),'Review the linked run first')
        run=activities(s,db,today).get(a.get('activity_id'));require(run,'Run unavailable')
        require(run['date']>=e['start_date'],'This run predates the plan')
        require(not any(r.get('activity_id')==run['id'] and not r.get('excluded') for r in s.all(db,'endurance_attempt')),'Run is already linked')
        require(not rows or run['date']>=max(r['date'] for r in rows if not r.get('excluded')),'Link runs in date order')
        planned,_,_=schedule(e,rows,run['date'],runs=runs);require(planned,'No remaining session')
        require(not rows or run['date']>=plus(max(r['date'] for r in rows if not r.get('excluded')),2),'Leave a rest day between planned runs')
        return add_attempt(s,db,e,run,planned[0])
    elif mode=='unlink':
        row=s.get(db,'endurance_attempt',a.get('attempt_id'));require(row and row['enrollment_id']==e['id'],'Run not found')
        row['excluded']=True;row['revision']+=1;s.put(db,'endurance_attempt',row['id'],row)
        e['ignored']=list(set(e.get('ignored',[])+[row.get('activity_id')]))
    else:require(False,'Unknown schedule action')
    bump(s,db,e);return e


def run_save(s,db,a):
    day=checked_date(a.get('date',s.current_day(db)));require(day<=s.current_day(db),'A completed run cannot be in the future')
    seconds=number(a.get('moving_seconds'),'Run time',0);distance=number(a.get('distance_m'),'Distance',0)
    require(0<seconds<=86400 and 0<distance<=200000,'Enter the actual run time and distance')
    ident=a.get('id') or 'manual:'+str(uuid.uuid4());require(isinstance(ident,str) and ident.startswith('manual:') and len(ident)<=150,'Invalid manual run')
    require(not s.get(db,'endurance_activity',ident),'Run already exists')
    name=a.get('name') or 'Run';require(isinstance(name,str) and len(name)<=120,'Use a shorter run name')
    row={'id':ident,'source':'manual','name':name,'date':day,'started_at':day+'T12:00:00',
         'distance_m':distance,'moving_seconds':seconds,'elapsed_seconds':seconds,'elevation_m':None,'average_heartrate':None}
    s.put(db,'endurance_activity',ident,row)
    if a.get('continuous') or a.get('intensity'):
        run_review(s,db,{**a,'id':ident,'expected_revision':0})
    reconcile(s,db);return row


def run_review(s,db,a):
    ident=a.get('id');require(ident in activities(s,db,s.current_day(db)),'Run unavailable')
    old=s.get(db,'endurance_run_review',ident) or {'revision':0}
    revision(old,a,'Run feedback')
    continuous=a.get('continuous',False);pain=a.get('pain',False)
    intensity=a.get('intensity');difficulty=a.get('difficulty')
    require(type(continuous) is bool and type(pain) is bool,'Invalid run feedback')
    require(intensity in (None,'easy','steady','hard'),'Choose easy, steady or hard')
    require(difficulty is None or type(difficulty) is int and 1<=difficulty<=4,'Choose a difficulty from 1 to 4')
    row={'id':ident,'continuous':continuous,'intensity':intensity,'difficulty':difficulty,
         'pain':pain,'revision':old['revision']+1,'updated_at':time.time()}
    s.put(db,'endurance_run_review',ident,row);return row


def milestones(e,rows,runs,forecast):
    out=[]
    for goal in e['plan']['goals']:
        metric=goal['metric'];measurements=[]
        for row in rows:
            if row.get('excluded') or row.get('completion')!='completed':continue
            value=row['prescription'].get(metric,0)
            run=runs.get(row.get('activity_id'))
            if e['plan'].get('kind')=='goal':
                if row.get('pain') or not row.get('continuous') or not run:continue
                value=run['moving_seconds'] if metric=='continuous_seconds' else run['distance_m']
            if row.get('continuous') and run:value=max(value,run['moving_seconds'] if metric=='continuous_seconds' else run['distance_m'])
            measurements.append((value,row['date']))
        achieved=[day for value,day in measurements if value>=goal['target']]
        target=lambda schedule:next((r['date'] for r in schedule if r['prescription'].get(metric,0)>=goal['target']),None)
        out.append({**goal,'best':max((v for v,_ in measurements),default=0),'achieved_date':min(achieved) if achieved else None,
                    'original_date':target(e['original_schedule']),'projected_date':None if e.get('paused') else target(forecast)})
    return out


def analytics(runs,today):
    weeks=[];monday=plus(today,-((date.fromisoformat(today).weekday()+1)%7))
    for offset in range(7,-1,-1):
        start=plus(monday,-7*offset);end=plus(start,6);selected=[r for r in runs.values() if start<=r['date']<=end]
        weeks.append({'date':start,'distance_m':sum(r['distance_m'] for r in selected),
                      'seconds':sum(r['moving_seconds'] for r in selected),'runs':len(selected)})
    return {'weeks':weeks,'total_runs':len(runs)}


def overview(s,db,a=None):
    today=s.current_day(db);runs=activities(s,db,today);e=enrollment(s,db)
    profiles=paces(s,db,today)
    reviews={r['id']:r for r in s.all(db,'endurance_run_review') if r['id'] in runs}
    result={'plans':s.all(db,'endurance_plan'),'state':state(s,db),'active':None,
            'beginner_available':beginner_available(s,db),
            'activities':sorted(runs.values(),key=lambda r:(r['date'],r['id']),reverse=True)[:100],'analytics':analytics(runs,today),
            'pace_profiles':profiles,'run_reviews':reviews,
            'starting_suggestion':starting_suggestion(runs,reviews,s.all(db,'endurance_attempt'),today)}
    if not e:return result
    coach=s.get(db,'endurance_coach_state','current',{})
    reports=[r for r in s.all(db,'endurance_coach_review') if r['enrollment_id']==e['id']]
    latest=max(reports,key=lambda r:r['at'],default=None)
    result['coaching']={'enabled':e.get('auto_adjust',True),
                        'status':coach.get('status','idle') if coach.get('enrollment_id')==e['id'] else 'idle',
                        'latest':{k:latest[k] for k in ('id','at','message','changed')} if latest else None}
    rows=attempts(s,db,e);forecast,cursor,reasons=schedule(e,rows,today,runs=runs)
    apply_paces(forecast,profiles,e.get('pace_targets'))
    active={k:v for k,v in e.items() if k not in ('original_plan','ignored')}
    active.update(schedule=forecast,cursor=cursor,adjustments=reasons[-12:],complete=cursor>=len(e['plan']['workouts']),
                  attempts=[{**r,'activity':runs.get(r.get('activity_id'))} for r in rows if not r.get('excluded')],
                  milestones=milestones(e,rows,runs,forecast))
    active['progression']=practice_stage(e,rows,cursor)
    active['goal_reached']=reached(e,rows,runs)
    active['needs_distance']=bool(e['plan'].get('kind')=='goal' and e['plan'].get('training_stage')=='run_walk'
                                  and active['complete'] and not active['goal_reached'])
    result['active']=active
    latest=s.do_daily(db,{'date':today}) or {}
    result['recovery']={'energy':latest.get('energy'),'sleep_hours':latest.get('sleep_hours')}
    return result


def preview(s,db,a):
    require(isinstance(a.get('plan'),dict),'Choose a running goal')
    plan=make_plan(a['plan']);today=s.current_day(db)
    start=checked_date(a.get('start_date',today))
    require(today<=start<=plus(today,365),'Choose a start date within the next year')
    e={'id':'preview','plan':plan,'start_date':start,'start_index':0}
    rows=apply_paces(schedule(e,[],start)[0],paces(s,db,today))
    return {'plan':plan,'first_run':rows[0],'milestones':plan['goals']}
