"""Account-local outcome goals with measured, source-linked progress."""
import re
import uuid

METRICS={'body_fat_pct':('Body fat','%','body_fat_fraction'),'lean_mass_lb':('Lean mass','lb','lean_mass_lb'),
         'fat_mass_lb':('Fat mass','lb','fat_mass_lb'),'weight_lb':('Scan weight','lb','total_mass_lb'),
         'strength_weight':('Working weight','lb',None),'strength_e1rm':('Estimated 1RM','lb',None)}
def exercise_key(name):return re.sub(r'\s+',' ',str(name).strip()).lower()

def measurement(store,db,goal):
 metric=goal['metric'];today=store.current_day(db)
 if METRICS[metric][2]:
  field=METRICS[metric][2]
  rows=[r for r in store.do_scans(db,{}) if r['day']<=today and r.get(field) is not None]
  if not rows:return None
  r=max(rows,key=lambda x:(x['day'],x.get('time_text') or '',x['id']))
  return {'value':round(r[field]*(100 if metric=='body_fat_pct' else 1),3),'date':r['day'],'source_id':r['id'],'source':'body_scan'}
 candidates=[]
 for w in store.do_workouts(db,{}):
  if w['day']>today:continue
  for row in w['sets']:
   if exercise_key(row['exercise'])!=exercise_key(goal.get('exercise','')):continue
   if re.search('warm|assist',row.get('set_type') or '',re.I) or re.search('assisted',row['exercise'],re.I):continue
   weight=row.get('weight');reps=row.get('reps');unit=row.get('weight_unit')
   if weight is None or weight<0 or reps is None or reps<1 or int(reps)!=reps or unit not in ('lb','lbs','kg'):continue
   lb=weight*(2.2046226218 if unit=='kg' else 1)
   if metric=='strength_e1rm':
    if weight==0 or reps>12:continue
    value=lb*(1 if reps==1 else 1+reps/30)
   else:
    if reps<goal['target_reps']:continue
    value=lb
   candidates.append({'value':round(value,3),'date':w['day'],'source_id':w['id'],'source':'workout',
                      'set':{'exercise':row['exercise'],'weight':weight,'weight_unit':unit,'reps':reps,'set_number':row.get('set_number')}})
 # Latest recorded day's best qualifying set, not an invented baseline or a different bench variant.
 return max(candidates,key=lambda x:(x['date'],x['value']),default=None)

def progress(store,db,goal):
 current=measurement(store,db,goal);baseline=goal.get('baseline');target=goal['target']
 direction=(1 if target>=baseline['value'] else -1) if baseline else (-1 if goal['metric'] in ('body_fat_pct','fat_mass_lb') else 0 if goal['metric']=='weight_lb' else 1)
 met=current is not None and bool(direction) and direction*(current['value']-target)>=0
 pct=None
 if baseline and current:
  distance=target-baseline['value']
  pct=100 if not distance and met else 0 if not distance else max(0,min(100,100*(current['value']-baseline['value'])/distance))
 return {**goal,'current':current,'target_met':met,'progress_percent':round(pct,1) if pct is not None else None,
         'remaining':round(max(0,direction*(target-current['value'])),3) if current and direction else None,'unit':METRICS[goal['metric']][1]}

def listing(store,db,args):
 return [progress(store,db,g) for g in sorted(store.all(db,'goal'),key=lambda g:(g['created_on'],g['id']))]

def save(store,db,a):
 from grocery import require,number,checked_date
 gid=a.get('id') or 'goal:'+str(uuid.uuid4());require(isinstance(gid,str) and 0<len(gid)<=180,'Invalid goal ID')
 old=store.get(db,'goal',gid)
 require(a.get('expected_revision',0)==(old['revision'] if old else 0),'Goal changed; refresh before editing')
 fields={'title','metric','target','target_delta','exercise','target_reps','target_date','plan','status'}
 goal={**(old or {}),**{k:a[k] for k in fields if k in a}}
 metric=goal.get('metric');require(metric in METRICS,'Choose a body-composition or strength metric')
 goal['metric']=metric;goal['status']=goal.get('status','active')
 require(goal['status'] in ('active','paused','achieved','archived'),'Invalid goal status')
 goal['title']=str(goal.get('title') or METRICS[metric][0]).strip();require(0<len(goal['title'])<=180,'Name the goal')
 goal['plan']=str(goal.get('plan') or '').strip();require(len(goal['plan'])<=6000,'Goal plan is too long')
 target_date=goal.get('target_date');goal['target_date']=checked_date(target_date) if target_date else None
 if metric.startswith('strength'):
  goal['exercise']=str(goal.get('exercise','')).strip();require(0<len(goal['exercise'])<=200,'Choose the exact exercise')
  if metric=='strength_weight':
   reps=number(goal.get('target_reps'),'target reps',1);require(reps.is_integer() and reps<=100,'Use a whole-number rep target');goal['target_reps']=int(reps)
  else:goal['target_reps']=None
 else:goal['exercise']=None;goal['target_reps']=None
 same_basis=old and all(old.get(k)==goal.get(k) for k in ('metric','exercise','target_reps'))
 goal['baseline']=old.get('baseline') if same_basis else measurement(store,db,goal)
 if 'target_delta' in a:
  require(metric=='lean_mass_lb','Relative gains are supported for lean mass only')
  require('target' not in a,'Choose either a target or a lean-mass gain')
  require(goal['baseline'] is not None,'A lean-mass scan is needed before setting a relative gain')
  # A newly requested gain starts from the current scan, not a years-old goal baseline.
  goal['baseline']=measurement(store,db,goal)
  goal['target']=goal['baseline']['value']+number(a['target_delta'],'lean mass gain',.001)
 goal.pop('target_delta',None)
 goal['target']=number(goal.get('target'),'goal target',.001)
 if metric=='body_fat_pct':require(goal['target']<100,'Body fat target must be a percentage between 0 and 100')
 goal.update(id=gid,created_on=(old or {}).get('created_on',store.current_day(db)),revision=(old or {}).get('revision',0)+1)
 store.put(db,'goal',gid,goal)
 return progress(store,db,goal)
