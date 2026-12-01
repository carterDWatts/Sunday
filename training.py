"""Account-scoped routines and resumable training sessions."""
from datetime import datetime,timezone
import uuid

def sets_clean(rows):
 from grocery import require,number
 require(isinstance(rows,list) and 0<len(rows)<=300,'Add 1–300 sets')
 out=[]
 for r in rows:
  name=str(r.get('exercise','')).strip();require(0<len(name)<=200,'Name each exercise')
  unit=r.get('weight_unit','lb');require(unit in ('lb','kg'),'Choose lb or kg')
  row={'exercise':name,'weight_unit':unit,'completed':r.get('completed') is True}
  for key in ('weight','reps'):
   row[key]=None if r.get(key) in (None,'') else number(r[key],key)
  if row['reps'] is not None:require(row['reps'].is_integer(),'Reps must be whole numbers')
  for key in ('movement_id','exercise_group','client_set_id'):
   if r.get(key) is not None:
    require(isinstance(r[key],str) and 0<len(r[key])<=150,'Invalid exercise reference');row[key]=r[key]
  if r.get('tracking_type') is not None:
   from movements import TYPES
   require(r['tracking_type'] in TYPES,'Invalid exercise category');row['tracking_type']=r['tracking_type']
  for key in ('rest_seconds','duration_seconds','distance'):
   if r.get(key) not in (None,''):
    value=number(r[key],key,0)
    if key=='rest_seconds':require(value.is_integer() and value<=3600,'Rest must be 0–3600 seconds')
    row[key]=value
  if r.get('distance_unit') is not None:
   require(r['distance_unit'] in ('km','mi','m'),'Invalid distance unit');row['distance_unit']=r['distance_unit']
  kind=r.get('set_type','normal');require(kind in ('normal','warmup','drop','failure'),'Choose working, warm-up, drop or failure set');row['set_type']=kind
  if r.get('rpe') is not None:
   effort=number(r['rpe'],'Effort',0);require(1<=effort<=10 and effort*2==int(effort*2),'Effort must be 1–10 in half-point steps');row['rpe']=effort
  if r.get('superset_id') is not None:
   require(isinstance(r['superset_id'],str) and 0<len(r['superset_id'])<=150,'Invalid superset');row['superset_id']=r['superset_id']
  if r.get('rep_range') is not None:
   config=r['rep_range'];require(isinstance(config,dict),'Invalid rep range')
   low=number(config.get('min'),'Minimum reps',1);high=number(config.get('max'),'Maximum reps',1)
   require(low.is_integer() and high.is_integer() and low<=high<=100,'Use a rep range between 1 and 100')
   require(row.get('tracking_type','weight_reps') in ('weight_reps','assisted_reps','reps'),'Rep ranges need a rep-based movement')
   clean={'min':int(low),'max':int(high)}
   if row.get('tracking_type','weight_reps')!='reps':
    step=number(config.get('increment'),'Weight increment',0)
    require(0<step<=100,'Use a weight increment above 0 and up to 100')
    require(config.get('unit') in ('lb','kg'),'Choose an increment unit')
    clean.update(increment=step,unit=config['unit'])
   row['rep_range']=clean
  out.append(row)
 groups={}
 for row in out:
  key=exercise_key(row);config=row.get('rep_range')
  require(key not in groups or groups[key]==config,'Use the same rep range for every set of a movement')
  groups[key]=config
 return out

def routine_save(s,db,a):
 from grocery import require
 rid=a.get('id') or str(uuid.uuid4());require(isinstance(rid,str) and 0<len(rid)<=150,'Invalid routine ID');old=s.get(db,'routine',rid)
 require(a.get('expected_revision',0)==(old or {}).get('revision',0),'Routine changed; refresh first')
 if a.get('source_workout_id'):
  require(old is not None,'Template no longer exists')
  run=s.get(db,'training_run',a['source_workout_id'])
  require(run and run.get('routine_id')==rid and run.get('template_sets'),'Finished workout not found for this template')
  require(run.get('template_revision')==old['revision'],'Template changed since this workout started. Review it before making changes.')
  # Carry structure only. Last performed values still come from training_run.
  defaults={};counts={}
  for row in old['sets']:
   key=exercise_key(row);index=counts.get(key,0);counts[key]=index+1;defaults[(key,index)]=row
  rows=[];counts={}
  for row in run['template_sets']:
   row=dict(row);key=exercise_key(row);index=counts.get(key,0);counts[key]=index+1
   prior=defaults.get((key,index),{})
   for field in ('weight','reps','duration_seconds','distance'):
    row[field]=prior.get(field)
   for field in ('weight_unit','distance_unit'):
    if field in prior:row[field]=prior[field]
   rows.append(row)
  a={**a,'name':old['name'],'sets':rows,'coaching_notes':old.get('coaching_notes','')}
 name=str(a.get('name','')).strip();require(0<len(name)<=200,'Name the routine')
 rows=sets_clean(a.get('sets'))
 if any(r.get('movement_id') for r in rows):
  from movements import listing
  catalogue={m['id']:m for m in listing(s,db,{})}
  for row in rows:
   if row.get('movement_id'):
    require(row['movement_id'] in catalogue,'Exercise not found in this account')
    movement=catalogue[row['movement_id']]
    row['exercise']=movement['name'];row['tracking_type']=movement['tracking_type']
 rows=sets_clean(rows) # Validate against the catalogue's canonical tracking type too.
 for r in rows:r['completed']=False;r.pop('rpe',None)
 notes=a.get('coaching_notes',(old or {}).get('coaching_notes',''))
 require(isinstance(notes,str) and len(notes)<=6000,'Keep coaching notes under 6000 characters')
 result={'id':rid,'name':name,'sets':rows,'coaching_notes':notes,'revision':(old or {}).get('revision',0)+1}
 s.put(db,'routine',rid,result);return result

