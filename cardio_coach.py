"""Event-driven, account-local running coaching. Model output never writes directly."""
import copy
import hashlib
import logging
from pathlib import Path
import threading
import time
import uuid

from grocery import Store, Invalid, canonical, require
from endurance import enrollment, attempts, state, overview
from endurance_plans import prescription
from chat import Chat, voice_prompt
from chat_endurance import context, PROMPT as RUNNING_PROMPT

KIND='endurance_coach_state'
PROMPT='''You are Sunday's running coach performing an automatic background review after new run data or feedback. The user has enabled automatic plan adjustments. They do not need to ask you to reassess training. This is not a user message: never pretend they asked a question or reported facts absent from the records.
Review the overall upcoming plan against actual running history, effort, continuity, recovery and recent conversation constraints. You may reduce the next dose, change repetitions or distance increments, add recovery by moving a session, pause for reported pain, or rewrite upcoming custom/foundation sessions. Repeated difficult/shortened runs call for an easier prescription, not endless repetition of an unsuitable dose. Consistently comfortable runs may justify a modest change. Do not change merely to produce an update: keep a suitable plan. Keep the selected goal and normal run weekdays, preserve all history, and never resume a pause or clear pain. No nutrition or lifting changes.
New imports alone do not prove comfort, continuity or interval completion. If a run awaits feedback, return no changes; the existing Review run control collects it. Never create or edit actual runs/reviews yourself. No increase without at least three recent consecutive completed, continuous, pain-free easy reviews. Keep increases modest; do not increase distance and effort together. A faster Strava pace alone is not readiness. Missing physiology is unknown. Do not promise injury recovery.
Both distance and target running time/pace are adjustable. Use endurance_adjust mode:pace with intensity and seconds_per_m (or target_seconds plus distance_m) to adjust a target time. Use mode:progression for practice goals (distance_m,comfortable_runs,increase_m). Consider total ascent per distance when comparing runs; slower pace on a hillier run is not proof of lower fitness. Unknown elevation is not flat, and no exact grade adjustment is available. Use endurance_plan_save with the selected plan id and complete workouts array for other programs; preserve completed prefixes. endurance_adjust mode:move can add recovery without changing the normal weekdays, and mode:pause can preserve recovery. These are the only allowed writes. Never start/activate/delete a program, change its goal, resume it, change weekdays, or rewrite completed runs. A plan remains paused during edits.
Return JSON {"message":"one or two short sentences: the changes and observed reason, without repeating unchanged goals or weekdays","evidence_ids":["actual activity id"],"changes":[{"action":"endurance_adjust|endurance_plan_save","args":{...}}]}. Use changes:[] when holding. Maximum three changes. No proposal wrapper and no request_id/revision fields; the server supplies them. Every applied change needs actual supplied evidence ids. The server validates the entire group against the latest records before applying it and posts your explanation only after it saves. Do not ask for approval or tell the user to request these changes. State uncertainty plainly, avoid filler, and do not imply a hold is a saved change.'''


def evidence(s,db):
    e=enrollment(s,db)
    if not e:return None
    # Ignore fetch timestamps so routine Strava refreshes cannot re-coach the same run.
    runs={r['id']:r for r in s.all(db,'endurance_activity') if e['start_date']<=r['date']<=s.current_day(db)}
    keys=('id','date','distance_m','moving_seconds','elapsed_seconds','elevation_m','average_heartrate')
    rows=attempts(s,db,e)
    reviews=[r for r in s.all(db,'endurance_run_review') if r['id'] in runs]
    return {'enrollment_id':e['id'],'runs':[{k:r.get(k) for k in keys} for r in runs.values()],
            'attempts':[{k:r.get(k) for k in ('id','activity_id','date','workout_index','completion','difficulty','continuous','pain','excluded','skipped')} for r in rows],
            'reviews':[{k:r.get(k) for k in ('id','continuous','intensity','pain','difficulty')} for r in reviews]}


def fingerprint(s,db):return hashlib.sha256(canonical(evidence(s,db)).encode()).hexdigest()


def enqueue(s,db,initialize=False):
    old=s.get(db,KIND,'current');fp=fingerprint(s,db);e=enrollment(s,db)
    if initialize and old:return
    if old and old['fingerprint']==fp:return
    enabled=bool(e and e.get('auto_adjust',True))
    job={'id':'current','fingerprint':fp,'enrollment_id':e['id'] if e else None,
         'token':str(uuid.uuid4()),'status':'idle' if initialize else 'queued' if enabled else 'disabled',
         'available_at':time.time()+15,'attempts':0,'lease_until':0}
    s.put(db,KIND,'current',job)


