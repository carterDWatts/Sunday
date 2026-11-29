"""A small working-set breakdown, scoped to the program's actual cycle."""
from collections import Counter
from datetime import date, timedelta

MUSCLES = {
 'Chest': ['Pectoralis major'],
 'Back': ['Erector spinae','Latissimus dorsi','Middle trapezius','Rhomboids','Upper trapezius'],
 'Shoulders': ['Anterior deltoid','Lateral deltoid','Posterior deltoid','Shoulder external rotators'],
 'Arms': ['Biceps brachii','Brachialis','Brachioradialis','Triceps brachii','Wrist extensors','Wrist flexors'],
 'Core': ['Internal and external obliques','Quadratus lumborum','Rectus abdominis','Transversus abdominis'],
 'Legs': ['Gastrocnemius','Hamstrings','Hip adductors','Hip flexors','Quadriceps','Soleus'],
 'Glutes': ['Gluteus maximus','Gluteus medius','Gluteus minimus'],
}

def overview(s, db, programs, current):
 from movements import listing
 from programs import period_number, flexible_cursor
 from program_paths import choice, selected, steps as path_steps
 movements=listing(s,db,{})
 ids={m['id']:m for m in movements}
 names={name.strip().casefold():m for m in movements for name in [m['name'],*m.get('aliases',[])]}
 routines={r['id']:r for r in s.all(db,'routine')}
 events={e['id']:e for e in s.all(db,'program_completion')}
 runs=s.all(db,'training_run')
 run_by_id={r['id']:r for r in runs}
 today=date.fromisoformat(s.current_day(db))
 def signature(rows):
  # Resolve imported exercise names through the same catalogue as the totals.
  return frozenset((ids.get(r.get('movement_id')) or names.get(r['exercise'].strip().casefold()) or {}).get('id',r['exercise'].strip().casefold()) for r in rows)
 def count(rows):
  result=Counter()
  for r in rows:
   if r.get('set_type')=='warmup' or r.get('tracking_type')=='distance_duration':continue
   movement=ids.get(r.get('movement_id')) or names.get(r['exercise'].strip().casefold())
   parts={name for name,muscles in MUSCLES.items() if movement and set(muscles)&set(movement.get('primary_muscles',[]))}
   if not parts and movement:
    parts={p.title() for p in movement.get('body_parts',[]) if p not in ('hips','full_body')}
   for part in parts or {'Other'}:result[part]+=1
  return result
 result={}
 for p in programs:
  active=p['id']==current.get('program_id')
  path_id=selected(p,current,today.isoformat()) if active else None
  steps=path_steps(p,path_id)
  variants=[count([row for step in path_steps(p,path['id']) for row in routines.get(step['routine_id'],{}).get('sets',[])]) for path in choice(p)['paths']] if choice(p) and not path_id else []
  planned=count([row for step in steps for row in routines.get(step['routine_id'],{}).get('sets',[])])
  if variants:planned=Counter({name:max(v[name] for v in variants) for name in set().union(*variants)})
  done=Counter();active=p['id']==current.get('program_id');start=end=None;unlogged=0
  if active:
   activation=date.fromisoformat(current['start_date'])
   if p['mode']=='weekly':start=today-timedelta(days=today.weekday());end=start+timedelta(days=7)
   elif p['mode']=='cycle':
    length=len(steps);offset=((today-activation).days+current['start_index'])%length
    start=today-timedelta(days=offset);end=start+timedelta(days=length)
   elif p.get('reset_days'):
    start=date.fromisoformat(current.get('reset_anchor_date',current['start_date']))+timedelta(days=period_number(p,current,today.isoformat())*p['reset_days']);end=start+timedelta(days=p['reset_days'])
   else:start=activation
   counted=set();counted_indices=set()
   for run in runs:
    ctx=run.get('program_context') or events.get(run['id']) or {}
    if ctx.get('program_id')!=p['id']:continue
    if ctx.get('progress_epoch',ctx.get('activation_id'))!=current.get('progress_epoch',current['activation_id']):continue
    logged=s.do_workouts(db,{'session_id':run['id']})
    logged_day=logged['day'] if logged else run['date']
    if logged_day<max(start,activation).isoformat() or logged_day>today.isoformat() or (end and logged_day>=end.isoformat()):continue
    if p['mode']=='flexible' and not p.get('reset_days'):
     cursor=flexible_cursor(p,current,today.isoformat())
     # At the end of a sequence show the completed round until the next is started.
     round_index=max(0,(cursor-1)//len(steps))
     if choice(p):
      expected_round=current.get('sequence_round',0)-(1 if current['cursor']==0 and current.get('sequence_round',0)>0 else 0)
      if ctx.get('sequence_round',0)!=expected_round:continue
     elif ctx.get('cursor',0)//len(steps)!=round_index:continue
    # The workout log is authoritative, including later corrections made in chat.
    done.update(count(logged['sets'] if logged else run['sets']))
    counted.add(run['id']);counted_indices.add(ctx.get('index'))
   initial=current.get('initial_completed_indices',[]) if p['mode']=='flexible' and p.get('reset_days') and current.get('initial_period')==period_number(p,current,today.isoformat()) else []
   pending=[i for i in initial if i not in counted_indices]
   if pending:
    # Joining mid-cycle can include real workouts imported before activation.
    # Match only explicitly completed steps, never synthesize template sets.
    signatures={rid:signature(routines.get(rid,{}).get('sets',[])) for rid in {step['routine_id'] for step in steps}}
    matched={}
    sessions=db.execute('SELECT id,day,activity FROM workout_sessions WHERE day>=? AND day<=? ORDER BY day DESC,rowid DESC',(start.isoformat(),min(today,activation).isoformat())).fetchall()
    for session in sessions:
     sid=session['id']
     if sid in counted:continue
     run=run_by_id.get(sid,{})
     ctx=run.get('program_context') or events.get(sid) or {}
     if ctx.get('program_id') and ctx['program_id']!=p['id']:continue
     logged=s.do_workouts(db,{'session_id':sid})
     if not logged['sets']:continue
     rid=run.get('routine_id')
     if not rid:
      candidates=[rid for rid in signatures if routines.get(rid,{}).get('name','').strip().casefold()==session['activity'].strip().casefold()]
      if not candidates:
       shape=signature(logged['sets'])
       candidates=[rid for rid,expected in signatures.items() if shape and shape==expected]
      # Two templates with the same exercises need an explicit identity.
      if len(candidates)!=1:continue
      rid=candidates[0]
     index=next((i for i in reversed(pending) if i not in matched and steps[i]['routine_id']==rid),None)
     if index is None:continue
     matched[index]=sid;counted.add(sid);done.update(count(logged['sets']))
    unlogged=len(pending)-len(matched)
  result[p['id']]={'active':active,'from':start.isoformat() if start else None,'until':end.isoformat() if end else None,
   'unlogged_completed_workouts':unlogged,'path_pending':bool(variants),
   'rows':[{'name':name,'planned':planned[name],**({'planned_min':min(v[name] for v in variants)} if variants else {}),'completed':done[name]} for name in [*MUSCLES,'Other'] if planned[name] or done[name]]}
 return result
