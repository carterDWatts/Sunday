import copy,tempfile,unittest
from pathlib import Path
from uuid import uuid4
from grocery import Store,Invalid
from training import sets_clean

class ProgressionTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite')
  self.config=dict(min=8,max=12,increment=5,unit='lb')
  self.rows=[dict(exercise='Bench',exercise_group='bench',weight=100,weight_unit='lb',reps=12,rep_range=self.config) for _ in range(3)]
 def tearDown(self):self.tmp.cleanup()
 def call(self,action,**args):return self.s.dispatch(action,dict(request_id=str(uuid4()),**args))
 def test_range_and_actual_history_survive_without_prescribing_future_load(self):
  r=self.call('routine_save',name='Push',sets=self.rows)
  w=self.call('training_session',mode='start',routine_id=r['id'])
  self.assertEqual(w['progression_previous'],[])
  for row in w['sets']:row['completed']=True
  self.call('training_session',**w,mode='finish',expected_revision=w['revision'])
  w=self.call('training_session',mode='start',routine_id=r['id'])
  self.assertEqual([r['weight'] for r in w['sets']],[100]*3)
  self.assertEqual([r['reps'] for r in w['sets']],[12]*3)
  self.assertEqual(len(w['progression_previous']),3)
  self.assertEqual(w['sets'][0]['rep_range'],self.config)
  w['progression_decisions']={'bench':'dismissed-fingerprint'}
  w['progression_previous']=[] # History snapshot cannot be replaced by the client.
  saved=self.call('training_session',**w,mode='save',expected_revision=w['revision'])
  self.assertEqual(len(saved['progression_previous']),3)
  self.assertEqual(saved['progression_decisions'],w['progression_decisions'])
  self.assertEqual(self.s.dispatch('training',{})['active'],saved)
  self.call('training_session',id=w['id'],mode='discard',expected_revision=saved['revision'])
  other=self.call('routine_save',name='Other',sets=self.rows)
  fresh=self.call('training_session',mode='start',routine_id=other['id'])
  self.assertEqual(fresh['progression_previous'],[])
  self.assertEqual(fresh['progression_decisions'],{})
 def test_partial_run_snapshot_does_not_invent_missing_sets(self):
  r=self.call('routine_save',name='Push',sets=self.rows);w=self.call('training_session',mode='start',routine_id=r['id'])
  w['sets'][0]['completed']=True
  self.call('training_session',**w,mode='finish',expected_revision=w['revision'])
  next=self.call('training_session',mode='start',routine_id=r['id'])
  self.assertEqual(len(next['progression_previous']),1)
 def test_invalid_ranges_and_inconsistent_groups(self):
  for patch in [dict(min=0),dict(min=13),dict(max=101),dict(max=8.5),dict(increment=0),dict(increment=-2),dict(increment=101),dict(unit='stone'),dict(min=True),dict(max='nan')]:
   with self.subTest(patch=patch):
    rows=copy.deepcopy(self.rows)
    for r in rows:r['rep_range'].update(patch)
    with self.assertRaises(Invalid):sets_clean(rows)
  rows=copy.deepcopy(self.rows);rows[0]['rep_range']={**self.config,'max':15}
  with self.assertRaises(Invalid):sets_clean(rows)
  rows=copy.deepcopy(self.rows)
  for r in rows:r['tracking_type']='duration'
  with self.assertRaises(Invalid):sets_clean(rows)
 def test_remove_range_and_reps_only(self):
  rows=copy.deepcopy(self.rows)
  for r in rows:r['rep_range']=None
  self.assertNotIn('rep_range',sets_clean(rows)[0])
  for r in rows:r.update(tracking_type='reps',rep_range=dict(min=8,max=12))
  self.assertEqual(sets_clean(rows)[0]['rep_range'],dict(min=8,max=12))
 def test_invalid_decisions(self):
  w=self.call('training_session',mode='start')
  for decision in [[],{'bench':None},{'bench':'x'*4097}]:
   with self.assertRaises(Invalid):self.call('training_session',**{**w,'progression_decisions':decision},mode='save',expected_revision=1)
