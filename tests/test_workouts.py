import tempfile,unittest,base64
from pathlib import Path
from unittest.mock import patch
from grocery import Store,Invalid
from chat import Chat
from attachments import upload,get

class WorkoutsTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'db.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def args(self):return {'session_id':'one','expected_revision':0,'date':'2026-11-14','activity':'Strength','sets':[{'exercise':'Press','set_number':1,'weight':50,'weight_unit':'kg','reps':8},{'exercise':'Crunch','set_number':1,'reps':12}]}
 def save(self,args,rid='one'):return self.s.dispatch('workout_save',dict(args,request_id=rid))
 def test_retry_correction_and_unknown(self):
  a=self.args();r=self.save(a);self.save(a);self.assertEqual(len(self.s.dispatch('workouts',{})),1);self.assertIsNone(r['sets'][1]['weight']);self.assertEqual(r['sets'][0]['weight_unit'],'kg')
  a.update(expected_revision=1,date='2026-11-13');a['sets'][0]['reps']=9;r=self.save(a,'two');self.assertEqual(r['revision'],2);self.assertEqual(len(r['sets']),2);self.assertEqual(r['day'],'2026-11-13')
  with self.assertRaises(Invalid):self.save(a,'stale')
 def test_duplicate_and_invalid_batch_rollback(self):
  self.save(self.args());a=self.args();a['session_id']='two'
  with self.assertRaises(Invalid):self.save(a,'dup')
  with self.assertRaises(Invalid):self.s.dispatch('batch_update',{'request_id':'batch','changes':[{'action':'workout_preferences','args':{'workout_sessions_goal':4}},{'action':'workout_save','args':a}]})
  self.assertNotIn('workout_sessions_goal',self.s.dispatch('status',{})['settings'])
 def test_units_rpe_validation(self):
  for field,value in [('weight_unit','oz'),('rpe',11),('weight',-5),('set_number',1.5)]:
   a=self.args();a['sets'][0][field]=value
   with self.assertRaises(Invalid):self.save(a,field)
 def test_goals_private_and_clear(self):
  self.s.dispatch('workout_preferences',{'request_id':'goal','workout_sessions_goal':4,'workout_goal_notes':'Consistent sessions'})
  other=Store(Path(self.tmp.name)/'other.sqlite');self.assertNotIn('workout_sessions_goal',other.dispatch('status',{})['settings'])
  self.s.dispatch('workout_preferences',{'request_id':'clear','workout_sessions_goal':None});self.assertIsNone(self.s.dispatch('status',{})['settings']['workout_sessions_goal'])
 def test_photos_private_and_bounded(self):
  a=upload(self.s,{'mime':'image/png','data':base64.b64encode(b'\x89PNG\r\n\x1a\nexample').decode()})
  self.assertEqual(len(get(self.s,[a['id']])),1)
  with self.assertRaises(Invalid):get(Store(Path(self.tmp.name)/'other.sqlite'),[a['id']])
  with self.assertRaises(Invalid):upload(self.s,{'mime':'image/svg+xml','data':'AA=='})
  with self.assertRaises(Invalid):upload(self.s,{'mime':'image/png','data':'a'*2800001})
 def test_chat_review_and_correction(self):
  chat=Chat(self.s);a=self.args();a.pop('session_id');a.pop('expected_revision')
  with patch.object(chat,'connection',return_value={'name':'test'}),patch.object(chat,'model',return_value={'message':'Review the sets.','proposal':{'action':'workout_save','args':a}}):chat.send('turn','I did this yesterday')
  self.assertEqual(self.s.dispatch('workouts',{}),[]);chat.accept('turn');chat.accept('turn');self.assertEqual(len(self.s.dispatch('workouts',{})),1)

 def test_photo_followup_keeps_image_and_duplicate_is_rejected(self):
  aid=upload(self.s,{'mime':'image/png','data':base64.b64encode(b'\x89PNG\r\n\x1a\nexample').decode()})['id']
  chat=Chat(self.s)
  with patch.object(chat,'connection',return_value={'name':'test'}),patch.object(chat,'model',return_value={'message':'Which date?','proposal':None}):chat.send('photo','Log this',[aid])
  args=self.args();args.pop('session_id');args.pop('expected_revision')
  with patch.object(chat,'connection',return_value={'name':'test'}),patch.object(chat,'model',return_value={'message':'Review','proposal':{'action':'workout_save','args':args}}) as model:
   row=chat.send('date','Yesterday');self.assertEqual(model.call_args.args[1][0]['id'],aid)
  chat.accept('date')
  a=self.args();a.update(session_id='second',activity='Another workout',attachment_ids=[aid])
  with self.assertRaises(Invalid):self.save(a,'duplicate-photo')

 def test_chat_workout_cards_use_saved_account_records(self):
  self.save(self.args());chat=Chat(self.s)
  with patch.object(chat,'connection',return_value={'name':'test'}),patch.object(chat,'model',return_value={'message':'Here is your workout.','workout_cards':['one','one','missing'],'proposal':None}):row=chat.send('cards','Show my workout')
  self.assertEqual(len(row['workout_cards']),1);self.assertEqual(len(row['workout_cards'][0]['sets']),2)
  other=Chat(Store(Path(self.tmp.name)/'other.sqlite'))
  with patch.object(other,'connection',return_value={'name':'test'}),patch.object(other,'model',return_value={'message':'No matching workout.','workout_cards':['one'],'proposal':None}):row=other.send('cards','Show my workout')
  self.assertEqual(row['workout_cards'],[])