def routine_delete(s,db,a):
 """Remove a reusable template; active and completed workouts keep their snapshots."""
 from grocery import require
 from program_paths import all_steps
 rid=a.get('id');require(isinstance(rid,str) and 0<len(rid)<=150,'Invalid routine ID')
 old=s.get(db,'routine',rid);require(old is not None,'Template not found')
 require(a.get('expected_revision')==old.get('revision',1),'Template changed; refresh first')
 require(not any(step.get('routine_id')==rid for program in s.all(db,'training_program') for step in all_steps(program)),'Remove this workout from its programs before deleting the template.')
 db.execute('DELETE FROM documents WHERE kind=? AND id=?',('routine',rid))
 layout=library(s,db);layout['revision']+=1
 s.put(db,'training_library','current',layout)
 return {'deleted':rid,'library':layout}

def routine_values(s,db,routine):
 """Carry forward actual completed sets from this routine's latest run only."""
 from copy import deepcopy
 result=deepcopy(routine)
 runs=[r for r in s.all(db,'training_run') if r.get('routine_id')==routine['id']]
 if not runs:return result
 last=max(runs,key=lambda r:(r['date'],r['finished_at']))
 previous={(r['exercise_key'],r['exercise_set_index']):r for r in last['sets']}
 counts={}
 for row in result['sets']:
  key=exercise_key(row);index=counts.get(key,0);counts[key]=index+1
  prior=previous.get((key,index))
  if prior:
   for field in ('weight','weight_unit','reps','duration_seconds','distance','distance_unit'):
    if field in prior:row[field]=prior[field]
  row['completed']=False
 return result

def exercise_key(row):
 return row.get('exercise_group') or row.get('movement_id') or row['exercise'].strip().casefold()

