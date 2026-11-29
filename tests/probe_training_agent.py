"""Opt-in real-agent smoke test. Uses a temporary synthetic database, never owner records.
Run inside the service environment with its configured model connection.
"""
import tempfile,json
from pathlib import Path
from grocery import Store
from chat import Chat
from uuid import uuid4
with tempfile.TemporaryDirectory(prefix='sunday-training-probe-') as d:
 s=Store(Path(d)/'synthetic.sqlite')
 def call(action,**a):return s.dispatch(action,{'request_id':str(uuid4()),**a})
 call('settings',chat_auto_save=True)
 movements=s.dispatch('movements')
 for name,movement in [('Push','Bench Press (Barbell)'),('Pull','Seated Row (Cable)')]:
  m=next(m for m in movements if m['name']==movement)
  call('routine_save',name=name,sets=[{'exercise':m['name'],'movement_id':m['id'],'exercise_group':name,'weight':100,'weight_unit':'lb','reps':8-i,'rest_seconds':120} for i in range(3)])
 c=Chat(s,'owner')
 result=c.send(str(uuid4()),'Create a three-day repeating program called Test cycle: Push, Pull, then rest. Make it active starting at Pull today. Use my existing templates unchanged.')
 t=s.dispatch('training')
 assert result.get('saved'),result.get('assistant')
 assert len(t['programs'])==1 and t['programs'][0]['mode']=='cycle'
 assert len(t['programs'][0]['steps'])==3 and t['programs'][0]['steps'][2]['routine_id'] is None
 assert t['scheduled_workout']['name']=='Pull'
 assert not s.dispatch('workouts')
 print(json.dumps({'scenario':'create and activate','reply':result['assistant'],'passed':True}),flush=True)
 before={r['id']:[(x['weight'],x['reps']) for x in r['sets']] for r in t['routines']}
 result=c.send(str(uuid4()),'Improve Push by saving a simple double-progression rule in its coaching notes and changing its rest periods to 150 seconds. Never prefill a future weight; keep my last weights and reps in the fields. Leave Pull and the program alone. Keep your reply short.')
 assert result.get('saved'),result.get('assistant')
 t=s.dispatch('training');after={r['id']:[(x['weight'],x['reps']) for x in r['sets']] for r in t['routines']}
 assert after==before
 push=next(r for r in t['routines'] if r['name']=='Push')
 assert push.get('coaching_notes') and all(x['rest_seconds']==150 for x in push['sets'])
 assert not s.dispatch('workouts')
 print(json.dumps({'scenario':'progression notes and rest edit','reply':result['assistant'],'notes':push['coaching_notes'],'passed':True}),flush=True)
