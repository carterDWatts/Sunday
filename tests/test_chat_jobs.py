import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from chat_jobs import ChatJobs
from chat import Chat
from grocery import Store, Invalid


class ChatJobsTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/'health.sqlite')
        self.connection=patch.object(Chat,'connection',return_value={'name':'test'})
        self.connection.start()
        self.jobs=ChatJobs(self.store)
        self.release=threading.Event()

    def tearDown(self):
        self.release.set()
        self.wait()
        self.connection.stop()
        self.temp.cleanup()

    def wait(self,jobs=None):
        jobs=jobs or self.jobs
        deadline=time.monotonic()+4
        while jobs.active and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(jobs.active,'Worker did not finish')

    def enqueue(self,rid,message=None,**extra):
        return self.jobs.enqueue(self.store,'owner',{'request_id':rid,'message':message or rid,**extra})

    def history(self):
        return Chat(self.store,'owner').history()['turns']

    def test_background_queue_duplicate_submit_and_account_isolation(self):
        started=threading.Event();contexts=[]
        def model(messages):
            contexts.append(messages)
            if messages[-1]['content']=='one':started.set();self.release.wait(3)
            return {'message':'Reply '+messages[-1]['content'],'proposal':None}
        with patch.object(Chat,'model',side_effect=model) as mock:
            self.enqueue('one');self.assertTrue(started.wait(1))
            self.enqueue('one');self.enqueue('two');self.enqueue('three')
            self.assertEqual([t['status'] for t in self.history()],['pending','queued','queued'])
            self.release.set();self.wait()
        self.assertEqual([t['assistant'] for t in self.history()],['Reply one','Reply two','Reply three'])
        self.assertEqual(mock.call_count,3)
        self.assertIn('Reply one',str(contexts[1]))
        self.assertEqual(Chat(Store(Path(self.temp.name)/'other.sqlite'),'other').history()['turns'],[])

    def test_cancel_running_blocks_auto_save_and_advances_queue(self):
        self.store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
        started=threading.Event()
        def model(messages):
            if messages[-1]['content']=='one':
                started.set();self.release.wait(3)
                return {'message':'Saved','proposal':{'action':'health_log','args':{'date':'2026-11-29','weight_lb':155}}}
            return {'message':'Next reply','proposal':None}
        with patch.object(Chat,'model',side_effect=model):
            self.enqueue('one');self.assertTrue(started.wait(1));self.enqueue('two')
            self.assertEqual(self.jobs.cancel(self.store,'owner','one')['status'],'cancelled')
            self.release.set();self.wait()
        self.assertEqual(self.store.dispatch('daily',{}),[])
        self.assertEqual([t['status'] for t in self.history()],['cancelled','complete'])
        self.assertEqual(self.history()[0]['assistant'],'')

    def test_stop_queued_then_edit_resend_preserves_order(self):
        started=threading.Event();calls=[]
        def model(messages):
            calls.append(messages[-1]['content'])
            if len(calls)==1:started.set();self.release.wait(3)
            return {'message':'Done','proposal':None}
        with patch.object(Chat,'model',side_effect=model):
            self.enqueue('one');self.assertTrue(started.wait(1));self.enqueue('two')
            self.jobs.cancel(self.store,'owner','two')
            self.enqueue('edited','Changed',edit_of='two')
            self.release.set();self.wait()
        self.assertEqual(calls,['one','Changed'])
        self.assertEqual([t['user'] for t in self.history()],['one','two','Changed'])
        self.assertEqual(self.history()[1]['status'],'cancelled')

    def test_cancel_before_send_is_a_durable_tombstone(self):
        self.jobs.cancel(self.store,'owner','slow-post')
        self.assertFalse(self.enqueue('slow-post')['accepted'])
        with patch.object(Chat,'model') as model:
            restarted=ChatJobs(self.store);self.wait(restarted)
            self.assertFalse(restarted.enqueue(self.store,'owner',{'request_id':'slow-post','message':'late'})['accepted'])
        model.assert_not_called()

    def test_restart_recovers_running_and_queued_without_replaying_complete(self):
        self.wait()  # Stop the empty startup worker before seeding a simulated crash.
        with self.store.connection() as db:
            for n,status in enumerate(['complete','running','queued']):
                rid=str(n)
                self.store.put(db,'chat_job',rid,{'id':rid,'seq':n+1,'message':rid,'attachment_ids':[],'status':status,'started_at':n})
            self.store.put(db,'chat_turn','0',{'id':'0','seq':1,'status':'complete','user':'0','assistant':'Old reply'})
            self.store.put(db,'chat_turn','1',{'id':'1','seq':2,'status':'pending','user':'1','assistant':'','deadline':time.time()+100})
            db.commit()
        with patch.object(Chat,'model',return_value={'message':'Recovered','proposal':None}) as model:
            restarted=ChatJobs(self.store);self.wait(restarted)
        self.assertEqual(model.call_count,2)
        self.assertEqual([t['assistant'] for t in self.history()],['Old reply','Recovered','Recovered'])

    def test_failed_reply_does_not_block_queue_and_retries_same_id(self):
        with patch.object(Chat,'model',side_effect=[RuntimeError('offline'),{'message':'Second','proposal':None},{'message':'Retried','proposal':None}]):
            self.enqueue('one');self.enqueue('two');self.wait()
            self.assertEqual([t['status'] for t in self.history()],['failed','complete'])
            self.enqueue('one');self.wait()
        self.assertEqual(len(self.history()),2)
        self.assertEqual(self.history()[0]['assistant'],'Retried')

    def test_completed_saved_message_cannot_be_unsaved_by_stop(self):
        self.store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
        with patch.object(Chat,'model',return_value={'message':'Saved','proposal':{'action':'health_log','args':{'date':'2026-11-29','weight_lb':155}}}):
            self.enqueue('one');self.wait()
        self.assertEqual(self.jobs.cancel(self.store,'owner','one'),{'id':'one','status':'complete','saved':True})
        with patch.object(Chat,'model',return_value={'message':'Corrected','proposal':None}) as model:
            self.enqueue('two','Actually 154',edit_of='one');self.wait()
        self.assertIn('correction, not an additional event',str(model.call_args))
        self.assertEqual(self.store.dispatch('daily',{})[0]['weight_lb'],155)

    def test_cancel_during_commit_waits_and_reports_actual_saved_result(self):
        self.store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
        committing=threading.Event();original=Chat.accept;result=[]
        def accept(chat,rid):
            committing.set();self.release.wait(3);return original(chat,rid)
        with patch.object(Chat,'model',return_value={'message':'Saved','proposal':{'action':'health_log','args':{'date':'2026-11-29','weight_lb':155}}}),patch.object(Chat,'accept',accept):
            self.enqueue('one');self.assertTrue(committing.wait(1))
            stop=threading.Thread(target=lambda:result.append(self.jobs.cancel(self.store,'owner','one')));stop.start()
            self.release.set();stop.join(2);self.wait()
        self.assertEqual(result[0]['status'],'complete')
        self.assertEqual(len(self.store.dispatch('daily',{})),1)

    def test_other_account_cannot_cancel_or_edit_owner_message(self):
        self.jobs.cancel(Store(Path(self.temp.name)/'other.sqlite'),'other','one')
        with patch.object(Chat,'model',return_value={'message':'Done','proposal':None}):self.enqueue('one');self.wait()
        self.assertEqual(self.history()[0]['status'],'complete')
        with self.assertRaises(Invalid):self.enqueue('two',edit_of='other-message')

    def test_editing_saved_food_updates_entry_even_if_model_repeats_create(self):
        self.store.dispatch('settings',{'request_id':'auto','chat_auto_save':True})
        def reply(calories):return {'message':'Saved','proposal':{'action':'food_log','args':{'date':'2026-11-29','description':'Lunch','calories':calories,'protein_g':25}}}
        with patch.object(Chat,'model',side_effect=[reply(500),reply(450)]):
            self.enqueue('food','Lunch was 500');self.wait()
            self.enqueue('edit-food','Lunch was 450',edit_of='food');self.wait()
        entries=self.store.dispatch('nutrition',{})
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]['calories'],450)
        self.assertEqual(self.store.dispatch('daily',{})[0]['calories'],450)
