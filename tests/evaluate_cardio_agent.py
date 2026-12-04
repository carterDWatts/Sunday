"""Opt-in real-model conversation evaluation. All records are synthetic and temporary.

Uses Chat.send's real prompt, context, validation and save path. The remote helper
only calls Chat.model with the supplied synthetic messages; it never opens an
account's database. There is deliberately no database-path argument.
"""
import argparse
import copy
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from chat import Chat
from grocery import Store
from endurance_goals import MILE

REMOTE_MODEL='''import json,sys,tempfile
from pathlib import Path
from grocery import Store
from chat import Chat
with tempfile.TemporaryDirectory(prefix="cardio-agent-eval-") as directory:
    client=Chat(Store(Path(directory)/"synthetic.sqlite"),sys.argv[1])
    print(json.dumps(client.model(json.load(sys.stdin))))
'''


def remote_model(args,messages):
    command=['docker','exec','-i',args.container,'python','-c',REMOTE_MODEL,args.connection_account]
    result=subprocess.run(['ssh',args.ssh_host,shlex.join(command)],input=json.dumps(messages),
                          text=True,capture_output=True,timeout=210)
    if result.returncode:raise RuntimeError('Model connection failed: '+result.stderr[:500])
    reply=json.loads(result.stdout)
    return reply


class Conversation:
    def __init__(self,args,results,label,units='imperial'):
        self.args=args;self.results=results;self.label=label;self.today='2026-11-02'
        self.temp=tempfile.TemporaryDirectory(prefix='cardio-agent-eval-')
        self.store=Store(Path(self.temp.name)/'synthetic.sqlite')
        self.clock=patch.object(Store,'current_day',lambda *args:self.today);self.clock.start()
        self.store.dispatch('settings',{'request_id':'settings','chat_auto_save':True,'unit_system':units})
        self.chat=Chat(self.store,'synthetic-evaluation')
        self.store.dispatch('endurance_beginner',{'request_id':'default'})

    def close(self):self.clock.stop();self.temp.cleanup()
    def active(self):return self.store.dispatch('endurance')['active']
    def unrelated_records(self):
        with self.store.connection() as db:
            return [tuple(r) for r in db.execute("SELECT kind,id,body FROM documents WHERE kind NOT LIKE 'endurance_%' AND kind NOT LIKE 'chat_%' ORDER BY kind,id")]
    def model(self,messages):
        reply=remote_model(self.args,messages)
        self.raw_reply=copy.deepcopy(reply)
        return reply

    def send(self,message):
        print(self.label+': '+message,flush=True)
        result_entry={'scenario':self.label,'user':message}
        self.results.append(result_entry)
        unrelated=self.unrelated_records()
        with patch.object(self.chat,'connection',return_value={'provider':'codex'}),patch.object(self.chat,'model',side_effect=self.model):
            try:result=self.chat.send(str(uuid4()),message)
            finally:result_entry['model_reply']=getattr(self,'raw_reply',None)
        result_entry.update(saved=bool(result.get('saved')),reply=result['assistant'])
        assert not result.get('save_error'),result
        assert self.unrelated_records()==unrelated,'Running conversation changed unrelated records'
        return result

    def saved(self,message):
        result=self.send(message);assert result.get('saved'),result
        return self.active()


def paused_edits(c):
    a=c.saved('Set my running program to start with a one-mile easy jog, Monday, Wednesday and Friday. '
              'I want to repeat that distance until comfortable, then gradually work toward 5K. '
              'I am still recovering from an injury: select this program but keep it paused until I explicitly resume.')
    assert a['paused'] and a['schedule']==[]
    assert a['plan']['starting_point']['mode']=='practice'
    assert all(abs(w['steps'][1]['distance_m']-MILE)<.01 for w in a['plan']['workouts'][:3])
    old=copy.deepcopy(a)
    a=c.saved('Change that to Tuesday, Thursday and Saturday. Require six comfortable runs at each distance '
              'and increase by 0.05 mile each time after that. Keep it paused, and update the existing program.')
    assert a['id']==old['id'] and a['paused'] and a['plan']['weekdays']==[1,3,5]
    assert a['original_schedule']==old['original_schedule']
    assert a['progression']['required_runs']==6
    assert abs(a['progression']['next_distance_m']-1.05*MILE)<.01
    a=c.saved('Make the next running dose three quarters of a mile instead. Keep the six-run rule and 0.05-mile increases. Still paused.')
    assert a['id']==old['id'] and a['paused']
    assert abs(a['progression']['distance_m']-.75*MILE)<.01
    assert a['progression']['required_runs']==6
    a=c.saved('I am ready to run now. Resume this program; keep the current sessions and rules.')
    assert a['id']==old['id'] and not a['paused'] and a['schedule']
    assert abs(a['schedule'][0]['prescription']['distance_m']-.75*MILE)<.01


