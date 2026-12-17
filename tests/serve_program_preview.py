"""Real program API and web UI backed only by disposable synthetic accounts."""
import json
import sys
import tempfile
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grocery import Store, ROOT
from web import make_server

sandbox = tempfile.TemporaryDirectory(prefix='sunday-program-test-')
store = Store(Path(sandbox.name) / 'health.sqlite')
port = int(sys.argv[1]) if len(sys.argv)>1 else 18767
server = make_server(store, '127.0.0.1', port, f'http://127.0.0.1:{port}', '', dev=True)
Base = server.RequestHandlerClass
class Preview(Base):
 offline=False
 def do_POST(self):
  if Preview.offline:self.close_connection=True;return
  return super().do_POST()
 def do_GET(self):
  if urlsplit(self.path).path=='/__test/network':
   Preview.offline=parse_qs(urlsplit(self.path).query).get('offline')==['1']
   self.send_response(200);self.end_headers();self.wfile.write(b'ok');return
  if Preview.offline:self.close_connection=True;return
  if urlsplit(self.path).path != '/__test/start':
   return super().do_GET()
  token=server.auth.login({'username':'test-'+uuid4().hex,'password':'synthetic-password-only'},'signup')
  account=server.auth.user_store(token)
  def call(action,**args):return account.dispatch(action,{'request_id':str(uuid4()),**args})
  call('catalogue_import',catalogue=json.loads((ROOT/'tests/fixtures/catalogue.json').read_text()))
  call('settings',theme=parse_qs(urlsplit(self.path).query).get('theme',['sunday'])[0],timezone='America/Los_Angeles')
  if parse_qs(urlsplit(self.path).query).get('strength')==['1']:
   from datetime import date,timedelta
   with account.connection() as db:today=date.fromisoformat(account.current_day(db))
   for days,weight in [(2,90),(1,100)]:
    day=(today-timedelta(days=days)).isoformat()
    call('health_log',date=day,weight_lb=150)
    call('workout_save',session_id=str(uuid4()),expected_revision=0,date=day,activity='Strength fixture '+str(days),sets=[{'exercise':name,'weight':weight,'weight_unit':'kg','reps':6} for name in ['Bench Press (Barbell)','Squat (Barbell)','Deadlift (Barbell)','Iso-Lateral Bench Press (Machine)','Incline Bench Press (Barbell)','Lateral Raise (Cable)']])
  routines=[call('routine_save',id=rid,name=name,sets=[{'exercise':'Bench Press (Barbell)' if parse_qs(urlsplit(self.path).query).get('volume')==['1'] else 'Bench Press','weight':100,'weight_unit':'lb','reps':8,'rest_seconds':120}]) for rid,name in [('push','Push'),('pull','Pull'),('legs','Legs')]]
  if parse_qs(urlsplit(self.path).query).get('preview')==['1']:
   routines[0]=call('routine_save',id='push',name='Push',expected_revision=1,sets=[
    dict(exercise=name,exercise_group=name,weight=w,weight_unit='lb',reps=r,set_type=kind,
         rep_range=dict(min=target[0],max=target[1],increment=5,unit='lb') if target else None)
    for name,target,values in [
     ('Bench Press',(8,12),[(45,15,'warmup'),(135,10,'normal'),(135,9,'normal'),(135,8,'normal')]),
     ('Seated Row',(10,12),[(120,12,'normal'),(110,11,'normal'),(100,10,'drop')]),
     ('Lateral Raise',None,[(16.25,10,'normal')]*3),
     ('Decline Crunch',(12,12),[(0,12,'failure')]),
     ('Band Pull Apart',None,[(5,20,'warmup')])]
    for w,r,kind in values])
  if parse_qs(urlsplit(self.path).query).get('zero')==['1']:
   crunch=next(m for m in call('movements') if m['name']=='Decline Crunch')
   routines[0]=call('routine_save',id='push',name='Core',expected_revision=1,sets=[
    dict(exercise=crunch['name'],movement_id=crunch['id'],weight=10,weight_unit='lb',reps=8,rest_seconds=0)])
  if parse_qs(urlsplit(self.path).query).get('records')==['1']:
   from datetime import date,timedelta
   with account.connection() as db:today=date.fromisoformat(account.current_day(db))
   call('workout_save',session_id='record-baseline',expected_revision=0,date=(today-timedelta(days=1)).isoformat(),activity='Prior bench workout',sets=[{'exercise':'Bench Press','set_number':i+1,'weight':100,'weight_unit':'lb','reps':8} for i in range(3)])
   r=routines[0]
   routines[0]=call('routine_save',id=r['id'],name=r['name'],expected_revision=r['revision'],sets=[{'exercise':'Bench Press','exercise_group':'bench','weight':110,'weight_unit':'lb','reps':10,'rest_seconds':120} for _ in range(3)])
  if parse_qs(urlsplit(self.path).query).get('precision')==['1']:
   from datetime import date,timedelta
   with account.connection() as db:today=date.fromisoformat(account.current_day(db))
   call('health_log',date=today.isoformat(),weight_lb=152.25)
   call('food_log',event_id='precision-food',date=today.isoformat(),description='Precision fixture',calories=746.67,protein_g=56.67)
   call('scan_save',id='precision-scan',day=today.isoformat(),total_mass_lb=152.25,lean_mass_lb=120.75,body_fat_fraction=.1855,bmd_g_cm2=1.27)
   r=routines[0]
   routines[0]=call('routine_save',id=r['id'],name=r['name'],expected_revision=r['revision'],sets=[{'exercise':'Bench Press','exercise_group':'bench','weight':weight,'weight_unit':'lb','reps':12,'rest_seconds':120} for weight in [31.25,28.75,26.25]])
   w=call('training_session',mode='start',routine_id=r['id'])
   for row in w['sets']:row['completed']=True
   call('training_session',**{**w,'date':(today-timedelta(days=1)).isoformat()},mode='finish',expected_revision=w['revision'])
  if parse_qs(urlsplit(self.path).query).get('menus')==['1']:
   rows=[{'exercise':name,'exercise_group':'g'+str(i),'weight':100,'weight_unit':'lb','reps':8,'rest_seconds':120} for i,name in enumerate(['Bench Press','Row','Curl','Squat','Lateral Raise','Leg Press']) for _ in range(4)]
   routines[0]=call('routine_save',id='push',name='Push',expected_revision=1,sets=rows)
  if parse_qs(urlsplit(self.path).query).get('rest')==['1']:
   r=routines[0];rows=[{**r['sets'][0],'exercise_group':'bench','client_set_id':'bench'+str(n),'rest_seconds':12} for n in range(3)]
   if parse_qs(urlsplit(self.path).query).get('backgroundBell')==['1']:rows[0]['rest_seconds']=35
   routines[0]=call('routine_save',id=r['id'],name=r['name'],expected_revision=r['revision'],sets=rows)
  if parse_qs(urlsplit(self.path).query).get('previous')==['1']:
   from datetime import date,timedelta
   with account.connection() as db:today=date.fromisoformat(account.current_day(db))
   for i in [0,1]:
    r=routines[i];rows=[{**r['sets'][0],'exercise_group':r['id']+'-bench','tracking_type':'weight_reps','client_set_id':r['id']+str(n)} for n in range(3)]
    routines[i]=call('routine_save',id=r['id'],name=r['name'],expected_revision=r['revision'],sets=rows)
   for rid,days,values in [('push',3,[(200,8),(170,7),(160,10)]),('pull',2,[(180,7),(180,9),(150,7)]),('push',1,[(120,12),(110,11),(100,10)])]:
    w=call('training_session',mode='start',routine_id=rid)
    for row,(weight,reps) in zip(w['sets'],values):row.update(weight=weight,reps=reps,completed=True)
    # A one-off warm-up in the PR session and in the latest session never changes Push's template.
    if rid=='push':
     w['sets'].insert(0,{**w['sets'][0],'client_set_id':'warmup-'+str(days),'set_type':'warmup','weight':50,'reps':5,'completed':days==3})
    call('training_session',**{**w,'date':(today-timedelta(days=days)).isoformat()},mode='finish',expected_revision=w['revision'])
   push=routines[0]
   routines[0]=call('routine_save',id=push['id'],name=push['name'],expected_revision=push['revision'],
                    sets=[{**row,'exercise_group':'rebuilt-bench'} for row in push['sets']])
  if parse_qs(urlsplit(self.path).query).get('order')==['1']:
   rows=[]
   for name,group,weights in [('Bench Press','bench',[90,100,110]),('Seated Row','row',[70,80]),('Lateral Raise','raise',[20])]:
    for i,weight in enumerate(weights):
     rows.append({'exercise':name,'exercise_group':group,'client_set_id':group+str(i),'weight':weight,'weight_unit':'lb','reps':8+i,'rest_seconds':90+i*10,'set_type':'warmup' if group=='bench' and i==0 else 'drop' if group=='bench' and i==2 else 'normal','superset_id':'pair' if group in ('bench','row') else None})
   routines[0]=call('routine_save',id='push',name='Push',expected_revision=1,sets=rows)
  if parse_qs(urlsplit(self.path).query).get('progression')==['1']:
   r=routines[0];rows=[{**r['sets'][0],'exercise_group':'bench','reps':12,'rep_range':{'min':8,'max':12,'increment':5,'unit':'lb'}} for _ in range(3)]
   routines[0]=call('routine_save',id=r['id'],name=r['name'],sets=rows,expected_revision=r['revision'])
   w=call('training_session',mode='start',routine_id=r['id'])
   for row in w['sets']:row['completed']=True
   call('training_session',**w,mode='finish',expected_revision=w['revision'])
  steps=[{'routine_id':r['id']} for r in routines]
  call('program_save',name='Push / Pull / Legs',mode='cycle',steps=steps+[{'routine_id':None}])
  timed=parse_qs(urlsplit(self.path).query).get('timed')==['1']
  flexible=call('program_save',name='Flexible training',mode='flexible',steps=steps,weekly_target=4,reset_days=7 if timed else None)
  if timed:
   from datetime import date,timedelta
   with account.connection() as db:current=date.fromisoformat(account.current_day(db))
   anchor=(current-timedelta(days=(current.weekday()+1)%7)).isoformat() if parse_qs(urlsplit(self.path).query).get('sunday')==['1'] else current.isoformat()
   call('program_activate',program_id=flexible['id'],program_revision=flexible['revision'],expected_revision=0,reset_anchor_date=anchor)
   if parse_qs(urlsplit(self.path).query).get('volume')==['1']:
    for routine in routines[:2]:
     call('workout_save',session_id=str(uuid4()),expected_revision=0,date=anchor,activity=routine['name'],sets=[{**routine['sets'][0],'exercise':'Bench Press (Barbell)','set_type':kind} for kind in ['warmup','normal','drop']])
    current_state=call('training')['program_state']
    call('program_activate',program_id=flexible['id'],program_revision=flexible['revision'],expected_revision=current_state['revision'],reset_anchor_date=anchor,completed_indices=[0,1],start_index=2)
  if parse_qs(urlsplit(self.path).query).get('paths')==['1']:
   branch=call('program_save',name='Shared then split',mode='flexible',reset_days=7,steps=[{'routine_id':'push'},{'paths':[{'id':'combined','name':'Combined','steps':[{'routine_id':'pull'}]},{'id':'split','name':'Split','steps':[{'routine_id':'pull'},{'routine_id':'legs'}]}]}])
   state=call('training')['program_state']
   call('program_activate',program_id=branch['id'],program_revision=branch['revision'],expected_revision=state['revision'],start_index=1,completed_indices=[0])
  with account.connection() as db:day=account.current_day(db)
  call('plan_slot',date=day,slot='dinner',recipe_id='1',servings=1,status='planned',expected_slot=None)
  self.send_response(302);self.send_header('Location','/');self.send_header('Set-Cookie',self.cookie(token));self.end_headers()
server.RequestHandlerClass=Preview
print(f'Synthetic program test server ready on {port}',flush=True)
server.serve_forever()
