import copy,tempfile,unittest,uuid
from pathlib import Path
from datetime import datetime,timezone,timedelta
from grocery import Store,Invalid
class OfflineWorkouts(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.s=Store(Path(self.tmp.name)/'test.sqlite')
  now=datetime.now(timezone.utc)
  self.w={'id':str(uuid.uuid4()),'_offlineNew':True,'revision':0,'routine_id':None,'activity':'Offline workout','date':now.date().isoformat(),'started_at':(now-timedelta(minutes=25)).isoformat(),'sets':[{'exercise':'Bench Press','weight':100,'weight_unit':'lb','reps':8,'completed':True}]}
  self.args={'request_id':'finish','mode':'offline_commit','intent':'finish','workout':self.w,'finished_at':now.isoformat()}
 def test_finish_retry_and_duration(self):
  first=self.s.dispatch('training_session',self.args);self.assertEqual(first,self.s.dispatch('training_session',self.args))
  self.assertEqual(first['duration_minutes'],25);self.assertEqual(first['sets'][0]['reps'],8)
  self.assertEqual(len(self.s.dispatch('workouts',{})),1);self.assertIsNone(self.s.dispatch('training',{})['active'])
 def test_restore_active_then_finish(self):
  r=self.s.dispatch('training_session',{**self.args,'request_id':'restore','intent':'save'})
  self.assertEqual(r['id'],self.w['id']);self.assertEqual(r['revision'],1)
  w={**r,'sets':[{**r['sets'][0],'reps':10}]}
  result=self.s.dispatch('training_session',{**self.args,'workout':w})
  self.assertEqual(result['sets'][0]['reps'],10)
 def test_discard_new_does_not_log(self):
  self.s.dispatch('training_session',{**self.args,'intent':'discard'})
  self.assertEqual(self.s.dispatch('workouts',{}),[])
 def test_conflict_preserves_other_device(self):
  other=self.s.dispatch('training_session',{'request_id':'other','mode':'start'})
  with self.assertRaises(Invalid):self.s.dispatch('training_session',self.args)
  self.assertEqual(self.s.dispatch('training',{})['active'],other)
 def test_unacknowledged_save_recovery(self):
  active=self.s.dispatch('training_session',{'request_id':'start','mode':'start'})
  w={**active,'sets':self.w['sets']}
  pending={**w,'mode':'save','expected_revision':active['revision'],'request_id':'save'}
  self.s.dispatch('training_session',pending)
  result=self.s.dispatch('training_session',{**self.args,'workout':w,'pending_save':pending,'finished_at':datetime.now(timezone.utc).isoformat()})
  self.assertEqual(result['sets'][0]['reps'],8)
 def test_stale_revision_never_overwrites(self):
  active=self.s.dispatch('training_session',{'request_id':'start','mode':'start'})
  self.s.dispatch('training_session',{**active,'request_id':'newer','mode':'save','expected_revision':active['revision'],'activity':'Edited elsewhere'})
  with self.assertRaises(Invalid):self.s.dispatch('training_session',{**self.args,'workout':{**active,'sets':self.w['sets']}})
  self.assertEqual(self.s.dispatch('training',{})['active']['activity'],'Edited elsewhere')
 def test_invalid_snapshot_rolls_back(self):
  args=copy.deepcopy(self.args);args['workout']['sets'][0]['reps']=-1
  with self.assertRaises(Invalid):self.s.dispatch('training_session',args)
  self.assertIsNone(self.s.dispatch('training',{})['active']);self.assertEqual(self.s.dispatch('workouts',{}),[])

 def test_distinct_same_day_live_sessions_are_not_false_duplicates(self):
  self.s.dispatch('training_session',self.args)
  second=copy.deepcopy(self.args);second['request_id']='second';second['workout']['id']=str(uuid.uuid4())
  self.s.dispatch('training_session',second)
  self.assertEqual(len(self.s.dispatch('workouts',{})),2)
 def test_old_period_offline_finish_records_volume_without_advancing_new_period(self):
  from unittest.mock import patch
  def call(action,**args):return self.s.dispatch(action,{'request_id':str(uuid.uuid4()),**args})
  day=self.w['date']
  routine=call('routine_save',name='Press',sets=[{**self.w['sets'][0],'exercise':'Bench Press (Barbell)'}])
  program=call('program_save',name='Program',mode='flexible',steps=[{'routine_id':routine['id']}],reset_days=3)
  call('program_activate',program_id=program['id'],program_revision=1,expected_revision=0)
  context=call('training')['offline_contexts'][routine['id']]
  w={**self.w,'routine_id':routine['id'],'program_context':context,'sets':[{**routine['sets'][0],'completed':True}]}
  with patch.object(self.s,'current_day',return_value=(datetime.fromisoformat(day)+timedelta(days=3)).date().isoformat()):
   result=call('training_session',mode='offline_commit',intent='finish',workout=w,finished_at=datetime.now(timezone.utc).isoformat())
   state=call('training');self.assertEqual(state['program_state']['cursor'],0)
   self.assertEqual(state['program_volume'][program['id']]['rows'][0]['completed'],0)
  with self.s.connection() as db:
   self.assertEqual(self.s.get(db,'training_run',result['id'])['program_context']['period'],0)
   self.assertIsNotNone(self.s.get(db,'program_completion',result['id']))
