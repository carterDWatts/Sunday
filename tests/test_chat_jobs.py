import tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from chat_jobs import ChatJobs
from chat import Chat
from grocery import Store,Invalid
class ChatJobsTest(unittest.TestCase):
 def test_background_reply_and_duplicate_submit(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'health.sqlite');jobs=ChatJobs(s);started=threading.Event();release=threading.Event()
   def model(*args):started.set();release.wait(3);return {'message':'Done','proposal':None}
   with patch.object(Chat,'connection',return_value={'name':'test'}),patch.object(Chat,'model',side_effect=model) as mock:
    body={'request_id':'one','message':'Hello'}
    self.assertTrue(jobs.enqueue(s,'owner',body)['accepted']);self.assertTrue(started.wait(1))
    jobs.enqueue(s,'owner',body)
    self.assertEqual(Chat(s,'owner').history()['turns'][0]['status'],'pending')
    with self.assertRaises(Invalid):jobs.enqueue(s,'owner',{'request_id':'two','message':'Other'})
    release.set()
    for _ in range(100):
     if not jobs.active:break
     time.sleep(.01)
    self.assertEqual(Chat(s,'owner').history()['turns'][0]['assistant'],'Done');self.assertEqual(mock.call_count,1)
    self.assertEqual(Chat(Store(Path(d)/'other.sqlite'),'other').history()['turns'],[])
 def test_restart_recovers_queued_job(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'health.sqlite')
   with s.connection() as db:s.put(db,'chat_job','one',{'id':'one','message':'Hello','attachment_ids':[],'status':'queued','started_at':0});db.commit()
   with patch.object(Chat,'connection',return_value={'name':'test'}),patch.object(Chat,'model',return_value={'message':'Recovered','proposal':None}):
    jobs=ChatJobs(s)
    for _ in range(100):
     if not jobs.active:break
     time.sleep(.01)
    self.assertEqual(Chat(s,'owner').history()['turns'][0]['assistant'],'Recovered')
