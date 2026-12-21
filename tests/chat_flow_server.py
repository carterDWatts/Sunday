"""Synthetic chat fixture shared by browser and real WKWebView UI tests."""
import argparse
import base64
import struct
import zlib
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
    gates={};sessions={};failed_once=set();offline_accounts=set();history_outages=set()
    def model(self,messages,images=None):
        history_outages.discard(self.account_id)
        message=messages[-1]['content']
        if message=='Fix my split':
            return {'message':'The east lane split was two seconds slow.', 'proposal':{
                'action':'account_sql','args':{'statements':["UPDATE pool_splits SET seconds=seconds-2 WHERE lane='East'"]}}}
        if message.startswith('Timeout once ') and message not in failed_once:
            failed_once.add(message)
            raise TimeoutError()
        if message.startswith('Hold until closed '):
            if not gates.setdefault(message,threading.Event()).wait(180):
                raise TimeoutError('Test did not release the reply after closing the app')
        elif message.startswith('Hold'):
            event=gates.setdefault(message,threading.Event())
            for _ in range(600):
                self.check_cancelled()
                if event.wait(.05):break
        elif message.startswith('Background'):
            time.sleep(12 if message.startswith('Background terminated') else 8)
        if message.startswith(('Background push offline ', 'Background terminated push offline ')):
            offline_accounts.add(self.account_id)
            suffix = ('\n\n' + 'Long synthetic reply. ' * 240 + '\n\nEnd of the cached reply.') if 'terminated' in message else ''
            return {'message': 'Reply: '+message+suffix, 'proposal': None}
        return {'message':'Reply: '+message,'proposal':None}
    Chat.model=model
    base=server.RequestHandlerClass
    class Handler(base):
        def do_GET(self):
            parsed=urlsplit(self.path);q=parse_qs(parsed.query)
            if parsed.path in ('/api/chat', '/api/state'):
                account = server.auth.account(self.session())
                if parsed.path=='/api/chat' and account and account['id'] in history_outages:
                    return self.send(503, {'error':'Synthetic history outage until first send'})
                if account and account['id'] in offline_accounts:
                    return self.send(503, {'error': 'Synthetic offline notification test'})
            if parsed.path=='/__test/start':
                fixture=q.get('test',[None])[0]
                if fixture and fixture.startswith('shell-offline-') and fixture in sessions:
                    if server.auth.account(sessions[fixture])['id'] in offline_accounts:
                        self.close_connection = True
                        return
                if fixture:
                    if fixture not in sessions:sessions[fixture]=server.auth.login({'username':fixture,'password':'synthetic-fixture-password'},'signup')
                    token=sessions[fixture]
                else:token=server.auth.login({'token':server.auth.issue('pair')},'pair')
                account_store=server.auth.user_store(token)
                if fixture and fixture.startswith('sql-review-'):
                    with account_store.connection() as db:
                        db.executescript("""CREATE TABLE IF NOT EXISTS pool_splits(id TEXT PRIMARY KEY,lane TEXT,seconds REAL);
                            INSERT OR IGNORE INTO pool_splits VALUES('First length','East',42);""")
                    account_store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
                if fixture and fixture.startswith('history-outage-'):
                    history_outages.add(server.auth.account(token)['id'])
                account_store.dispatch('settings',{'request_id':str(time.time()),'theme':q.get('theme',['sunday'])[0]})
                if fixture=='native-push':
                    with account_store.connection() as db:
                        for i in range(20):
                            turn_id='history-'+str(i)
                            account_store.put(db,'chat_turn',turn_id,{'id':turn_id,'seq':i+1,'user':'Earlier question','assistant':'Earlier reply. '*24,'status':'complete','attachment_ids':[]})
                        db.commit()
                if fixture and fixture.startswith('native-photos'):
                    import attachments
                    width,height=600,900
                    def chunk(kind,data):
                        return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data)&0xffffffff)
                    pixels=b''.join(b'\0'+bytes((158,200,211))*width for _ in range(height))
                    raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(pixels))+chunk(b'IEND',b'')
                    photo=attachments.upload(account_store,{'mime':'image/png','data':base64.b64encode(raw).decode()})
                    with account_store.connection() as db:
                        account_store.put(db,'chat_turn','photo-fixture',{'id':'photo-fixture','seq':1,'user':'Photo test','assistant':'Photo received.','status':'complete','attachment_ids':[photo['id']]});db.commit()

                return self.redirect('/',[self.cookie(token)])
            if parsed.path=='/__test/release':
                message=q.get('message',[''])[0]
                gates.setdefault(message,threading.Event()).set()
                if q.get('fixture')==['native-terminated']:
                    fixture_store=server.auth.user_store(sessions['native-terminated'])
                    deadline=time.monotonic()+10
                    while time.monotonic()<deadline:
                        with fixture_store.connection() as db:
                            if any(t.get('user')==message and t.get('status')=='complete'
                                   for t in fixture_store.all(db,'chat_turn')):
                                break
                        time.sleep(.05)
                    else:return self.send(504,{'error':'Reply did not finish while the app was closed'})
                return self.send(200,{'ok':True})
            if parsed.path=='/__test/status':
                return self.send(200,Chat(store,'owner').history())
            return super().do_GET()
    server.RequestHandlerClass=Handler
    print('Synthetic chat server on '+str(args.port)+' database '+str(store.path),flush=True)
    try:server.serve_forever()
    finally:server.push.close();server.server_close();temp.cleanup()

if __name__=='__main__':main()
