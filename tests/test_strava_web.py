import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from grocery import Store
from strava_sync import StravaSync, save_private
from web import make_server


class StravaWebTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.config=self.root/'strava.local.json'
        save_private(self.config,{'account_id':'owner','athlete_id':42,'client_id':'test',
          'client_secret':'test-secret','access_token':'test-access','refresh_token':'test-refresh',
          'expires_at':time.time()+3600,'webhook_key':'w'*40,'verify_token':'v'*40,'subscription_id':99})
        self.store=Store(self.root/'health.sqlite')
        with patch.dict('os.environ',{'SUNDAY_STRAVA_CONFIG_FILE':str(self.config)}),patch.object(StravaSync,'start'):
            self.server=make_server(self.store,'127.0.0.1',0,'https://sunday.test','')
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.owner=self.server.auth.login({'token':self.server.auth.issue('pair')},'pair')
        self.other=self.server.auth.login({'username':'second','password':'long test password'},'signup')
        self.webhook=self.server.strava.webhook_path()

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.temp.cleanup()

    def call(self,path,body=None,token=None,origin='https://sunday.test',ctype='application/json'):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port)
        headers={'Content-Type':ctype}
        if origin:headers['Origin']=origin
        if token:headers['Cookie']='__Host-sunday='+token
        conn.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),headers)
        response=conn.getresponse();status=response.status;raw=response.read();conn.close()
        return status,json.loads(raw)

    def event(self,**changes):
        return {'subscription_id':99,'owner_id':42,'object_type':'activity','object_id':123,'aspect_type':'create',**changes}

    def test_connection_data_is_authenticated_and_account_scoped(self):
        self.assertEqual(self.call('/api/strava')[0],401)
        self.assertEqual(self.call('/api/strava',token=self.other)[1],{'available':False})
        status,data=self.call('/api/strava',token=self.owner)
        self.assertEqual(status,200);self.assertTrue(data['connected'])
        self.assertNotIn('test-secret',json.dumps(data))
        status,state=self.call('/api/state',token=self.owner)
        self.assertEqual(status,200);self.assertTrue(state['strava']['connected'])

    def test_sync_checks_origin_and_expected_account(self):
        self.assertEqual(self.call('/api/strava/sync',{'account_id':'owner'},self.owner,origin='https://elsewhere.test')[0],403)
        self.assertEqual(self.call('/api/strava/sync',{'account_id':'owner'},self.other)[0],400)
        self.assertEqual(self.call('/api/strava/sync',{},self.owner)[0],400)
        self.assertEqual(self.call('/api/strava/sync',{'account_id':'owner'},self.owner)[0],202)

    def test_webhook_acknowledges_without_network_or_session(self):
        with patch('strava_sync.request_json',side_effect=AssertionError('Webhook handler must not call Strava')):
            status,response=self.call(self.webhook,self.event(),origin=None)
        self.assertEqual((status,response),(200,{'received':True}))
        self.assertTrue(self.server.strava.view('owner')['syncing'])
        self.assertEqual(self.call(self.webhook,self.event(subscription_id=100),origin=None)[0],400)
        self.assertEqual(self.call(self.webhook,self.event(),origin=None,ctype='text/plain')[0],400)

    def test_verification_and_wrong_secret_paths(self):
        query='?hub.mode=subscribe&hub.verify_token='+'v'*40+'&hub.challenge=sample'
        self.assertEqual(self.call(self.webhook+query,origin=None),(200,{'hub.challenge':'sample'}))
        self.assertEqual(self.call(self.webhook+'?hub.mode=subscribe&hub.verify_token=no&hub.challenge=sample')[0],403)
        self.assertEqual(self.call('/integrations/strava/webhook/wrong',self.event(),origin=None)[0],403)
        self.assertEqual(self.call('/integrations/strava/webhook/wrong'+query,origin=None)[0],404)


if __name__=='__main__':unittest.main()
