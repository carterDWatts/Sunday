"""Native voice UI fixture. Disposable account, no production requests or model calls."""
import json,sys,tempfile
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit,parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from grocery import Store
from web import make_server
sandbox=tempfile.TemporaryDirectory(prefix='sunday-voice-test-')
server=make_server(Store(Path(sandbox.name)/'data.sqlite'),'127.0.0.1',18768,'http://127.0.0.1:18768','',dev=True)
Base=server.RequestHandlerClass
chat_enabled={}
chat_history={}
class Preview(Base):
 def do_GET(self):
  path=urlsplit(self.path).path
  if path=='/__test/start':
   token=server.auth.login({'username':'voice-'+uuid4().hex,'password':'synthetic-password-only'},'signup')
   server.auth.user_store(token).dispatch('settings',{'request_id':uuid4().hex,'theme':parse_qs(urlsplit(self.path).query).get('theme',['sunday'])[0]})
   chat_history[token]=[{'id':str(i),'seq':i,'status':'complete','user':'What should I eat today?','assistant':'You have a meal planned for later. '+('Keep your usual portions and adjust after training. '*10),'attachment_ids':[]} for i in range(180)] if parse_qs(urlsplit(self.path).query).get('history')==['long'] else []
   if parse_qs(urlsplit(self.path).query).get('history')==['scroll']:
    chat_history[token]=[{'id':str(i),'seq':i,'status':'complete','user':f'Question {i}','assistant':'Earlier reply. '*25,'attachment_ids':[]} for i in range(24)]
    chat_history[token][-1]['assistant']='A long reply. '*500+'\n\nEnd of the latest reply.'
   chat_enabled[token]=parse_qs(urlsplit(self.path).query).get('chat',['enabled'])[0]!='unavailable'
   self.send_response(302);self.send_header('Location','/');self.send_header('Set-Cookie',self.cookie(token));self.end_headers();return
  if path=='/api/chat':return self.send(200,{'enabled':chat_enabled.get(self.session(),True),'turns':chat_history.get(self.session(),[])})
  super().do_GET()
 def do_POST(self):
  if urlsplit(self.path).path=='/api/chat/send':return self.send(400,{'error':'Voice capture fixture: no model request was sent.'})
  super().do_POST()
server.RequestHandlerClass=Preview
print('Native voice fixture on 18768',flush=True);server.serve_forever()
