"""Disposable accounts and recordings for browser and iPhone WebView verification."""
import os,sys,tempfile,time
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from uuid import uuid4
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from grocery import Store
from web import make_server

def main():
    port=int(sys.argv[1]) if len(sys.argv)>1 else 18803
    with tempfile.TemporaryDirectory(prefix='sunday-endurance-flows-') as root:
        os.environ['SUNDAY_STRAVA_CONFIG_FILE']=str(Path(root)/'absent.json')
        server=make_server(Store(Path(root)/'health.sqlite'),'127.0.0.1',port,f'http://127.0.0.1:{port}','',dev=True)
        base=server.RequestHandlerClass
        class Handler(base):
            def do_GET(self):
                parsed=urlsplit(self.path);q=parse_qs(parsed.query)
                if parsed.path=='/__test/fresh':
                    return self.send(200,b'<script src="/__test/reset.js"></script>','text/html; charset=utf-8')
                if parsed.path=='/__test/reset.js':
                    # Only this disposable origin: native tests must inspect today's assets.
                    return self.send(200,b"(async()=>{for(const r of await navigator.serviceWorker.getRegistrations())await r.unregister();for(const k of await caches.keys())await caches.delete(k);location.replace('/__test/start'+location.search)})()",'text/javascript; charset=utf-8')
                if parsed.path=='/__test/start':
                    today=datetime.now(ZoneInfo('America/New_York')).date()
                    token=server.auth.login({'username':'test'+uuid4().hex[:12],'password':'disposable test password'},'signup');store=server.auth.user_store(token)
                    store.dispatch('settings',{'request_id':'settings','timezone':'America/New_York','theme':q.get('theme',['sunday'])[0],'unit_system':q.get('units',['metric'])[0]})
                    if 'pace' in q:
                        store.dispatch('endurance_run_save',{'request_id':'pace-seed','date':(today-timedelta(days=1)).isoformat(),'distance_m':3218.688,'moving_seconds':1200,'continuous':True,'intensity':'easy'})
                    if 'lifting' in q:
                        routine=store.dispatch('routine_save',{'request_id':'routine','id':'upper','name':'Upper body','sets':[{'exercise':'Seated Row','weight':40,'weight_unit':'kg','reps':8}]})
                        program=store.dispatch('program_save',{'request_id':'program','name':'Strength','mode':'flexible','steps':[{'routine_id':routine['id']}]})
                        store.dispatch('program_activate',{'request_id':'activate-lifting','program_id':program['id'],'program_revision':program['revision'],'expected_revision':0})
                    if 'goal' in q:
                        day=today.weekday();point={'mode':q.get('starting',['new'])[0]}
                        if point['mode'] in ('distance','practice'):point['distance_m']=float(q.get('distance_m',['1609.344'])[0])
                        store.dispatch('endurance_start',{'request_id':'goal','expected_state_revision':0,'paused':q.get('paused',['0'])[0]=='1',
                            'start_date':(today-timedelta(days=int(q.get('backdate',['0'])[0]))).isoformat(),'plan':{
                            'expected_revision':0,'kind':'goal','goal_type':q['goal'][0],
                            'distance_units':q.get('units',['metric'])[0],'starting_point':point,
                            'weekdays':sorted([day,(day+2)%7,(day+4)%7])}})
                    if 'active' in q:
                        day=today.weekday()
                        store.dispatch('endurance_start',{'request_id':'start','expected_state_revision':0,'plan':{'expected_revision':0,'weekdays':sorted([day,(day+2)%7,(day+4)%7])}})
                    return self.redirect('/',[self.cookie(token)])
                return super().do_GET()
        server.RequestHandlerClass=Handler
        print('Synthetic Endurance fixture on '+str(port),flush=True)
        try:server.serve_forever()
        finally:server.server_close()
if __name__=='__main__':main()
