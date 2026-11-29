"""Synthetic chat fixture shared by browser and real WKWebView UI tests."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grocery import Store
from chat import Chat
from web import make_server


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=18799);args=parser.parse_args()
    temp=tempfile.TemporaryDirectory(prefix='sunday-chat-flows-')
    store=Store(Path(temp.name)/'health.sqlite')
    server=make_server(store,'127.0.0.1',args.port,'http://127.0.0.1:'+str(args.port),'test',dev=True)
    Chat.connection=lambda self:{'name':'Synthetic chat'}
    gates={};sessions={}
    def model(self,messages,images=None):
        message=messages[-1]['content']
        if message.startswith('Hold'):
            event=gates.setdefault(message,threading.Event())
            for _ in range(600):
                self.check_cancelled()
                if event.wait(.05):break
        elif message.startswith('Background'):
            time.sleep(12 if message.startswith('Background terminated') else 8)
        return {'message':'Reply: '+message,'proposal':None}
    Chat.model=model
    base=server.RequestHandlerClass
    class Handler(base):
        def do_GET(self):
            parsed=urlsplit(self.path);q=parse_qs(parsed.query)
            if parsed.path=='/__test/start':
                fixture=q.get('test',[None])[0]
                if fixture:
                    if fixture not in sessions:sessions[fixture]=server.auth.login({'username':fixture,'password':'synthetic-fixture-password'},'signup')
                    token=sessions[fixture]
                else:token=server.auth.login({'token':server.auth.issue('pair')},'pair')
                account_store=server.auth.user_store(token)
                account_store.dispatch('settings',{'request_id':str(time.time()),'theme':q.get('theme',['sunday'])[0]})
                return self.redirect('/',[self.cookie(token)])
            if parsed.path=='/__test/release':
                gates.setdefault(q.get('message',[''])[0],threading.Event()).set()
                return self.send(200,{'ok':True})
            if parsed.path=='/__test/status':
                return self.send(200,Chat(store,'owner').history())
            return super().do_GET()
    server.RequestHandlerClass=Handler
    print('Synthetic chat server on '+str(args.port)+' database '+str(store.path),flush=True)
    try:server.serve_forever()
    finally:server.push.close();server.server_close();temp.cleanup()

if __name__=='__main__':main()