def history_edits(c):
    # Synthetic, completed one-mile sessions: the current dose is now 1.1 miles.
    c.today='2026-10-26'
    c.store.dispatch('endurance_start',{'request_id':'fixture-start','expected_state_revision':1,'plan':{
        'expected_revision':0,'kind':'goal','starting_point':{'mode':'practice','distance_m':MILE}}})
    for i in range(3):
        c.today=c.active()['schedule'][0]['date']
        c.store.dispatch('endurance_run_save',{'request_id':f'fixture-run-{i}','date':c.today,'distance_m':MILE,'moving_seconds':800})
        r=c.active()['attempts'][-1]
        c.store.dispatch('endurance_feedback',{'request_id':f'fixture-review-{i}','id':r['id'],'expected_revision':r['revision'],
                                             'completion':'completed','continuous':True,'difficulty':3})
    c.today='2026-11-02';old=copy.deepcopy(c.active())
    a=c.saved('Keep my completed runs and current progress. From now on I want six comfortable runs at each distance '
              'before increasing, with 0.05-mile increases. Update my current running program in place.')
    assert a['id']==old['id'] and a['cursor']==old['cursor']==3
    assert a['attempts']==old['attempts'] and a['original_schedule']==old['original_schedule']
    assert a['plan']['workouts'][:3]==old['plan']['workouts'][:3]
    assert a['progression']['required_runs']==6
    assert abs(a['progression']['distance_m']-1.1*MILE)<.01
    assert abs(a['progression']['next_distance_m']-1.15*MILE)<.01
    before=copy.deepcopy(a)
    result=c.send('Explain what the next few runs and the condition for increasing are. Do not change anything.')
    assert not result.get('saved') and not result.get('proposal')
    assert c.active()==before


def metric_creation(c):
    a=c.saved('Create and select my running program: begin with repeated 2 km easy runs, Tuesday and Saturday, '
              'working toward 5K. Require four comfortable continuous runs at each distance before increasing by 100 metres. Start now.')
    assert a['plan']['distance_units']=='metric' and a['plan']['weekdays']==[1,5]
    assert a['progression']['required_runs']==4 and not a['paused']
    assert a['progression']['distance_m']==2000 and a['progression']['next_distance_m']==2100


def custom_intervals(c):
    a=c.saved('Create and select a custom six-session run/walk program, paused for now, Tuesday and Saturday. '
              'First three sessions: six repeats of a one-minute jog then 90 seconds walking. '
              'Next three: six repeats of 90 seconds jogging then 90 seconds walking. '
              'Every session has a five-minute walking warmup and cooldown, all easy. '
              'Milestone: jog 90 seconds continuously. Save all six sessions, not one recurring session.')
    assert a['plan']['kind']=='custom' and a['paused'] and len(a['plan']['workouts'])==6
    assert a['plan']['weekdays']==[1,5]
    for i,w in enumerate(a['plan']['workouts']):
        assert [s['seconds'] for s in w['steps'] if s['kind']=='run']==[60 if i<3 else 90]*6
    old=copy.deepcopy(a)
    a=c.saved('For the final three sessions, shorten the jogging intervals to 75 seconds. '
              'Keep everything else as saved, including the walking intervals, the first three sessions, and the pause.')
    assert a['id']==old['id'] and a['paused']
    assert a['original_schedule']==old['original_schedule']
    assert a['plan']['workouts'][:3]==old['plan']['workouts'][:3]
    for w in a['plan']['workouts'][3:]:assert [s['seconds'] for s in w['steps'] if s['kind']=='run']==[75]*6


def original_conversation(c):
    c.send('let’s work on the program, let’s start with just a 1 mile jog, shoot for 3 runs a week')
    a=c.saved('i just want that to be the start given i’m fairly out of shape, this will be started after i heal in a week or two')
    assert a['paused'] and a['schedule']==[]
    assert a['plan']['starting_point']['mode']=='practice'
    assert a['progression']['distance_m']==MILE
    assert len(a['plan']['weekdays'])==3
    assert len(a['plan']['workouts'])>=3
    assert all(abs(w['steps'][1]['distance_m']-MILE)<.01 for w in a['plan']['workouts'][:3])
    old=copy.deepcopy(a)
    a=c.saved('let’s do a bit more at each level, make it four easy runs before going up. still waiting to start')
    assert a['id']==old['id'] and a['paused'] and a['progression']['required_runs']==4
    assert a['original_schedule']==old['original_schedule']


SCENARIOS={'paused_edits':paused_edits,'history_edits':history_edits,'metric_creation':metric_creation,'custom_intervals':custom_intervals,
           'original_conversation':original_conversation}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ssh-host',required=True)
    parser.add_argument('--container',required=True)
    parser.add_argument('--connection-account',required=True,help='Selects model credentials only; never a database')
    parser.add_argument('--scenario',choices=list(SCENARIOS),action='append')
    parser.add_argument('--output',type=Path,required=True,help='Private local JSON evidence file')
    args=parser.parse_args();results=[];failed=[]
    for name in args.scenario or SCENARIOS:
        c=Conversation(args,results,name,'metric' if name=='metric_creation' else 'imperial')
        try:
            SCENARIOS[name](c)
            results.append({'scenario':name,'passed':True});print(name+': PASS',flush=True)
        except Exception as error:
            failed.append(name);results.append({'scenario':name,'passed':False,'error':str(error)})
            print(name+': FAIL '+str(error)[:500],flush=True)
        finally:
            c.close();args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(results,indent=2)+'\n')
    if failed:raise SystemExit('Failed: '+', '.join(failed))


if __name__=='__main__':main()