def fence(s,db):
    e=enrollment(s,db)
    turns=[(r['id'],r['seq'],r['status']) for r in s.all(db,'chat_turn')]
    return canonical([state(s,db),e and (e['id'],e['revision'],e['plan']['revision'],e.get('auto_adjust',True)),
                      s.get(db,'meta','settings',{}),turns])


def chat_busy(s,db):
    return any(r['status'] in ('queued','running') for r in s.all(db,'chat_job')) or any(
        r['status']=='pending' and r.get('deadline',0)>time.time() for r in s.all(db,'chat_turn'))


def messages(s):
    running=context(s)
    with s.connection() as db:
        settings=s.get(db,'meta','settings',{})
        turns=sorted(s.all(db,'chat_turn'),key=lambda r:r['seq'])[-12:]
        latest=s.get(db,KIND,'current',{})
        history=[{'user':r.get('user',''),'assistant':r.get('assistant',''),'saved':r.get('saved',False)} for r in turns if r['status']=='complete']
    return [{'role':'system','content':RUNNING_PROMPT+'\n'+voice_prompt(settings)+'\n'+PROMPT},
            {'role':'user','content':canonical({'event':'automatic_running_review','today':s.dispatch('status')['today'],
                'settings':{k:settings.get(k) for k in ('unit_system','theme')},'endurance':running,
                'recent_conversation':history,'previous_validation_error':latest.get('validation_error')})}]


