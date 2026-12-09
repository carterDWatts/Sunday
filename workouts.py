"""Validated account-local workout writes. Missing measurements stay unknown."""
import uuid

def save(store,db,a):
 from grocery import require,number,checked_date,canonical
 sid=a.get('session_id');require(isinstance(sid,str) and 0<len(sid)<=150,'Invalid session ID')
 old=store.do_workouts(db,{'session_id':sid})
 if old:sid=old['id']
 require(a.get('expected_revision')==(old.get('revision',1) if old else 0),'Workout changed; request a fresh proposal')
 day=checked_date(a['date']);activity=a.get('activity','').strip();require(0<len(activity)<=200,'Name the workout')
 sets=a.get('sets',[]);require(isinstance(sets,list) and len(sets)<=300,'Invalid sets')
 clean=[]
 for i,s in enumerate(sets):
  require(isinstance(s,dict) and isinstance(s.get('exercise'),str) and 0<len(s['exercise'])<=200,'Name each exercise')
  row={k:s.get(k) for k in ('exercise','set_number','set_type','weight','weight_unit','reps','duration_seconds','distance','distance_unit','rpe','notes')}
  for k in ('set_number','weight','reps','duration_seconds','distance','rpe'):
   if row[k] is not None:row[k]=number(row[k],k,0)
  if row['set_number'] is not None:require(row['set_number'].is_integer() and row['set_number']>=1,'Invalid set number')
  if row['weight'] is not None:require(row['weight_unit'] in ('lb','kg'),'Specify lb or kg')
  if row['distance'] is not None:require(row['distance_unit'] in ('m','km','mi','ft','yd'),'Specify distance units')
  if row['rpe'] is not None:require(row['rpe']<=10,'RPE must be at most 10')
  for k in ('set_type','notes','weight_unit','distance_unit'):require(row[k] is None or isinstance(row[k],str) and len(row[k])<=2000,'Invalid set text')
  for k in ('movement_id','exercise_group','superset_id','client_set_id','tracking_type'):
   if s.get(k) is not None:
    require(isinstance(s[k],str) and 0<len(s[k])<=150,'Invalid exercise reference');row[k]=s[k]
  clean.append(row)
 notes=a.get('notes','');require(isinstance(notes,str) and len(notes)<=8000,'Invalid notes')
 duration=a.get('duration_minutes');duration=number(duration,'duration',0) if duration is not None else None
 if not old and not (sid.startswith('live:') and (store.get(db,'active_workout','current') or {}).get('id')==sid[5:]):
  duplicate=db.execute('SELECT id FROM workout_sessions WHERE day=? AND lower(activity)=lower(?)',(day,activity)).fetchone()
  require(not duplicate,'A workout with this name is already logged that day. Correct it by session_id, or distinguish the second session in its name.')
 ids=a.get('attachment_ids',[]);require(isinstance(ids,list) and len(ids)<=3,'Invalid photo references')
 for aid in ids:
  require(store.get(db,'chat_attachment',aid),'Photo is not available in this account')
  for meta in store.all(db,'workout_meta'):require(aid not in meta.get('attachment_ids',[]) or meta['id']==sid,'This photo was already logged; correct that workout instead')
 source='Sunday chat'
 if old:db.execute('UPDATE workout_sessions SET day=?,activity=?,duration_minutes=?,notes=?,source=? WHERE id=?',(day,activity,duration,notes,source,sid))
 else:db.execute('INSERT INTO workout_sessions VALUES(?,?,?,?,?,?,?,?)',(sid,day,None,activity,duration,notes,source,canonical({'source':'Sunday chat'})))
 db.execute('DELETE FROM training_sets WHERE session_id=?',(sid,))
 for i,s in enumerate(clean):db.execute('INSERT INTO training_sets VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(str(uuid.uuid4()),sid,day,*[s[k] for k in ('exercise','set_number','set_type','weight','weight_unit','reps','duration_seconds','distance','distance_unit','rpe','notes')],canonical({'source':source,'position':i,**{k:s[k] for k in ('movement_id','exercise_group','superset_id','client_set_id','tracking_type') if k in s}})))
 store.put(db,'workout_meta',sid,{'id':sid,'revision':(old.get('revision',1) if old else 0)+1,'attachment_ids':ids or (old or {}).get('attachment_ids',[])})
 return store.do_workouts(db,{'session_id':sid})

def preferences(store,db,a):
 from grocery import require,number
 require(bool(a) and set(a)<={'workout_sessions_goal','workout_goal_notes'},'Only workout goals may be changed')
 a=dict(a)
 if a.get('workout_sessions_goal') is not None:
  value=number(a['workout_sessions_goal'],'weekly sessions',0);require(value.is_integer() and value<=21,'Use 0–21 sessions per week');a['workout_sessions_goal']=int(value)
 if 'workout_goal_notes' in a:require(isinstance(a['workout_goal_notes'],str) and len(a['workout_goal_notes'])<=2000,'Invalid workout goal notes')
 settings=store.get(db,'meta','settings',{});settings.update(a);store.put(db,'meta','settings',settings)
 return {k:settings.get(k) for k in ('workout_sessions_goal','workout_goal_notes')}


def set_record(row):
 import json
 result=dict(row)
 try:extra=json.loads(result.get('provenance') or '{}')
 except (ValueError,TypeError):extra={}
 if isinstance(extra,dict):
  for k in ('movement_id','exercise_group','superset_id','client_set_id','tracking_type'):
   if isinstance(extra.get(k),str):result[k]=extra[k]
 return result


def exercise_key(row):
 return row.get('exercise_group') or row.get('movement_id') or row['exercise'].strip().casefold()


def set_slots(rows, *, history=False):
 """Yield (exercise, warm-up, ordinal) within each exercise and set category."""
 counts={}
 for row in rows:
  group=exercise_key(row)
  warm='warm' in (row.get('set_type') or '').lower()
  warm_count,work_count,next_physical,separate=counts.get(group,(0,0,0,False))
  physical=next_physical
  if history:
   if row.get('exercise_set_index') is not None:physical=row['exercise_set_index']
   elif row.get('set_number') is not None:physical=int(row['set_number'])-1
   # Some imports restart numbering at one after the warm-up rows.
   if not warm and warm_count and physical<next_physical:separate=True
  index=warm_count if warm else max(work_count,physical if separate else physical-warm_count)
  if history and isinstance(row.get('performance_set_index'),int):index=row['performance_set_index']
  if warm:warm_count=index+1
  else:work_count=index+1
  counts[group]=(warm_count,work_count,max(next_physical,physical+1),separate)
  yield (group,warm,index)


def restore_set_slots(workout,run,revision=1):
 """Recover slot positions, including skipped warm-ups, from the full live layout."""
 if not run:return workout
 from collections import defaultdict
 by_group=defaultdict(list)
 originals=defaultdict(list)
 layout_slots=defaultdict(list)
 for row in workout['sets']:by_group[exercise_key(row)].append(row)
 for prior in run.get('sets',[]):originals[exercise_key(prior)].append(prior)
 layout=run.get('template_sets',[])
 for row,(key,warm,slot) in zip(layout,set_slots(layout)):
  if row.get('completed'):layout_slots[key].append(slot)
 for group,rows in by_group.items():
  remembered=originals[group]
  if len(rows)!=len(remembered):continue
  identity=('exercise','client_set_id','set_type') if revision==1 else ('exercise','client_set_id','set_type','set_number')
  if any(any(row.get(k)!=prior.get(k) for k in identity) for row,prior in zip(rows,remembered)):continue
  slots=layout_slots[group]
  for i,(row,prior) in enumerate(zip(rows,remembered)):
   index=prior.get('exercise_set_index')
   if revision==1 and isinstance(index,int) and index>=0 and row.get('set_number')!=index+1:
    row['exercise_set_index']=index
   if len(slots)==len(rows):row['performance_set_index']=slots[i]
 return workout
