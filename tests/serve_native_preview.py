"""Native iOS contract fixture. Only disposable accounts, never production records."""
import json, sys, tempfile, time, threading
from datetime import date,timedelta
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from grocery import Store, ROOT
from web import make_server
sandbox=tempfile.TemporaryDirectory(prefix='sunday-native-test-')
store=Store(Path(sandbox.name)/'health.sqlite')
server=make_server(store,'127.0.0.1',18769,'http://127.0.0.1:18769','',dev=True)
Base=server.RequestHandlerClass
accounts={}
class Preview(Base):
 def do_GET(self):
  path=urlsplit(self.path).path
  if path=='/__test/start':
   query=parse_qs(urlsplit(self.path).query);key=query.get('case',[str(uuid4())])[0]
   if key in accounts:token=accounts[key]
   else:
    token=server.auth.login({'username':'test-'+uuid4().hex,'password':'synthetic-password-only'},'signup');accounts[key]=token
    account=server.auth.user_store(token)
    def call(action,**args):return account.dispatch(action,{'request_id':str(uuid4()),**args})
    call('catalogue_import',catalogue=json.loads((ROOT/'tests/fixtures/catalogue.json').read_text()))
    call('settings',theme=query.get('theme',['evil-winter'])[0],timezone='America/Los_Angeles',calorie_goal=2000,protein_goal_g=120,sleep_goal_hours=8)
    watch_mode=query.get('watch',[None])[0]
    exercise='Incline single-arm dumbbell chest press' if watch_mode=='layout' else 'Bench Press'
    weight=31.25 if watch_mode=='layout' else 100
    rows=[{'exercise':exercise,'exercise_group':'bench','weight':weight,'weight_unit':'lb','reps':12,'rest_seconds':14 if watch_mode=='alert' else 120,'rep_range':{'min':8,'max':12,'increment':5,'unit':'lb'}} for _ in range(3)]
    push_name={None:'Push day','layout':'Chest, shoulders and triceps with accessories','alert':'Watch timer fixture'}.get(watch_mode,'Watch fixture press')
    routines=[call('routine_save',id=rid,name=name,sets=rows) for rid,name in [('push',push_name),('pull','Pull day'),('legs','Leg day')]]
    call('training_library',expected_revision=0,folders=[{'id':'main','name':'Training','routine_ids':['push','pull']},{'id':'other','name':'Legs','routine_ids':['legs']}])
    with account.connection() as db:today=account.current_day(db)
    if 'batch' in query:
     recipe=call('recipe_save',recipe_id='88',name='Bean soup',**{'yield':6},calories=320,protein=18,ingredients=[{'name':'Beans','quantity':6,'unit':'cup'}],instructions='Simmer.')
     yesterday=(date.fromisoformat(today)-timedelta(days=1)).isoformat()
     call('meal',event_id='pot',recipe_id=recipe['recipe_id'],prepared=6,eaten=1,date=yesterday)
    if 'rolling' in query:
     week=account.week(today)
     saturday=(date.fromisoformat(week)+timedelta(days=6)).isoformat()
     call('nutrition_target_plan',id='roll',rolling={'week_start':week,'average_calories':2000,'priority_date':saturday,'daily_calories':1950})
    if 'targets' in query:
     tomorrow=(date.fromisoformat(today)+timedelta(days=1)).isoformat()
     call('nutrition_target_plan',id='weekend',days=[{'date':today,'calorie_goal':1725,'protein_goal_g':145},
                                                  {'date':tomorrow,'calorie_goal':2000}])
    for n in range(14):
     day=(date.fromisoformat(today)-timedelta(days=13-n)).isoformat()
     call('daily_update',date=day,calories=1500+30*n,protein_g=90+2*n,weight_lb=155-.1*n,sleep_hours=7)
    call('scan_save',id='scan-1',day=(date.fromisoformat(today)-timedelta(days=30)).isoformat(),total_mass_lb=155,body_fat_fraction=.18,lean_mass_lb=120)
    call('scan_save',id='scan-2',day=today,total_mass_lb=153,body_fat_fraction=.17,lean_mass_lb=121)
    w=call('training_session',mode='start',routine_id='push')
    for row in w['sets']:row['completed']=True
    call('training_session',**{**w,'date':(date.fromisoformat(today)-timedelta(days=1)).isoformat()},mode='finish',expected_revision=w['revision'])
    program=call('program_save',id='flexible',name='Flexible training',mode='flexible',steps=[{'routine_id':r['id']} for r in routines],reset_days=7)
    if query.get('active')==['1']:
     anchor=(date.fromisoformat(today)-timedelta(days=(date.fromisoformat(today).weekday()+1)%7)).isoformat()
     call('program_activate',program_id=program['id'],program_revision=program['revision'],expected_revision=0,reset_anchor_date=anchor)
    call('plan_slot',date=today,slot='dinner',recipe_id='1',servings=1,status='planned',expected_slot=None)
    with account.connection() as db:
     account.put(db,'chat_turn','welcome',{'id':'welcome','seq':1,'user':'Hello','assistant':'Ready when you are.','status':'complete','attachment_ids':[]});db.commit()
    if query.get('watch')==['1']:
     call('training_session', mode='start', routine_id='push')
   if any(k in query for k in ('watch','targets','batch','rolling')):return self.redirect('/',[self.cookie(token)])
   return self.send(200,{'ok':True},cookie=self.cookie(token))
  return super().do_GET()
 def do_POST(self):
  if urlsplit(self.path).path!='/api/chat/send':return super().do_POST()
  if not server.auth.valid(self.session()):return self.send(401,{'error':'Sign in to continue'})
  body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));account=server.auth.user_store(self.session());rid=body['request_id']
  if 'account_id' in body and body.get('chat_context') != {'kind':'food_log'}:
   return self.send(400,{'error':'Missing Watch food context'})
  with account.connection() as db:
   if account.get(db,'chat_turn',rid):return self.send(202,{'id':rid,'accepted':True})
   row={'id':rid,'seq':len(account.all(db,'chat_turn'))+1,'user':body['message'],'attachment_ids':body.get('attachment_ids',[]),'assistant':'','status':'pending'}
   account.put(db,'chat_turn',rid,row);db.commit()
  def finish():
   time.sleep(1.5)
   with account.connection() as db:row.update(status='complete',assistant='Got it. Your message stayed in the conversation.');account.put(db,'chat_turn',rid,row);db.commit()
  threading.Thread(target=finish,daemon=True).start()
  self.send(202,{'id':rid,'accepted':True})
server.RequestHandlerClass=Preview
print('Native disposable-account fixture ready on 18769',flush=True)
server.serve_forever()