def session(s,db,a):
 from grocery import require,checked_date
 mode=a.get('mode');old=s.get(db,'active_workout','current')
 if mode=='watch_completed_set':return watch_completed_set(s,db,a)
 if mode=='offline_commit':return offline_commit(s,db,a,old)
 if mode=='start':
  require(not old,'Resume or discard your current workout first')
  routine=s.get(db,'routine',a.get('routine_id')) if a.get('routine_id') else None
  require(not a.get('routine_id') or routine,'Routine not found')
  if routine:
   routine=routine_values(s,db,routine)
   for row in routine['sets']:row.pop('rpe',None)
  result={'routine_id':routine['id'] if routine else None,'id':str(uuid.uuid4()),'activity':routine['name'] if routine else 'Workout','date':s.current_day(db),'started_at':datetime.now(timezone.utc).isoformat(),'sets':routine['sets'] if routine else [],'revision':1,'template_revision':routine['revision'] if routine else None,'template_baseline':routine}
  # Snapshot actual history separately: targets must never replace remembered inputs.
  runs=[r for r in s.all(db,'training_run') if routine and r.get('routine_id')==routine['id'] and r['date']<=result['date']]
  result['progression_previous']=max(runs,key=lambda r:(r['date'],r['finished_at']))['sets'] if runs else []
  result['progression_decisions']={}
  from programs import start_context
  result['program_context']=start_context(s,db,result['routine_id'],a.get('path_id'),commit=True)
  s.put(db,'active_workout','current',result);return result
 require(old and a.get('id')==old['id'],'This workout is no longer active')
 require(a.get('expected_revision')==old['revision'],'Workout changed on another device; refresh first')
 if mode=='discard':
  from program_paths import discard
  discard(s,db,old)
  db.execute('DELETE FROM documents WHERE kind=? AND id=?',('active_workout','current'));return {'discarded':True}
 require(mode in ('save','finish'),'Unknown workout action')
 name=str(a.get('activity',old['activity'])).strip();require(0<len(name)<=200,'Name your workout')
 rows=sets_clean(a.get('sets',old['sets'])) if a.get('sets',old['sets']) else []
 result={**old,'activity':name,'date':checked_date(a.get('date',old['date'])),'sets':rows,'revision':old['revision']+1}
 decisions=a.get('progression_decisions',old.get('progression_decisions',{}))
 require(isinstance(decisions,dict) and len(decisions)<=300 and all(isinstance(k,str) and len(k)<=200 and isinstance(v,str) and len(v)<=4096 for k,v in decisions.items()),'Invalid progression choices')
 result['progression_decisions']=decisions
 if mode=='save':s.put(db,'active_workout','current',result);return result
 counts={};remembered=[]
 for row in rows:
  key=exercise_key(row);index=counts.get(key,0);counts[key]=index+1
  if row['completed']:
   row['set_number']=index+1
   remembered.append({**row,'exercise_key':key,'exercise_set_index':index})
 completed=[r for r in rows if r['completed']];require(completed,'Complete at least one set before finishing')
 for r in completed:
  timed=r.get('tracking_type') in ('duration','distance_duration')
  require(r.get('duration_seconds') is not None if timed else r['reps'] is not None,'Enter time or reps for each completed set')
 finished=datetime.fromisoformat(a['_offline_finished_at']) if a.get('_offline_finished_at') else datetime.now(timezone.utc)
 minutes=max(0,round((finished-datetime.fromisoformat(old['started_at'])).total_seconds()/60))
 saved=s.do_workout_save(db,{'session_id':'live:'+old['id'],'expected_revision':0,'date':result['date'],'activity':name,'duration_minutes':minutes,'sets':completed})
 s.put(db,'training_run',saved['id'],{'id':saved['id'],'routine_id':old['routine_id'],'date':result['date'],'finished_at':finished.isoformat(),'sets':remembered,'template_sets':rows,'template_revision':old.get('template_revision'),'program_context':result.get('program_context')})
 from programs import completed as program_completed
 program_completed(s,db,result,saved)
 db.execute('DELETE FROM documents WHERE kind=? AND id=?',('active_workout','current'))
 return saved


def watch_completed_set(store,db,args):
 """Merge an offline completion into the original slot after the phone finished."""
 from grocery import require
 sid='live:'+args['id']
 saved=store.do_workouts(db,{'session_id':sid})
 run=store.get(db,'training_run',sid)
 require(saved and run,'Finished workout unavailable')
 token=args['token']
 rows=run['template_sets']
 index=next((i for i,row in enumerate(rows) if row.get('client_set_id')==token),None)
 # A deleted slot or a subsequent correction takes precedence over an old completion.
 if index is None or rows[index]['completed'] or any(r.get('client_set_id')==token for r in saved['sets']):return {'merged':False}
 row=dict(rows[index])
 values=args['values']
 kind=row.get('tracking_type','weight_reps')
 require(values['kind']==kind,'Set type changed')
 if kind in ('weight_reps','assisted_reps'):
  require(values['weightUnit']==row['weight_unit'] and values.get('weight') is not None,'Load or unit missing')
  row['weight']=values['weight']
 if kind in ('duration','distance_duration'):
  require((values.get('seconds') or 0)>0,'Enter a duration');row['duration_seconds']=values['seconds']
  if kind=='distance_duration':
   require(values['distanceUnit']==row.get('distance_unit','mi') and values.get('distance') is not None,'Distance or unit missing')
   row.update(distance=values['distance'],distance_unit=values['distanceUnit'])
 else:
  require((values.get('reps') or 0)>0,'Enter reps');row['reps']=values['reps']
 row=sets_clean([row])[0]
 key=exercise_key(row)
 slot=sum(exercise_key(r)==key for r in rows[:index])
 row.update(set_number=slot+1,completed=True)
 order={r.get('client_set_id'):i for i,r in enumerate(rows) if r.get('client_set_id')}
 def insert(items,new):
  pos=next((i for i,r in enumerate(items) if order.get(r.get('client_set_id'),-1)>index),len(items))
  items.insert(pos,new)
 insert(saved['sets'],row)
 store.do_workout_save(db,{**saved,'session_id':sid,'date':saved['day'],'notes':saved.get('notes') or '',
  'expected_revision':saved['revision']})
 rows[index]=row
 insert(run['sets'],{**row,'exercise_key':key,'exercise_set_index':slot})
 store.put(db,'training_run',sid,run)
 return {'merged':True}