def apply_decision(s,db,reply):
    require(isinstance(reply,dict),'Invalid coaching reply')
    message=reply.get('message');changes=reply.get('changes')
    require(isinstance(message,str) and 0<len(message.strip())<=1000,'Use a short coaching explanation')
    require(isinstance(changes,list) and len(changes)<=3,'Use up to three running changes')
    if not changes:return []
    view=overview(s,db);a=view['active'];require(a and a.get('auto_adjust',True),'Automatic adjustments are off')
    known={r['id'] for r in view['activities']}
    ids=reply.get('evidence_ids')
    require(isinstance(ids,list) and ids and all(isinstance(i,str) and i in known for i in ids),'Use recorded run evidence')
    rows=[r for r in a['attempts'] if not r.get('skipped')]
    pain_reported=any(r.get('pain') for r in rows) or any(r.get('pain') for r in view['run_reviews'].values())
    pause_only=pain_reported and all(c.get('action')=='endurance_adjust' and c.get('args')=={'mode':'pause'} for c in changes if isinstance(c,dict))
    require(not any(r.get('completion') is None for r in rows) or pause_only,'Wait for the pending run review')
    positive=len(rows)>=3 and all(r.get('completion')=='completed' and r.get('continuous') and not r.get('pain') and r.get('difficulty') in (3,4) and r['prescription']['intensity']=='easy' for r in rows[-3:])
    require(pain_reported or any(r.get('completion') is not None for r in rows) or any(r.get('difficulty') is not None for r in view['run_reviews'].values()),'Wait for run feedback')
    before=copy.deepcopy(enrollment(s,db));results=[]
    db.execute('SAVEPOINT coaching_changes')
    for change in changes:
        require(isinstance(change,dict) and isinstance(change.get('args'),dict),'Invalid running change')
        action=change.get('action');args=copy.deepcopy(change['args']);e=enrollment(s,db)
        if action=='endurance_adjust':
            mode=args.get('mode')
            fields={'progression':{'mode','distance_m','comfortable_runs','increase_m'},
                    'move':{'mode','workout_index','date'},'pause':{'mode'},
                    'pace':{'mode','intensity','seconds_per_m','target_seconds','distance_m'}}
            require(mode in fields and not set(args)-fields[mode],'Unsupported automatic schedule change')
            if mode=='progression':
                stage=overview(s,db)['active']['progression'];require(stage,'Use this plan’s session editor')
                policy=e['plan']['progression_policy'];unit=1609.344 if e['plan']['distance_units']=='imperial' else 1000
                old_step=policy.get('increase_m',unit*(.25 if stage['distance_m']>=unit*2.5 else .1))
                increase=(args.get('distance_m',stage['distance_m'])>stage['distance_m']+.01 or
                          args.get('comfortable_runs',stage['required_runs'])<stage['required_runs'] or
                          args.get('increase_m',old_step)>old_step+.01)
                require(not increase or positive,'Increasing training requires consecutive comfortable reviews')
                require(args.get('distance_m',stage['distance_m'])<=stage['distance_m']*1.1+.01,'Keep the next distance increase modest')
                require(args.get('increase_m',old_step)<=max(old_step,stage['distance_m']*.1)+.01,'Keep future distance increases modest')
            if mode=='pace':
                intensity=args.get('intensity','easy')
                learned=view['pace_profiles'].get(intensity)
                old_target=e.get('pace_targets',{}).get(intensity) or learned
                require(old_target and learned,'A numeric pace change needs confirmed run-only evidence')
                target=args.get('seconds_per_m') if 'seconds_per_m' in args else args.get('target_seconds',0)/max(args.get('distance_m',0),.00001)
                target=learned['seconds_per_m'] if target is None else target
                require(target>=old_target['seconds_per_m'] or positive,'A faster target needs consecutive comfortable reviews')
                require(target>=old_target['seconds_per_m']*.95,'Keep target time improvements modest')
            if mode=='move':
                scheduled=next((r for r in a['schedule'] if r['workout_index']==args.get('workout_index')),None)
                require(scheduled and args.get('date','')>=scheduled['date'],'Automatic recovery can delay, not compress sessions')
            args.update(enrollment_id=e['id'],expected_revision=e['revision'])
        elif action=='endurance_plan_save':
            require(set(args)=={'id','workouts'} and args['id']==e['plan_id'],'Only upcoming sessions of this program may change')
            from endurance_plans import clean_workouts
            workouts=clean_workouts(args['workouts'],450)
            cursor=a['cursor'];require(cursor<len(workouts),'Keep an upcoming session')
            effort={'easy':0,'steady':1,'hard':2}
            # Check the entire rewritten future, not only the very next session.
            for index in range(cursor,len(workouts)):
                new=prescription(workouts[index]);old=prescription(e['plan']['workouts'][min(index,len(e['plan']['workouts'])-1)])
                dose_keys=('run_seconds','distance_m','continuous_seconds','continuous_distance_m')
                increase=any((new.get(k) or 0)>(old.get(k) or 0)+.01 for k in dose_keys)
                harder=effort[new['intensity']]>effort[old['intensity']]
                require(not(increase or harder) or positive,'Increasing training requires consecutive comfortable reviews')
                require(all((new.get(k) or 0)<=(old.get(k) or 0)*1.1+.01 for k in dose_keys),'Keep upcoming increases modest')
                require(not(increase and harder),'Change distance or effort, not both at once')
            args['expected_revision']=e['plan']['revision']
        else:require(False,'Unsupported automatic action')
        results.append({'action':action,'result':getattr(s,'do_'+action)(db,args)})
    after=enrollment(s,db)
    require(after['id']==before['id'] and after['original_plan']==before['original_plan'] and after['original_schedule']==before['original_schedule'],'Keep original history')
    require(not before['paused'] or after['paused'],'Never resume automatically')
    after_view=overview(s,db)['active']
    for index in range(after_view['cursor'],len(after['plan']['workouts'])):
        new_target=prescription(after['plan']['workouts'][index])
        old_target=prescription(before['plan']['workouts'][min(index,len(before['plan']['workouts'])-1)])
        more_work=any((new_target.get(k) or 0)>(old_target.get(k) or 0)+.01 for k in ('distance_m','run_seconds','continuous_seconds','continuous_distance_m'))
        intensity=new_target['intensity']
        old_pace=(before.get('pace_targets',{}).get(intensity) or view['pace_profiles'].get(intensity) or {}).get('seconds_per_m')
        new_pace=(after.get('pace_targets',{}).get(intensity) or view['pace_profiles'].get(intensity) or {}).get('seconds_per_m')
        require(not(more_work and old_pace and new_pace and new_pace<old_pace),'Change distance or speed, not both at once')
    relevant=lambda e:canonical([{k:v for k,v in e['plan'].items() if k!='revision'},e['paused'],e.get('moves',{}),e.get('pace_targets',{})])
    if relevant(after)==relevant(before):
        db.execute('ROLLBACK TO coaching_changes');results=[]
    db.execute('RELEASE coaching_changes')
    return results


