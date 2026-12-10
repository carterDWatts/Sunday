import base64
import hmac
from importlib.util import find_spec
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock
from grocery import Store
from web import Auth
from push import APNs, PushService

class PushTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Store(Path(self.temp.name)/'health.sqlite');self.auth=Auth(self.root)
        self.session=self.auth.login({'token':self.auth.issue('pair')},'pair')
        self.sender=Mock(enabled=True);self.sender.send.return_value=(200,'')
        self.push=PushService(self.root,self.sender,start=False)
        self.body={'device_id':'test-device-identifier','token':'ab'*32,'environment':'production','enabled':True}
        self.push.register(self.session,'owner',self.body)
    def tearDown(self):self.temp.cleanup()
    def complete(self,rid='one',status='complete'):
        with self.root.connection() as db:
            self.root.put(db,'chat_job',rid,{'id':rid,'status':status,'notify':True,'completed_at':int(time.time()*1000)+1})
            self.root.put(db,'chat_turn',rid,{'id':rid,'status':status})
            db.commit()
    def test_background_delivery_is_durable_and_deduplicated(self):
        self.complete();self.push.deliver();PushService(self.root,self.sender,start=False).deliver()
        self.sender.send.assert_called_once()
        self.assertEqual(self.sender.send.call_args.args[1],'one')
    def deliver_reply(self, text):
        self.push.register(self.session, 'owner', {**self.body, 'reply_delivery': 1})
        self.complete()
        with self.root.connection() as db:
            self.root.put(db, 'chat_turn', 'one', {'id': 'one', 'seq': 1, 'status': 'complete',
                          'user': 'My private question', 'assistant': text, 'result': {'private': 'unused'}})
            db.commit()
        self.push.deliver()
        device, rid, extra = self.sender.send.call_args.args
        return APNs.payload(device, rid, extra), extra

    def decrypt(self, box):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        binary = base64.b64decode(box)
        key = hmac.digest(self.session.encode(), ('sunday/chat-reply/v1/'+self.body['device_id']).encode(), 'sha256')
        return json.loads(AESGCM(key).decrypt(binary[:12], binary[12:], None))

    @unittest.skipUnless(find_spec('cryptography'), 'Requires the APNs runtime dependency cryptography')
    def test_short_reply_is_on_device_with_alert(self):
        payload, extra = self.deliver_reply('Sensitive synthetic reply')
        self.assertLessEqual(len(payload), 4096)
        self.assertNotIn(b'Sensitive synthetic reply', payload)
        self.assertNotIn(b'My private question', payload)
        self.assertNotIn('mutable-content', json.loads(payload)['aps'])
        record = self.decrypt(extra['reply_box'])
        self.assertEqual(record['account'], 'owner')
        self.assertEqual(record['turn']['assistant'], 'Sensitive synthetic reply')
        self.assertNotIn('result', record['turn'])

    @unittest.skipUnless(find_spec('cryptography'), 'Requires the APNs runtime dependency cryptography')
    def test_large_multibyte_reply_prefetch_is_complete_and_revoked_on_logout(self):
        text = 'synthetic 世' * 1800
        payload, extra = self.deliver_reply(text)
        self.assertLessEqual(len(payload), 4096)
        self.assertEqual(json.loads(payload)['aps']['mutable-content'], 1)
        ticket = extra['reply_ticket']
        self.assertIsNone(self.push.encrypted_reply('wrong'))
        self.assertEqual(self.decrypt(self.push.encrypted_reply(ticket)['reply_box'])['turn']['assistant'], text)
        self.auth.logout(self.session)
        self.assertIsNone(self.push.encrypted_reply(ticket))

    def test_device_with_older_registration_gets_id_only(self):
        self.complete()
        self.push.deliver()
        self.assertEqual(self.sender.send.call_args.args[2], {})

    def test_no_alert_for_stopped_failed_or_read_messages(self):
        for status in ['queued','running','cancelled','failed']:self.complete(status,status)
        self.complete();self.push.read(self.root,{'turn_ids':['one']});self.push.deliver();self.sender.send.assert_not_called()
    def test_logout_and_permission_disable_stop_delivery(self):
        self.push.register(self.session,'owner',{**self.body,'enabled':False});self.complete();self.push.deliver();self.sender.send.assert_not_called()
        self.push.register(self.session,'owner',self.body);self.complete();self.auth.logout(self.session);self.push.deliver();self.sender.send.assert_not_called()
    def test_account_switch_does_not_leak_previous_reply(self):
        other=self.auth.login({'username':'other','password':'long-test-password'},'signup');account=self.auth.account(other)['id']
        self.push.register(other,account,self.body);self.complete();self.push.deliver();self.sender.send.assert_not_called()
    def test_transient_failure_retries_but_bad_token_is_disabled(self):
        self.sender.send.return_value=(503,'ServiceUnavailable');self.complete();self.push.deliver();self.push.deliver();self.assertEqual(self.sender.send.call_count,1)
        with self.root.connection() as db:
            for notice in self.root.all(db,'push_notice'):notice['retry_at']=0;self.root.put(db,'push_notice',notice['id'],notice)
            db.commit()
        self.sender.send.return_value=(410,'Unregistered');self.push.deliver();self.complete('two');self.push.deliver();self.assertEqual(self.sender.send.call_count,2)
    def test_registering_same_session_again_keeps_waiting_notification(self):
        self.complete()
        time.sleep(.01)
        self.push.register(self.session, 'owner', self.body)
        self.push.deliver()
        self.sender.send.assert_called_once()

    def test_old_replies_do_not_notify_after_first_registration(self):
        self.complete()
        with self.root.connection() as db:
            job=self.root.get(db,'chat_job','one');job['completed_at']=0;self.root.put(db,'chat_job','one',job);db.commit()
        self.push.deliver();self.sender.send.assert_not_called()
