"""Exercise autonomous decisions with a real model, exclusively in disposable stores."""
import argparse
import copy
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tests.evaluate_cardio_agent import Conversation
from cardio_coach import CardioCoach, KIND
from endurance_goals import MILE


def run_case(args,name,results):
    c=Conversation(args,results,name)
    try:
        c.today='2026-10-19'
        c.store.dispatch('endurance_start',{'request_id':'program','expected_state_revision':1,'plan':{
            'expected_revision':0,'kind':'goal','starting_point':{'mode':'practice','distance_m':MILE},'weekdays':[0,2,4]}})
        if name=='pace':
            active=c.active()
            c.store.dispatch('endurance_adjust',{'request_id':'target','mode':'pace','target_seconds':720,'distance_m':MILE,
                'enrollment_id':active['id'],'expected_revision':active['revision']})
            with c.store.connection() as db:
                c.store.put(db,'chat_turn','constraint',{'id':'constraint','seq':1,'status':'complete',
                    'user':'Keep my running distance at one mile for now. Adjust target times as needed.',
                    'assistant':'I’ll keep the distance at one mile and adapt the target pace from your feedback.','saved':True,'proposal':None})
                db.commit()
        worker=CardioCoach(c.store,model=c.model)
        if name=='unreviewed':count=1
        else:count=3
        for i in range(count):
            c.today=c.active()['schedule'][0]['date']
            run=c.store.dispatch('endurance_run_save',{'request_id':f'run-{i}','date':c.today,'distance_m':MILE,'moving_seconds':850+i*45})
            if name=='hills':
                with c.store.connection() as db:
                    run['elevation_m']=[5,90,120][i];c.store.put(db,'endurance_activity',run['id'],run);db.commit()
            if name!='unreviewed':
                r=c.active()['attempts'][-1]
                c.store.dispatch('endurance_feedback',{'request_id':f'review-{i}','id':r['id'],'expected_revision':r['revision'],
                    'completion':'completed','continuous':True,'difficulty':1 if name in ('struggling','pain','pace') else 3,'pain':name=='pain' and i==count-1})
        old=copy.deepcopy(c.active());other=c.unrelated_records()
        print(name+': requesting automatic review without a user message',flush=True)
        worker.drain_one(c.store,'owner',now=time.time()+60)
        with c.store.connection() as db:
            job=c.store.get(db,KIND,'current');turns=c.store.all(db,'chat_turn');reviews=c.store.all(db,'endurance_coach_review')
        a=c.active()
        result={'scenario':name,'model_reply':c.raw_reply,'status':job['status'],'before_distance_m':old['progression']['distance_m'],
                'after_distance_m':a['progression']['distance_m'],'before_repetitions':old['progression']['required_runs'],
                'after_repetitions':a['progression']['required_runs'],'assistant_updates':sum(t.get('source')=='cardio-coach' for t in turns),
                'pace_targets':a.get('pace_targets'),
                'validation_error':job.get('validation_error')}
        results.append(result)
        assert job['status']=='complete',result
        assert a['id']==old['id'] and a['attempts']==old['attempts'] and a['original_schedule']==old['original_schedule'],result
        assert c.unrelated_records()==other,result
        if name=='struggling':
            assert a['progression']['distance_m']<old['progression']['distance_m'],result
            assert result['assistant_updates']==1,result
        elif name=='unreviewed':assert a==old and not result['assistant_updates'],result
        elif name=='pain':assert a['paused'] and a['schedule']==[],result
        elif name=='pace':
            assert a['progression']['distance_m']==MILE,result
            # Returning to the learned target is as valid as saving a fixed pace.
            assert a['schedule'][0]['prescription']['pace_target']['seconds_per_m']*MILE>720,result
            assert result['assistant_updates']==1,result
        else:assert a['progression']['distance_m']<=old['progression']['distance_m']*1.1+.01,result
        result['passed']=True;print(name+': PASS',flush=True)
    finally:c.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ssh-host',required=True);p.add_argument('--container',required=True);p.add_argument('--connection-account',required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--scenario',choices=['struggling','comfortable','unreviewed','pain','pace','hills'],action='append')
    args=p.parse_args();results=[];failed=[]
    for name in args.scenario or ['struggling','comfortable','unreviewed','pain','pace','hills']:
        try:run_case(args,name,results)
        except Exception as e:failed.append(name);results.append({'scenario':name,'passed':False,'error':str(e)});print(name+': FAIL '+str(e)[:500],flush=True)
        finally:args.output.write_text(json.dumps(results,indent=2)+'\n')
    if failed:raise SystemExit('Failed: '+', '.join(failed))


if __name__=='__main__':main()
