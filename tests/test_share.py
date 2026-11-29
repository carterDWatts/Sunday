import base64,http.client,json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store
from web import make_server
from chat import Chat
from chat_jobs import ChatJobs
from share import receive

IMAGE={'mime':'image/png','data':base64.b64encode(b'\x89PNG\r\n\x1a\nshare-test').decode()}
class ShareTest(unittest.TestCase):
 def test_retired_sharing_is_not_exposed(self):
  with tempfile.TemporaryDirectory() as d:
   root=Store(Path(d)/'health.sqlite');server=make_server(root,'127.0.0.1',0,'https://sunday.test','admin-secret')
   t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
   try:
    for path in ['/api/share/key','/api/share/incoming']:
     c=http.client.HTTPConnection('127.0.0.1',server.server_port)
     c.request('POST',path,'{}',{'Content-Type':'application/json'})
     r=c.getresponse();self.assertEqual(r.status,410);r.read();c.close()
    c=http.client.HTTPConnection('127.0.0.1',server.server_port)
    c.request('GET','/share-with-sunday.shortcut');r=c.getresponse();self.assertEqual(r.status,404);r.read();c.close()
   finally:server.shutdown();server.server_close()
 def test_share_waits_for_existing_chat_and_retries_once(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'health.sqlite');jobs=ChatJobs(s);started=threading.Event();release=threading.Event();calls=[]
   def model(*args):
    calls.append(1)
    if len(calls)==1:started.set();release.wait(3)
    return {'message':'Done','proposal':None}
   with patch.object(Chat,'connection',return_value={'name':'test'}),patch.object(Chat,'model',side_effect=model):
    jobs.enqueue(s,'owner',{'request_id':'first','message':'First'})
    self.assertTrue(started.wait(1))
    result=receive(s,'owner',jobs,IMAGE);receive(s,'owner',jobs,IMAGE)
    with s.connection() as db:self.assertEqual(s.get(db,'chat_job',result['id'])['status'],'queued')
    self.assertEqual(len(calls),1);release.set()
    for _ in range(200):
     with s.connection() as db:job=s.get(db,'chat_job',result['id'])
     if job['status']=='complete':break
     time.sleep(.01)
    self.assertEqual(job['status'],'complete');self.assertEqual(len(calls),2)
