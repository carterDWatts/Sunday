"""One explicit choice of workout paths inside a flexible sequence.

Only starting a branch workout selects a path. Its first completed workout locks
that choice for the round; discarding the first workout restores the choice.
"""
from copy import deepcopy


def choice(program):
    return next((step for step in program['steps'] if 'paths' in step), None)


def all_steps(program):
    return [row for step in program['steps'] for row in ([step] if 'paths' not in step else [r for path in step['paths'] for r in path['steps']])]


def selected(program, current, day):
    from programs import period_number
    if not choice(program): return None
    if program.get('reset_days') and current.get('reset_period', 0) != period_number(program, current, day): return None
    return current.get('path_id')


def steps(program, path_id=None):
    rows=[]
    for step in program['steps']:
        if 'paths' not in step: rows.append(step)
        else:
            path=next((p for p in step['paths'] if p['id']==path_id), None)
            rows.extend(path['steps'] if path else [{'routine_id':None, 'paths':step['paths']}])
    return rows


def lengths(program):
    branch=choice(program)
    if not branch:return (len(program['steps']),)*2
    counts=[len(program['steps'])-1+len(p['steps']) for p in branch['paths']]
    return min(counts),max(counts)


def validate(s, db, raw, mode):
    from grocery import require
    clean=[];branches=0
    for row in raw:
        require(isinstance(row,dict),'Choose a workout or rest day')
        if 'paths' in row:
            branches+=1
            require(mode=='flexible' and branches==1,'Use one path choice in a flexible sequence')
            paths=row['paths'];require(isinstance(paths,list) and 2<=len(paths)<=5,'Add 2–5 paths')
            result=[];ids=set()
            for path in paths:
                require(isinstance(path,dict),'Invalid path')
                pid=path.get('id');name=path.get('name')
                require(isinstance(pid,str) and 0<len(pid)<=100 and pid not in ids,'Give each path a unique ID')
                require(isinstance(name,str) and 0<len(name.strip())<=80,'Name each path')
                children=path.get('steps');require(isinstance(children,list) and 1<=len(children)<=30,'Add 1–30 workouts per path')
                require(all(isinstance(r,dict) and 'paths' not in r for r in children),'Paths cannot contain another choice')
                ids.add(pid);result.append({'id':pid,'name':name.strip(),'steps':validate(s,db,children,'flexible')})
            clean.append({'paths':result})
        else:
            rid=row.get('routine_id')
            require(rid is None or (isinstance(rid,str) and s.get(db,'routine',rid)), 'Workout template not found')
            require(mode!='flexible' or rid is not None,'Flexible rest days are chosen as you go. Add only workouts to the sequence.')
            clean.append({'routine_id':rid})
    require(len(all_steps({'steps':clean}))<=60,'Keep the program within 60 workout slots across all paths')
    return clean


def reset_state(program,current,day):
    from programs import period_number
    if program.get('reset_days') and current.get('reset_period',0)!=period_number(program,current,day):
        current.update(cursor=0,path_id=None,path_locked=False,sequence_round=0,reset_period=period_number(program,current,day))


def context(s,db,program,current,routine_id,path_id=None,commit=False):
    from programs import period_number
    from grocery import require
    day=s.current_day(db)
    if day<current['start_date']:return None
    current=deepcopy(current);reset_state(program,current,day)
    current_steps=steps(program,current.get('path_id'));index=current['cursor']
    if index>=len(current_steps):return None
    row=current_steps[index];new_choice=False
    if 'paths' in row:
        candidates=[p for p in row['paths'] if p['steps'][0]['routine_id']==routine_id and (path_id is None or p['id']==path_id)]
        if len(candidates)!=1:
            require(path_id is None,'That path is no longer next. Refresh your program.')
            return None
        current['path_id']=candidates[0]['id'];current['path_locked']=False;new_choice=True
        current_steps=steps(program,current['path_id'])
    elif row['routine_id']!=routine_id:
        require(path_id is None,'That path is no longer next. Refresh your program.')
        return None
    elif path_id is not None:
        require(path_id==current.get('path_id'),'A different path is already selected')
    if commit and new_choice:
        current['revision']+=1;s.put(db,'program_state','current',current)
    return {'program_id':program['id'],'activation_id':current['activation_id'],
            'progress_epoch':current.get('progress_epoch',current['activation_id']),
            'cursor':index,'index':index,'period':period_number(program,current,day),
            'scheduled_day':day,'path_id':current.get('path_id'),'sequence_round':current.get('sequence_round',0),
            'path_started':new_choice}


def discard(s,db,workout):
    from programs import state,period_number
    ctx=workout.get('program_context') or {};current=state(s,db)
    program=s.get(db,'training_program',current.get('program_id'))
    if not program or not choice(program) or not ctx.get('path_started'):return
    if (ctx.get('activation_id')==current.get('activation_id') and ctx.get('period')==period_number(program,current,s.current_day(db))
        and ctx.get('sequence_round',0)==current.get('sequence_round',0) and not current.get('path_locked') and ctx.get('path_id')==current.get('path_id')):
        current.update(path_id=None,revision=current['revision']+1);s.put(db,'program_state','current',current)


def advance(s,db,program,current,workout,ctx):
    from programs import period_number
    day=s.current_day(db);reset_state(program,current,day)
    if ctx.get('period')!=period_number(program,current,day) or ctx.get('sequence_round',0)!=current.get('sequence_round',0) or ctx['cursor']!=current['cursor']:return
    if workout['date']<current['start_date'] or workout['date']>day or period_number(program,current,workout['date'])!=ctx['period']:return
    if ctx.get('path_id')!=current.get('path_id'):return
    rows=steps(program,current.get('path_id'));cursor=ctx['cursor']+1
    initial=current.get('initial_completed_indices',[]) if current.get('initial_period')==ctx['period'] else []
    while cursor<len(rows) and cursor in initial:cursor+=1
    current.update(cursor=cursor,path_locked=bool(current.get('path_id')),rest_date=None,revision=current['revision']+1)
    if cursor>=len(rows) and not program.get('reset_days'):
        current.update(cursor=0,path_id=None,path_locked=False,sequence_round=current.get('sequence_round',0)+1)
    s.put(db,'program_state','current',current)


def offline_context(s,db,program,current,w):
    """Do not attach stale offline work to a different path or reset period."""
    from programs import period_number
    ctx=w['program_context'];day=w['date'];index=ctx.get('index');path_id=ctx.get('path_id')
    rows=steps(program,path_id)
    if type(index)is not int or not 0<=index<len(rows) or rows[index].get('routine_id')!=ctx.get('scheduled_routine_id',w.get('routine_id')):return None
    if ctx.get('cursor')!=index or type(ctx.get('sequence_round'))is not int:return None
    if path_id and not any(p['id']==path_id for p in choice(program)['paths']):return None
    # Old periods can remain in history, but never select the current period's path.
    if ctx['period']==period_number(program,current,s.current_day(db)):
        probe=deepcopy(current);reset_state(program,probe,s.current_day(db))
        if ctx['sequence_round']!=probe.get('sequence_round',0) or index!=probe['cursor']:return None
        if probe.get('path_id') and probe['path_id']!=path_id:return None
        pending=steps(program,probe.get('path_id'))
        if not probe.get('path_id') and path_id:
            if index>=len(pending) or 'paths' not in pending[index]:return None
            probe.update(path_id=path_id,path_locked=False,revision=probe['revision']+1)
            s.put(db,'program_state','current',probe)
            ctx={**ctx,'path_started':True}
    return ctx