def library(s,db):
 """Folder/order metadata is separate from routines and completed workouts."""
 from copy import deepcopy
 layout=deepcopy(s.get(db,'training_library','current',{'revision':0,'folders':[{'id':'workouts','name':'Workouts','routine_ids':[]}]}))
 ids={r['id'] for r in s.all(db,'routine')};seen=set()
 for folder in layout['folders']:
  folder['routine_ids']=[rid for rid in folder['routine_ids'] if rid in ids and rid not in seen and not seen.add(rid)]
 if not layout['folders']:layout['folders']=[{'id':'workouts','name':'Workouts','routine_ids':[]}]
 layout['folders'][0]['routine_ids'].extend(r['id'] for r in s.all(db,'routine') if r['id'] not in seen)
 return layout


def library_save(s,db,a):
 from grocery import require
 current=library(s,db)
 require(a.get('expected_revision')==current['revision'],'Folders changed on another device. Refresh and try again.')
 folders=a.get('folders');require(isinstance(folders,list) and 1<=len(folders)<=100,'Keep between 1 and 100 folders')
 known={r['id'] for r in s.all(db,'routine')};seen=set();folder_ids=set();clean=[]
 for f in folders:
  require(isinstance(f,dict),'Invalid folder')
  fid=f.get('id');name=f.get('name');rows=f.get('routine_ids')
  require(isinstance(fid,str) and 0<len(fid)<=150 and fid not in folder_ids,'Invalid folder ID')
  require(isinstance(name,str) and 0<len(name.strip())<=100,'Name your folder')
  require(isinstance(rows,list) and all(isinstance(r,str) and r in known for r in rows),'Unknown workout template')
  require(len(rows)==len(set(rows)) and not seen.intersection(rows),'A template can only be in one folder')
  folder_ids.add(fid);seen.update(rows);clean.append({'id':fid,'name':name.strip(),'routine_ids':rows})
 # A template created concurrently remains visible in the first folder.
 clean[0]['routine_ids'].extend(r['id'] for r in s.all(db,'routine') if r['id'] not in seen)
 result={'revision':current['revision']+1,'folders':clean}
 s.put(db,'training_library','current',result);return result


def offline_commit(s,db,a,old):
 """Commit a device snapshot atomically; retries reuse the outer request ID."""
 import json
 from grocery import require,checked_date
 w=a.get('workout');intent=a.get('intent')
 require(isinstance(w,dict) and intent in ('finish','discard','save'),'Invalid offline workout')
 wid=w.get('id');require(isinstance(wid,str) and len(wid)<=100,'Invalid workout ID')
 try:uuid.UUID(wid)
 except (ValueError,TypeError):require(False,'Invalid workout ID')
 now=datetime.now(timezone.utc)
 try:
  started=datetime.fromisoformat(w['started_at']);ended=datetime.fromisoformat(a.get('finished_at') or now.isoformat())
  require(started.tzinfo and ended.tzinfo and started<=ended and (ended-now).total_seconds()<=300,'Invalid workout times')
 except (KeyError,ValueError,TypeError):require(False,'Invalid workout times')
 checked_date(w.get('date'));require(w['date']<=s.current_day(db),'Workout date is in the future')
 require(not s.do_workouts(db,{'session_id':'live:'+wid}),'This workout is already finished; refresh before correcting it')
 if old:
  require(old['id']==wid,'Another workout is active. Your offline workout is safe on this device; resolve the active workout first.')
  revision=w.get('revision',0)
  pending=a.get('pending_save')
  if pending:
   ack=db.execute('SELECT response FROM requests WHERE id=?',(pending.get('request_id'),)).fetchone()
   require(ack is not None,'Sync the pending save first')
   response=json.loads(ack['response']);require(response.get('id')==wid,'Pending save belongs to a different workout')
   revision=response['revision']
  require(old['revision']==revision,'Workout changed on another device. Your offline copy is still saved.')
 else:
  require(w.get('_offlineNew') is True and w.get('revision')==0,'This workout is no longer active. Your offline copy is still saved.')
  if intent=='discard':return {'discarded':True}
  old={'id':wid,'routine_id':w.get('routine_id'),'activity':w.get('activity'),'date':w['date'],'started_at':started.isoformat(),'sets':[],'revision':0,'program_context':None}
  if old['routine_id']:
   require(s.get(db,'routine',old['routine_id']),'The template was removed; your offline workout is still saved.')
   revision=w.get('template_revision')
   require(revision is None or (isinstance(revision,int) and revision>0),'Invalid template revision')
   old['template_revision']=revision
   routine=s.get(db,'routine',old['routine_id'])
   old['template_baseline']=routine if routine['revision']==revision else None
  from programs import offline_context
  old['program_context']=offline_context(s,db,w)
  s.put(db,'active_workout','current',old)
 return session(s,db,{**w,'mode':intent,'expected_revision':old['revision'],'_offline_finished_at':ended.isoformat()})
