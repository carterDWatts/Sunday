import base64,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat
from chat_jobs import ChatJobs
from attachments import upload

class ImageOnlyTest(unittest.TestCase):
 def test_image_only_message_and_retry_keep_empty_user_text(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'health.sqlite');jobs=ChatJobs(s)
   photo=upload(s,{'mime':'image/jpeg','data':base64.b64encode(b'\xff\xd8\xffimage').decode()})['id']
   body={'request_id':'image-only','message':'','attachment_ids':[photo]}
   calls=[]
   def model(messages,images):
    calls.append((messages,images))
    if len(calls)==1:raise TimeoutError('test')
    return {'message':'Workout received','proposal':None}
   with patch.object(Chat,'connection',return_value={'name':'test'}),patch.object(Chat,'model',side_effect=model):
    for expected in ['failed','complete']:
     jobs.enqueue(s,'owner',body)
     for _ in range(200):
      with s.connection() as db:job=s.get(db,'chat_job','image-only')
      if job['status']==expected and not jobs.active:break
      time.sleep(.01)
     self.assertEqual(job['status'],expected)
    jobs.enqueue(s,'owner',body)
   turns=Chat(s,'owner').history()['turns']
   self.assertEqual(len(turns),1);self.assertEqual(turns[0]['user'],'')
   self.assertEqual(turns[0]['attachment_ids'],[photo]);self.assertEqual(len(calls),2)
   for messages,images in calls:
    self.assertEqual(messages[-1],{'role':'user','content':''})
    self.assertEqual(images[0]['id'],photo)
 def test_empty_without_attachment_rejected_and_text_not_rewritten(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'health.sqlite');chat=Chat(s,'owner');jobs=ChatJobs(s)
   with patch.object(Chat,'connection',return_value={'name':'test'}),patch.object(Chat,'model',return_value={'message':'OK','proposal':None}):
    with self.assertRaises(Invalid):jobs.enqueue(s,'owner',{'request_id':'empty','message':'','attachment_ids':[]})
    with self.assertRaises(Invalid):chat.send('empty','')
    with self.assertRaises(Invalid):jobs.enqueue(s,'owner',{'request_id':'foreign','message':'','attachment_ids':['not-in-account']})
    text='  my exact words\n';self.assertEqual(chat.send('text',text)['user'],text)