class CardioCoach:
    def __init__(self,root,notifier=None,model=None,initialize=True):
        self.root=root;self.notifier=notifier;self.model=model
        self.stop=threading.Event();self.thread=None
        if initialize:
            for _,s in self.stores():
                with s.connection() as db:
                    db.execute('BEGIN IMMEDIATE');enqueue(s,db,initialize=True);db.commit()

    def stores(self):
        return [('owner',self.root)]+[(p.parent.name,Store(p)) for p in (Path(self.root.path).parent/'users').glob('*/health.sqlite')]

    def drain_one(self,s,account,now=None):
        now=time.time() if now is None else now
        if not (self.model or Chat(s,account).enabled):return False
        with s.connection() as db:
            db.execute('BEGIN IMMEDIATE');job=s.get(db,KIND,'current');e=enrollment(s,db)
            if not job or job['status'] not in ('queued','retry','running') or job['available_at']>now or job.get('lease_until',0)>now or chat_busy(s,db):return False
            if not e or e['id']!=job['enrollment_id'] or not e.get('auto_adjust',True):
                job['status']='superseded';s.put(db,KIND,'current',job);db.commit();return False
            baseline=fence(s,db);job.update(status='running',lease_until=now+300,claim_id=str(uuid.uuid4()))
            s.put(db,KIND,'current',job);db.commit()
        try:
            prompt=messages(s)
            reply=self.model(prompt) if self.model else Chat(s,account).model(prompt)
            with s.connection() as db:
                db.execute('BEGIN IMMEDIATE');latest=s.get(db,KIND,'current')
                if not latest or latest['token']!=job['token'] or latest.get('claim_id')!=job['claim_id'] or latest['status']!='running':return True
                if self.stop.is_set() or baseline!=fence(s,db) or fingerprint(s,db)!=job['fingerprint'] or chat_busy(s,db):
                    latest.update(status='queued',available_at=time.time()+15,lease_until=0)
                    s.put(db,KIND,'current',latest);db.commit();return True
                results=apply_decision(s,db,reply)
                ident='cardio-coach:'+job['token']
                report={'id':ident,'enrollment_id':e['id'],'at':time.time(),'message':reply['message'],
                        'changed':bool(results),'evidence_ids':reply.get('evidence_ids',[]),'changes':results}
                s.put(db,'endurance_coach_review',ident,report)
                if results:
                    seq=max([r.get('seq',0) for r in s.all(db,'chat_turn')]+[r.get('seq',0) for r in s.all(db,'chat_job')]+[0])+1
                    s.put(db,'chat_turn',ident,{'id':ident,'seq':seq,'user':'','assistant':reply['message'],
                        'source':'cardio-coach','status':'complete','proposal':None,'saved':True,'attachment_ids':[]})
                    s.put(db,'chat_job',ident,{'id':ident,'seq':seq,'message':'','attachment_ids':[],'status':'complete',
                        'started_at':int(now*1000),'completed_at':int(time.time()*1000),'notify':True})
                latest.update(status='complete',lease_until=0,review_id=ident,validation_error=None)
                s.put(db,KIND,'current',latest);db.commit()
            if results and self.notifier:self.notifier.wake()
        except Exception as error:
            with s.connection() as db:
                db.execute('BEGIN IMMEDIATE');latest=s.get(db,KIND,'current')
                if latest and latest['token']==job['token'] and latest.get('claim_id')==job['claim_id']:
                    count=latest.get('attempts',0)+1
                    latest.update(status='failed' if count>=3 else 'retry',attempts=count,lease_until=0,available_at=time.time()+min(900,30*2**min(count,5)),
                                  validation_error=str(error)[:300] if isinstance(error,Invalid) else 'Review temporarily unavailable')
                    s.put(db,KIND,'current',latest);db.commit()
            logging.getLogger(__name__).warning('Running coach retry (%s)',type(error).__name__)
        return True

    def start(self):
        def work():
            while not self.stop.is_set():
                for account,s in self.stores():
                    if self.stop.is_set():break
                    try:self.drain_one(s,account)
                    except Exception as error:logging.getLogger(__name__).warning('Running coach delayed (%s)',type(error).__name__)
                self.stop.wait(10)
        self.thread=threading.Thread(target=work,name='cardio-coach',daemon=True);self.thread.start()

    def close(self):self.stop.set()
