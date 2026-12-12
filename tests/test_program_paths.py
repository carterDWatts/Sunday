import unittest
import test_programs
from grocery import Invalid

class PathTests(unittest.TestCase):
 setUp=test_programs.ProgramTests.setUp
 tearDown=test_programs.ProgramTests.tearDown
 call=test_programs.ProgramTests.call
 overview=test_programs.ProgramTests.overview
 save=test_programs.ProgramTests.save
 activate=test_programs.ProgramTests.activate
 today=test_programs.ProgramTests.today
 finish=test_programs.ProgramTests.finish
 def branch(self,reset=7,tail=False):
  a,b,c=[r['id'] for r in self.routines]
  return self.save('flexible',steps=[{'routine_id':a},{'paths':[{'id':'short','name':'Combined','steps':[{'routine_id':b}]},{'id':'long','name':'Split','steps':[{'routine_id':b},{'routine_id':c}]}]}]+([{'routine_id':a}] if tail else []),reset_days=reset)
 def start(self,rid,path=None):return self.call('training_session',mode='start',routine_id=rid,path_id=path)
 def end(self,w,mode='finish'):
  w['sets'][0]['completed']=True
  return self.call('training_session',mode=mode,id=w['id'],expected_revision=w['revision'],sets=w['sets'])
 def test_choice_preview_read_only_discard_reopens(self):
  p=self.branch();self.activate(p,start_index=1,completed_indices=[0])
  t=self.today();self.assertEqual(t['status'],'choice');self.assertIsNone(t['length']);self.assertEqual((t['min_length'],t['max_length']),(2,3))
  self.assertIsNone(self.overview()['program_state']['path_id'])
  w=self.start(self.routines[1]['id'],'long');self.assertEqual(self.today()['length'],3)
  self.end(w,'discard');self.assertEqual(self.today()['status'],'choice')
 def test_short_and_long_paths_complete_correct_denominator(self):
  for pid,length in [('short',2),('long',3)]:
   p=self.branch();self.activate(p,start_index=1,completed_indices=[0])
   self.end(self.start(self.routines[1]['id'],pid))
   if pid=='long':
    self.assertEqual(self.today()['next_name'],'Legs');self.day='2026-11-19';self.finish(self.routines[2]['id'])
   self.assertEqual(self.today()['period_completed'],length);self.assertEqual(self.today()['name'],'All workouts complete')
 def test_reset_releases_choice_and_completed_progress(self):
  p=self.branch(reset=3);self.activate(p,start_index=1);self.end(self.start(self.routines[1]['id'],'long'))
  self.day='2026-11-21';self.assertIsNone(self.today()['path_id']);self.assertEqual(self.today()['index'],0);self.assertEqual(self.today()['period_completed'],0)
 def test_untimed_round_and_shared_tail(self):
  p=self.branch(reset=None,tail=True);self.activate(p,start_index=1)
  self.end(self.start(self.routines[1]['id'],'short'));self.assertEqual(self.today()['next_name'],'Push')
  self.day='2026-11-19';self.finish(self.routines[0]['id']);c=self.overview()['program_state'];self.assertEqual(c['cursor'],0);self.assertEqual(c['sequence_round'],1);self.assertIsNone(c['path_id'])
 def test_midperiod_selected_path_and_unselected_rejection(self):
  p=self.branch();self.activate(p,path_id='long',start_index=2,completed_indices=[0,1]);self.assertEqual(self.today()['name'],'Legs');self.assertEqual(self.today()['period_completed'],2)
  with self.assertRaises(Invalid):self.activate(p,start_index=2)
  with self.assertRaises(Invalid):self.activate(p,completed_indices=[1])
  with self.assertRaises(Invalid):self.activate(p,path_id='missing')
 def test_invalid_structure_and_delete_referenced_template(self):
  p=self.branch()
  with self.assertRaises(Invalid):self.call('routine_delete',id=self.routines[2]['id'],expected_revision=1)
  from copy import deepcopy
  for alter in [lambda x:x.update(mode='weekly'),lambda x:x['steps'][1]['paths'].pop(),lambda x:x['steps'][1]['paths'][0].update(steps=[{'routine_id':None}]),lambda x:x['steps'][1]['paths'][0].update(steps=[{'paths':[]}]),lambda x:x['steps'][1]['paths'][1].update(id='short')]:
   bad=deepcopy(p);alter(bad)
   with self.assertRaises(Invalid):self.call('program_save',**{**bad,'expected_revision':1})
 def test_volume_range_then_selected_path_only(self):
  p=self.branch();self.activate(p,start_index=1)
  v=self.overview()['program_volume'][p['id']];self.assertTrue(v['path_pending']);self.assertEqual((v['rows'][0]['planned_min'],v['rows'][0]['planned']),(2,3))
  self.start(self.routines[1]['id'],'short');v=self.overview()['program_volume'][p['id']];self.assertFalse(v['path_pending']);self.assertEqual(v['rows'][0]['planned'],2)
 def test_offline_choice_commit_and_discard(self):
  from uuid import uuid4
  from datetime import datetime,timezone
  p=self.branch();self.activate(p,start_index=1)
  current=self.overview()['program_state']
  w={'id':str(uuid4()),'routine_id':self.routines[1]['id'],'activity':'Pull','date':self.day,'started_at':datetime.now(timezone.utc).isoformat(),'sets':self.routines[1]['sets'],'revision':0,'_offlineNew':True,'program_context':{'program_id':p['id'],'activation_id':current['activation_id'],'progress_epoch':current['progress_epoch'],'cursor':1,'index':1,'period':0,'scheduled_day':self.day,'path_id':'long','sequence_round':0,'path_started':True}}
  saved=self.call('training_session',mode='offline_commit',intent='save',workout=w)
  self.assertEqual(self.today()['path_id'],'long');self.end(saved,'discard');self.assertEqual(self.today()['status'],'choice')
 def test_swapped_offline_finish_stays_on_selected_path(self):
  from datetime import datetime,timezone
  from uuid import uuid4
  p=self.branch();self.activate(p,path_id='long',start_index=1)
  state=self.overview()['program_state'];planned=self.routines[1];alternate=self.routines[0]
  ctx={'program_id':p['id'],'activation_id':state['activation_id'],'progress_epoch':state['progress_epoch'],
       'cursor':1,'index':1,'period':0,'scheduled_day':self.day,'path_id':'long','sequence_round':0,
       'scheduled_routine_id':planned['id'],'path_started':False}
  w={'id':str(uuid4()),'routine_id':alternate['id'],'activity':alternate['name'],'date':self.day,
     'started_at':datetime.now(timezone.utc).isoformat(),'sets':[dict(alternate['sets'][0],completed=True)],
     'revision':0,'_offlineNew':True,'program_context':ctx}
  self.call('training_session',mode='offline_commit',intent='finish',workout=w)
  t=self.today();self.assertEqual((t['status'],t['name'],t['path_id'],t['next_name']),('completed','Push','long','Legs'))
 def test_locked_path_not_changed_by_other_start(self):
  p=self.branch();self.activate(p,start_index=1);self.end(self.start(self.routines[1]['id'],'long'))
  with self.assertRaises(Invalid):self.start(self.routines[1]['id'],'short')
  self.day='2026-11-19';w=self.start(self.routines[2]['id']);self.end(w,'discard');self.assertEqual(self.today()['path_id'],'long');self.assertEqual(self.today()['name'],'Legs')

 def test_note_edit_keeps_expanded_cursor_and_done(self):
  p=self.branch(tail=True);self.activate(p,path_id='long',start_index=3,completed_indices=[0,1,2])
  self.call('program_save',**{**p,'expected_revision':1,'coaching_notes':'Notes only'})
  self.assertEqual(self.today()['index'],3);self.assertEqual(self.today()['period_completed'],3);self.assertEqual(self.today()['path_id'],'long')
 def test_stale_choice_cannot_advance_revised_program(self):
  p=self.branch();self.activate(p,start_index=1);w=self.start(self.routines[1]['id'],'long')
  self.call('program_save',**{**p,'expected_revision':1,'steps':list(reversed(p['steps']))})
  self.end(w);self.assertEqual(self.today()['status'],'choice');self.assertEqual(self.today()['period_completed'],0)
 def test_branch_started_before_reset_does_not_change_new_period(self):
  p=self.branch(reset=1);self.activate(p,start_index=1);w=self.start(self.routines[1]['id'],'long')
  self.day='2026-11-19';self.end(w);self.assertEqual(self.today()['index'],0);self.assertIsNone(self.today()['path_id']);self.assertEqual(self.today()['period_completed'],0)
