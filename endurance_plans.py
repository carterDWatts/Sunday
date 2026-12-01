"""Explicit prescriptions; calendar position never proves physical readiness."""
import copy
from grocery import require, number


def timed(blocks, name=None, intensity='easy'):
    steps=[{'kind':'walk','seconds':300}]
    steps += [{'kind':'run' if i%2==0 else 'walk','seconds':seconds} for i,seconds in enumerate(blocks)]
    steps += [{'kind':'walk','seconds':300}]
    longest=max(blocks[::2]);minutes=longest/60
    return {'name':name or (f'{minutes:g} min run' if len(blocks)==1 else 'Run / walk'),
            'intensity':intensity,'steps':steps}


def foundation():
    # NHS C25K's nine-week structure. Thirty minutes is not assumed to equal 5 km.
    weeks=[[[60,90]*7+[60]]*3, [[90,120]*5+[90]]*3,
           [[90,90,180,180,90,90,180]]*3, [[180,90,300,150,180,90,300]]*3,
           [[300,180,300,180,300],[480,300,480],[1200]],
           [[300,180,480,180,300],[600,180,600],[1500]],
           [[1500]]*3, [[1680]]*3, [[1800]]*3]
    return [dict(timed(blocks),phase=week+1) for week,rows in enumerate(weeks) for blocks in rows]


def distance_plan(baseline, target):
    require(1000<=baseline<=target<=21100,'Choose a current continuous distance between 1 km and the goal')
    rows=[];long=baseline;week=0
    while True:
        week+=1
        # A configurable application progression, not a validated injury threshold.
        cutback=week%4==0 and long<target
        distance=round(long*.8) if cutback else long
        for value in (round(distance*.65),round(distance*.65),distance):
            rows.append({'name':'Easy run','phase':week,'intensity':'easy','steps':[
                {'kind':'walk','seconds':300},{'kind':'run','distance_m':value},{'kind':'walk','seconds':300}]})
        if long>=target:break
        if not cutback:long=min(target,round(long+max(100,min(500,long*.08))))
        require(len(rows)<180,'Choose a closer goal or start with Run 30 minutes')
    return rows


