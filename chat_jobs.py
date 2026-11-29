"""Durable account-local chat jobs independent of HTTP connections."""
import threading,time
from pathlib import Path
from grocery import Store,require
from chat import Chat
class ChatJobs:
 def __init__(self,root):
  self.lock=threading.Lock();self.active=set()
  stores=[('owner',root)]+[(p.parent.name,Store(p)) for p in (Path(root.path).parent/'users').glob('*/health.sqlite')]
  for account,store in stores:
   with store.connection() as db:
    jobs=store.all(db,'chat_job')
    for job in jobs:
     if job['status'] in ('queued','running'):
      job['status']='queued';store.put(db,'chat_job',job['id'],job)
      turn=store.get(db,'chat_turn',job['id'])
      if turn and turn['status']=='pending':turn['deadline']=0;store.put(db,'chat_turn',turn['id'],turn)
    db.commit()
   for job in jobs:
    if job['status'] in ('queued','running'):self.start(store,account,job)
 def enqueue(self,store,account,body,allow_queue=False):
  rid=body.get('request_id');msg=body.get('message');photos=body.get('attachment_ids') or []
  require(isinstance(rid,str) and 0<len(rid)<=100,'Invalid message ID')
  require(isinstance(msg,str) and len(msg)<=8000 and (bool(msg.strip()) or bool(photos)),'Write a message or attach a file (up to 8,000 characters)')
  require(Chat(store,account).enabled,'Assistant not connected')
  from attachments import get
  get(store,photos)
  with self.lock:
   with store.connection() as db:
    db.execute('BEGIN IMMEDIATE');job=store.get(db,'chat_job',rid)
    if job:
     require(job['message']==msg and job['attachment_ids']==photos,'Message ID already used')
     if job['status']=='failed':job['status']='queued';store.put(db,'chat_job',rid,job)
    else:
     require(allow_queue or not any(j['status'] in ('queued','running') for j in store.all(db,'chat_job')),'Wait for the previous reply')
     job={'id':rid,'message':msg,'attachment_ids':photos,'status':'queued','started_at':int(time.time()*1000)}
     store.put(db,'chat_job',rid,job)
    db.commit()
  if job['status'] in ('queued','running','failed'):self.start(store,account,job)
  return {'id':rid,'accepted':True}
 def start(self,store,account,job):
  key=(str(store.path),job['id'])
  with self.lock:
   if any(k[0]==key[0] for k in self.active):return
   self.active.add(key)
  def work():
   try:
    job['status']='running'
    with store.connection() as db:store.put(db,'chat_job',job['id'],job);db.commit()
    Chat(store,account).send(job['id'],job['message'],job['attachment_ids'])
    job['status']='complete'
   except Exception:
    job['status']='failed'
   finally:
    with store.connection() as db:store.put(db,'chat_job',job['id'],job);db.commit()
    with self.lock:self.active.discard(key)
    with store.connection() as db:queued=[j for j in store.all(db,'chat_job') if j['status']=='queued']
    if queued:self.start(store,account,min(queued,key=lambda j:j['started_at']))
  threading.Thread(target=work,daemon=True).start()
