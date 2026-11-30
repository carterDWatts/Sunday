"""Goal-led running: an explicit starting point, then adaptable stages."""
import math
from datetime import date, timedelta
from grocery import number, require

MILE = 1609.344
DISTANCES = {'mile': ('1 mile', MILE), 'two_miles': ('2 miles', 2*MILE),
             '5k': ('5K', 5000), '10k': ('10K', 10000),
             'half': ('Half marathon', 21097.5), 'marathon': ('Marathon', 42195)}


def distance_workouts(baseline, target, units):
    """Practical rounded targets; a Sunday heuristic, not an NHS distance plan."""
    from endurance_plans import timed
    unit = MILE if units == 'imperial' else 1000
    require(unit*.1 <= baseline <= 200000, 'Enter a current distance, or choose Run/walk')
    rows = []; block = 0
    def rounded(value):
        step = unit*(.25 if value >= unit*2.5 else .1)
        return max(unit*.1, math.floor(value/step + 1e-8)*step)
    long = min(target, rounded(baseline))
    while True:
        block += 1
        cutback = block % 4 == 0 and long < target
        distance = rounded(long*.8) if cutback else long
        for value in (min(distance, rounded(distance*.65)),)*2 + (distance,):
            row = timed([60], 'Easy run'); row['steps'][1] = {'kind':'run','distance_m':round(value,6)}
            row['phase'] = block; rows.append(row)
        if long >= target: return rows
        if not cutback:
            step = unit*(.25 if long >= unit*2.5 else .1)
            increase = max(step, math.floor(min(MILE*.5,long*.08)/step)*step)
            long = min(target, rounded(long + increase))
        require(len(rows)<420, 'Choose a nearer running goal first')


def practice_workouts(start, target, units):
    """Repeat short easy runs before building; these steps are product defaults."""
    from endurance_plans import timed
    unit = MILE if units == 'imperial' else 1000
    require(unit*.1 <= start <= target <= 10000, 'Repeat-and-build supports a starting run at or below a goal up to 10K')
    rows=[]; distance=start; phase=0
    while True:
        phase+=1
        for _ in range(3):
            row=timed([60], 'Easy run')
            row['steps'][1]={'kind':'run','distance_m':round(distance,6)}
            row['phase']=phase; rows.append(row)
        if distance>=target:return rows
        # No automatic pace increase. A full phase is repeated until ready.
        step=unit*(.25 if distance>=unit*2.5 else .1)
        distance=min(target,round(distance+step,6))
        require(len(rows)<450, 'Choose a nearer running goal first')


def build_goal(args):
    from endurance_plans import foundation
    goal_type = args.get('goal_type','5k')
    require(goal_type in (*DISTANCES,'distance'), 'Choose a running distance')
    units = args.get('distance_units','imperial'); require(units in ('imperial','metric'), 'Choose valid distance units')
    if goal_type == 'distance':
        target = number(args.get('target_distance_m'), 'Goal distance', 0)
        require(0 < target <= 42195, 'Choose a distance up to a marathon')
        name = f'{target/(MILE if units=="imperial" else 1000):g} {"mi" if units=="imperial" else "km"}'
    else: name,target = DISTANCES[goal_type]
    point = args.get('starting_point'); require(isinstance(point,dict), 'Choose your starting point')
    mode = point.get('mode'); require(mode in ('new','run_walk','time','distance','practice'), 'Choose your starting point')
    clean = {'mode':mode}
    if mode in ('distance','practice'):
        baseline = number(point.get('distance_m'), 'Comfortable continuous distance', 0)
        rows = (practice_workouts if mode=='practice' else distance_workouts)(baseline,target,units)
        clean['distance_m']=baseline;stage='distance'
    else:
        seconds = 0 if mode=='new' else number(point.get('seconds'),'Comfortable running time',0)
        require(mode=='new' or 0<seconds<=14400, 'Enter your comfortable running time')
        # Conservative entry checkpoints. These are application placement rules.
        checkpoints = [(1800,24),(1500,18),(1200,14),(600,9),(300,6),(120,3),(0,0)]
        index = next(index for minimum,index in checkpoints if seconds>=minimum)
        if mode=='run_walk':index=min(index,12)
        rows=foundation()[index:];clean['seconds']=seconds;stage='run_walk'
    goals=[{'metric':'continuous_distance_m','target':m,'title':n}
           for n,m in DISTANCES.values() if m<=target]
    if not goals or abs(goals[-1]['target']-target)>.01:
        goals.append({'metric':'continuous_distance_m','target':target,'title':name})
    return {**({'progression_policy':{'kind':'repeat_then_build','comfortable_runs':3}} if mode=='practice' else {}),
            'goal_type':goal_type,'target_distance_m':target,'distance_units':units,
            'starting_point':clean,'training_stage':stage,'name':name,'workouts':rows,'goals':goals}


def starting_suggestion(runs, reviews, attempts, today):
    """Suggest a recent observed distance for confirmation; never infer continuity."""
    cutoff=(date.fromisoformat(today)-timedelta(days=28)).isoformat()
    linked={r['activity_id']:r for r in attempts if r.get('activity_id') and not r.get('excluded') and not r.get('skipped')}
    candidates=[]
    for run in runs.values():
        if not cutoff<=run['date']<=today or run.get('distance_m',0)<=0:continue
        attempt=linked.get(run['id']); review=attempt or reviews.get(run['id'],{})
        if attempt and attempt.get('completion')!='completed':continue
        newer=reviews.get(run['id'],{})
        if newer.get('updated_at',0)>review.get('updated_at',0):review=newer
        if review.get('pain') or review.get('difficulty') in (1,2):continue
        confirmed=bool(review.get('continuous'))
        candidates.append((confirmed,run['date'],run['id'],run))
    if not candidates:return None
    confirmed,_,_,run=max(candidates,key=lambda row:row[:3])
    return {'activity_id':run['id'],'date':run['date'],'distance_m':run['distance_m'],
            'moving_seconds':run['moving_seconds'],'confirmed_run_only':confirmed}


def reached(e, rows, runs):
    if e['plan'].get('kind')!='goal':return None
    target=e['plan']['target_distance_m']
    return next((r['date'] for r in rows if not r.get('excluded') and r.get('completion')=='completed'
                 and r.get('continuous') and not r.get('pain')
                 and runs.get(r.get('activity_id'),{}).get('distance_m',0)>=target),None)