def clean_workouts(rows,limit=180):
    require(isinstance(rows,list) and 1<=len(rows)<=limit,f'Use 1–{limit} planned runs')
    result=[]
    for row in rows:
        require(isinstance(row,dict),'Invalid run')
        name=row.get('name','Run');require(isinstance(name,str) and 0<len(name.strip())<=120,'Name each run')
        intensity=row.get('intensity','easy');require(intensity in ('easy','steady','hard'),'Choose easy, steady or hard')
        steps=row.get('steps');require(isinstance(steps,list) and 1<=len(steps)<=80,'Add run or walk intervals')
        clean=[]
        for step in steps:
            require(isinstance(step,dict) and step.get('kind') in ('run','walk'),'Choose run or walk')
            keys=[key for key in ('seconds','distance_m') if step.get(key) is not None]
            require(len(keys)==1,'Each interval needs time or distance')
            key=keys[0];value=number(step[key],key,0)
            require(0<value<= (7200 if key=='seconds' else 42195),'Invalid interval target')
            clean.append({'kind':step['kind'],key:value})
        require(any(s['kind']=='run' for s in clean),'Add a running interval')
        require(sum(s.get('seconds',0) for s in clean)<=14400 and sum(s.get('distance_m',0) for s in clean)<=50000,'Run exceeds supported session length')
        result.append({'name':name.strip(),'intensity':intensity,'phase':len(result)//3+1,'steps':clean})
    return result


def prescription(row):
    result=copy.deepcopy(row)
    result['duration_seconds']=sum(s.get('seconds',0) for s in row['steps']) if all('seconds' in s for s in row['steps']) else None
    result['run_seconds']=sum(s.get('seconds',0) for s in row['steps'] if s['kind']=='run')
    result['distance_m']=sum(s.get('distance_m',0) for s in row['steps'] if s['kind']=='run') or None
    result['continuous_seconds']=max([s.get('seconds',0) for s in row['steps'] if s['kind']=='run'],default=0)
    result['continuous_distance_m']=max([s.get('distance_m',0) for s in row['steps'] if s['kind']=='run'],default=0)
    return result


def make_plan(args, old=None):
    old=old or {};kind=args.get('kind',old.get('kind','foundation'))
    require('progression' not in args or kind=='goal','Repetition settings require a practice goal')
    require(not old or 'progression' not in args,'Use endurance_adjust mode:progression to update upcoming progression')
    require(kind in ('foundation','5k','10k','custom','goal'),'Choose a running plan')
    if old:require(kind==old['kind'],'Create a new plan to change its goal')
    extra={}
    if kind=='goal':
        from endurance_goals import build_goal
        if old:
            for key in ('goal_type','target_distance_m','starting_point','distance_units'):
                require(key not in args or args[key]==old[key],'Use Change goal to update your goal or starting point')
            extra={k:old[k] for k in ('goal_type','target_distance_m','starting_point','distance_units','training_stage')}
            if 'progression_policy' in old:extra['progression_policy']=copy.deepcopy(old['progression_policy'])
            if 'distance_stage_baseline_m' in old:extra['distance_stage_baseline_m']=old['distance_stage_baseline_m']
        else:
            generated=build_goal(args)
            extra={k:generated[k] for k in ('goal_type','target_distance_m','starting_point','distance_units','training_stage')}
    if kind=='goal' and not old and 'progression_policy' in generated:extra['progression_policy']=generated['progression_policy']
    if 'workouts' in args and extra.get('progression_policy'):require(False,'Create a custom program to change repeat-and-build sessions')
    if 'workouts' in args:
        workouts=clean_workouts(args['workouts'],450 if kind=='goal' else 180)
        if old:
            for row,previous in zip(workouts,old['workouts']):row['phase']=previous['phase']
    elif old:workouts=old['workouts']
    elif kind=='goal':workouts=generated['workouts']
    elif kind=='foundation':workouts=foundation()
    elif kind in ('5k','10k'):workouts=distance_plan(number(args.get('baseline_m'),'Current continuous distance'),5000 if kind=='5k' else 10000)
    else:require(False,'Add the custom plan workouts')
    names={'foundation':'Run 30 minutes','5k':'Run a 5K','10k':'Run a 10K','custom':'Running plan'}
    if kind=='goal':names['goal']=old.get('name') or generated['name']
    name=args.get('name',old.get('name')) or names[kind]
    require(isinstance(name,str) and 0<len(name.strip())<=120,'Use a plan name under 120 characters')
    days=args.get('weekdays',old.get('weekdays',[0,2,4]))
    require(isinstance(days,list) and 2<=len(days)<=3 and all(type(d) is int and 0<=d<=6 for d in days) and len(set(days))==len(days),'Choose two or three run days')
    days=sorted(days)
    require(all((days[(i+1)%len(days)]-day)%7>=2 for i,day in enumerate(days)),'Leave a rest day between runs')
    goals=args.get('goals',old.get('goals'))
    if goals is None and kind=='custom':require(False,'Add a milestone')
    if goals is None and kind=='goal':goals=generated['goals']
    if goals is None:
        goals=([{'metric':'continuous_seconds','target':v,'title':f'Run {v//60} minutes'} for v in (600,1200,1800)]
               if kind=='foundation' else [{'metric':'continuous_distance_m','target':5000 if kind=='5k' else 10000,'title':names[kind]}])
    require(isinstance(goals,list) and 1<=len(goals)<=12,'Choose 1–12 milestones')
    clean=[]
    for goal in goals:
        require(isinstance(goal,dict),'Invalid milestone')
        metric=goal.get('metric');require(metric in ('continuous_seconds','continuous_distance_m'),'Choose a time or distance milestone')
        value=number(goal.get('target'),'Milestone',0);require(0<value<= (14400 if metric=='continuous_seconds' else 50000),'Invalid milestone')
        title=goal.get('title');require(isinstance(title,str) and 0<len(title.strip())<=100,'Name the milestone')
        clean.append({'metric':metric,'target':value,'title':title.strip()})
    return {**extra,'kind':kind,'name':name.strip(),'weekdays':days,'workouts':copy.deepcopy(workouts),
            'goals':clean,'baseline_m':args.get('baseline_m',old.get('baseline_m'))}
