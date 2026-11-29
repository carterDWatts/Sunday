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


def restore_set_slots(workout,run,revision=1):
 """Read original slots from older live runs that numbered completed sets densely.

 No stored history is changed. Corrected workouts use their explicit set numbers;
 an old snapshot must never override a later edit made to the historical record.
 """
 if not run or revision!=1:return workout
 rows=workout['sets'];remembered=run.get('sets',[])
 if len(rows)!=len(remembered):return workout
 if any(any(row.get(k)!=prior.get(k) for k in ('exercise','exercise_group','client_set_id')) for row,prior in zip(rows,remembered)):return workout
 for row,prior in zip(rows,remembered):
  index=prior.get('exercise_set_index')
  if isinstance(index,int) and index>=0 and row.get('set_number')!=index+1:row['exercise_set_index']=index
 return workout
