import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from grocery import Store, Invalid
from chat import Chat


class ChatTrainingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(Path(self.tmp.name)/'account.sqlite')
        self.c = Chat(self.s, 'test')
        self.call('settings', chat_auto_save=True)
        self.movement = next(m for m in self.s.dispatch('movements') if m['name']=='Bench Press (Barbell)')
        self.rows = [dict(exercise=self.movement['name'], movement_id=self.movement['id'], exercise_group='bench', weight=100, weight_unit='lb', reps=r, rest_seconds=120) for r in (8,7,6)]
        self.r = self.call('routine_save', name='Push', sets=self.rows)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, action, **args):
        return self.s.dispatch(action, {'request_id':str(uuid4()), **args})

    def send(self, action=None, args=None, message='Make these changes', request_id=None):
        reply={'message':'Your training plan is updated.' if action else 'Keep the same weight and build reps.', 'proposal':{'action':action,'args':copy.deepcopy(args)} if action else None}
        with patch.object(self.c,'connection',return_value={'name':'test'}), patch.object(self.c,'model',return_value=reply) as model:
            result=self.c.send(request_id or str(uuid4()),message)
            self.model_messages=model.call_args.args[0] if model.called else None
            return result

    def program(self, mode='flexible', **kwargs):
        return self.call('program_save',name='My program',mode=mode,steps=[{'routine_id':self.r['id']}],**kwargs)

    def test_new_template_links_exact_names_when_the_model_omits_ids(self):
        move = self.movement
        rows = [{'exercise': move['name'].lower()}, {'exercise': move['name']},
                {'exercise': 'Unlisted custom press'}]
        turn = self.send('routine_save', {'name': 'Travel', 'sets': rows})
        self.assertTrue(turn['saved'])
        routine = next(r for r in self.s.dispatch('training')['routines'] if r['name'] == 'Travel')
        for row in routine['sets'][:2]:
            self.assertEqual(row['movement_id'], move['id'])
            self.assertEqual(row['exercise'], move['name'])
            self.assertEqual(row['tracking_type'], move['tracking_type'])
        self.assertNotIn('movement_id', routine['sets'][2])

    def test_new_template_never_guesses_a_variant_or_replaces_an_explicit_id(self):
        from chat_training import link_new_movements
        catalogue = {'columns': ['id', 'name'], 'rows': [
            ['a', 'Press'], ['b', 'Press'], ['c', 'Seated Row (Cable)']]}
        rows = [{'exercise': 'Press'}, {'exercise': 'Seated Row'},
                {'exercise': 'Seated Row (Cable)', 'movement_id': 'existing'}]
        before = copy.deepcopy(rows)
        link_new_movements(rows, catalogue)
        self.assertEqual(rows, before)

    def test_create_routines_program_activate_atomically_and_retry(self):
        changes=[{'action':'routine_save','args':{'ref':'pull','name':'Pull','sets':[{'exercise':'Row','weight':75,'reps':10}]}},
                 {'action':'program_save','args':{'ref':'plan','name':'Alternating','mode':'cycle','steps':[{'routine_id':self.r['id']},{'routine_id':'$pull'},{'routine_id':None}],'coaching_notes':'Build repetitions before adding load.'}},
                 {'action':'program_activate','args':{'program_id':'$plan','start_index':1}}]
        result=self.send('batch_update',{'changes':changes},request_id='new-plan')
        self.assertTrue(result['saved']); self.assertEqual(result['result']['saved_count'],3)
        training=self.s.dispatch('training');self.assertEqual(training['scheduled_workout']['name'],'Pull')
        self.assertEqual(len(training['routines']),2);self.assertEqual(len(training['programs']),1)
        self.assertIsNone(next(r for r in training['routines'] if r['name']=='Pull')['sets'][0]['weight'])
        self.send('batch_update',{'changes':changes},request_id='new-plan')
        self.assertEqual(len(self.s.dispatch('training')['programs']),1)
        self.assertEqual(self.s.dispatch('workouts'),[])

    def test_branch_paths_resolve_new_workouts_and_preserve_on_partial_edit(self):
        changes=[{'action':'routine_save','args':{'ref':'extra','name':'Extra','sets':self.rows}},
                 {'action':'program_save','args':{'ref':'plan','name':'Branch plan','mode':'flexible','reset_days':7,'steps':[{'routine_id':self.r['id']},{'paths':[{'id':'one','name':'Combined','steps':[{'routine_id':self.r['id']}]},{'id':'two','name':'Split','steps':[{'routine_id':self.r['id']},{'routine_id':'$extra'}]}]}]}},
                 {'action':'program_activate','args':{'program_id':'$plan','path_id':'two','start_index':2,'completed_indices':[0,1]}}]
        result=self.send('batch_update',{'changes':changes})
        self.assertTrue(result['saved'],result)
        t=self.s.dispatch('training');self.assertEqual(t['scheduled_workout']['name'],'Extra');self.assertEqual(t['scheduled_workout']['length'],3)
        p=t['programs'][0];self.send('program_save',{'id':p['id'],'coaching_notes':'Use either path.'})
        t=self.s.dispatch('training');self.assertEqual(t['programs'][0]['steps'],p['steps']);self.assertEqual(t['scheduled_workout']['name'],'Extra')
        self.assertEqual(self.s.dispatch('workouts'),[])

    def test_design_alternative_does_not_activate(self):
        p=self.program();self.call('program_activate',program_id=p['id'],program_revision=1,expected_revision=0)
        self.send('program_save',{'name':'Alternative','mode':'cycle','steps':[{'routine_id':self.r['id']},{'routine_id':None}]})
        self.assertEqual(self.s.dispatch('training')['program_state']['program_id'],p['id'])

    def test_partial_edit_preserves_order_notes_and_templates(self):
        p=self.program(weekly_target=4,coaching_notes='Keep a rep in reserve.')
        self.send('program_save',{'id':p['id'],'weekly_target':3})
        current=self.s.dispatch('training')['programs'][0]
        self.assertEqual(current['steps'],p['steps']);self.assertEqual(current['coaching_notes'],p['coaching_notes'])
        self.assertEqual(current['weekly_target'],3);self.assertEqual(self.s.dispatch('training')['routines'][0]['sets'],self.r['sets'])

    def test_agent_can_set_preserve_and_remove_flexible_reset(self):
        p=self.program()
        self.send('program_save',{'id':p['id'],'reset_days':7})
        self.send('program_save',{'id':p['id'],'coaching_notes':'Complete the whole sequence each period.'})
        current=self.s.dispatch('training')['programs'][0]
        self.assertEqual(current['reset_days'],7);self.assertIn('whole sequence',current['coaching_notes'])
        self.send('program_save',{'id':p['id'],'reset_days':None})
        self.assertIsNone(self.s.dispatch('training')['programs'][0]['reset_days'])

    def test_inserting_warmup_through_chat_keeps_working_slot_values(self):
        original=self.r['sets']
        proposed=[{**original[0],'set_type':'warmup'},*original]
        self.send('routine_save',{'id':self.r['id'],'sets':proposed},message='Add a warm-up before the working sets')
        rows=self.s.dispatch('training')['routines'][0]['sets']
        self.assertIsNone(rows[0]['weight'])
        self.assertEqual([(r['weight'],r['reps']) for r in rows[1:]],[(r['weight'],r['reps']) for r in original])

    def test_progression_never_prefills_future_weights_or_reps(self):
        w=self.call('training_session',mode='start',routine_id=self.r['id'])
        done=[{**r,'weight':105,'reps':r['reps']+1,'completed':True} for r in w['sets']]
        self.call('training_session',mode='finish',id=w['id'],expected_revision=1,sets=done)
        history=copy.deepcopy(self.s.dispatch('workouts'))
        proposed=[{**r,'weight':120,'reps':12,'rest_seconds':150} for r in self.r['sets']]
        self.send('routine_save',{'id':self.r['id'],'sets':proposed,'coaching_notes':'Build to 12 reps, then consider the smallest increase.'})
        r=self.s.dispatch('training')['routines'][0]
        self.assertEqual([(s['weight'],s['reps']) for s in r['sets']],[(105,9),(105,8),(105,7)])
        self.assertEqual(r['sets'][0]['rest_seconds'],150);self.assertIn('12 reps',r['coaching_notes'])
        next_run=self.call('training_session',mode='start',routine_id=self.r['id'])
        self.assertEqual([(s['weight'],s['reps']) for s in next_run['sets']],[(105,9),(105,8),(105,7)])
        self.assertEqual(history,self.s.dispatch('workouts'))

    def test_explicit_starting_values_fill_new_movement_without_logging(self):
        press = next(m for m in self.s.dispatch('movements') if m['name']=='Shoulder Press (Machine)')
        rows = self.rows + [dict(exercise=press['name'], movement_id=press['id'], weight=None,
                                weight_unit='lb', reps=None, starting_values={'weight':70,'weight_unit':'lb','reps':6}) for _ in range(3)]
        result = self.send('routine_save', {'id':self.r['id'],'sets':rows}, message='Start shoulder presses at 70 lb for 6 reps')
        self.assertTrue(result['saved'])
        routine = self.s.dispatch('training')['routines'][0]
        self.assertEqual([(r['weight'],r['reps']) for r in routine['sets'][-3:]], [(70,6)]*3)
        self.assertEqual(routine['sets'][:3], self.r['sets'])
        self.assertEqual(self.s.dispatch('workouts'), [])
        self.assertTrue(all(not r['completed'] for r in routine['sets']))
        active = self.call('training_session',mode='start',routine_id=self.r['id'])
        self.assertEqual([(r['weight'],r['reps']) for r in active['sets'][-3:]], [(70,6)]*3)
        self.assertEqual(active['progression_previous'], [])
        rows = active['sets']
        for row in rows[-3:]: row.update(weight=65,reps=8,completed=True)
        self.call('training_session',mode='finish',id=active['id'],expected_revision=1,sets=rows)
        next_run = self.call('training_session',mode='start',routine_id=self.r['id'])
        self.assertEqual([(r['weight'],r['reps']) for r in next_run['sets'][-3:]], [(65,8)]*3)

    def test_explicit_starting_values_on_existing_unknown_rows(self):
        routine = self.call('routine_save',name='New movement',sets=[{'exercise':'Shoulder press','weight':None,'reps':None}]*3)
        rows = [{**r,'starting_values':{'weight':30,'weight_unit':'kg','reps':6}} for r in routine['sets']]
        result = self.send('routine_save',{'id':routine['id'],'sets':rows})
        self.assertEqual([(r['weight'],r['weight_unit'],r['reps']) for r in result['result']['sets']],[(30,'kg',6)]*3)
        self.assertEqual(self.s.dispatch('workouts'),[])

    def test_starting_values_cannot_replace_known_performance(self):
        rows = [{**r,'starting_values':{'weight':120,'weight_unit':'lb','reps':12}} for r in self.rows]
        with self.assertRaisesRegex(Invalid,'remembered performance'):
            self.send('routine_save',{'id':self.r['id'],'sets':rows})
        self.assertEqual(self.s.dispatch('training')['routines'][0]['sets'], self.r['sets'])

    def test_starting_values_validate_numbers_and_zero(self):
        routine = self.call('routine_save',name='New core',sets=[{'exercise':'Decline Crunch','weight':None,'reps':None}])
        for values in ({'weight':-5,'reps':6},{'weight':10,'reps':6.5},{'weight':10,'weight_unit':'stones','reps':6}):
            with self.assertRaises(Invalid):
                self.send('routine_save',{'id':routine['id'],'sets':[{**routine['sets'][0],'starting_values':values}]})
        result = self.send('routine_save',{'id':routine['id'],'sets':[{**routine['sets'][0],'starting_values':{'weight':0,'reps':12}}]})
        self.assertEqual(result['result']['sets'][0]['weight'],0)

    def test_zero_added_weight_and_units_survive_edit(self):
        r=self.call('routine_save',name='Core',sets=[{'exercise':'Decline Crunch','weight':0,'weight_unit':'kg','reps':12}])
        self.send('routine_save',{'id':r['id'],'name':'Core revised','sets':[{'exercise':'Decline Crunch','weight':10,'weight_unit':'lb','reps':15}]})
        current=next(x for x in self.s.dispatch('training')['routines'] if x['id']==r['id'])
        self.assertEqual((current['sets'][0]['weight'],current['sets'][0]['weight_unit'],current['sets'][0]['reps']),(0,'kg',12))

    def test_notes_survive_manual_template_save(self):
        self.send('routine_save',{'id':self.r['id'],'coaching_notes':'Use double progression.'})
        r=self.s.dispatch('training')['routines'][0]
        self.call('routine_save',id=r['id'],expected_revision=r['revision'],name='Renamed',sets=r['sets'])
        self.assertEqual(self.s.dispatch('training')['routines'][0]['coaching_notes'],'Use double progression.')

    def test_edit_active_program_then_reposition_uses_updated_revisions(self):
        p=self.program();self.call('program_activate',program_id=p['id'],program_revision=1,expected_revision=0)
        self.send('batch_update',{'changes':[{'action':'program_save','args':{'id':p['id'],'mode':'cycle','steps':[{'routine_id':self.r['id']},{'routine_id':None}]}},{'action':'program_activate','args':{'program_id':p['id'],'start_index':1}}]})
        self.assertEqual(self.s.dispatch('training')['scheduled_workout']['status'],'rest')

    def test_rest_restore_and_deactivate(self):
        p=self.program();self.send('program_activate',{'program_id':p['id']})
        self.send('program_rest',{'rest':True});self.assertEqual(self.s.dispatch('training')['scheduled_workout']['status'],'rest')
        self.send('program_rest',{'rest':False});self.assertEqual(self.s.dispatch('training')['scheduled_workout']['name'],'Push')
        self.send('program_activate',{'program_id':None});self.assertIsNone(self.s.dispatch('training')['scheduled_workout'])

    def test_delete_program_then_referenced_template(self):
        p=self.program();self.send('program_activate',{'program_id':p['id']})
        self.send('batch_update',{'changes':[{'action':'program_delete','args':{'id':p['id']}},{'action':'routine_delete','args':{'id':self.r['id']}}]})
        t=self.s.dispatch('training');self.assertEqual(t['programs'],[]);self.assertEqual(t['routines'],[]);self.assertIsNone(t['program_state']['program_id'])

    def test_folder_reordering(self):
        self.send('training_library',{'folders':[{'id':'strength','name':'Strength','routine_ids':[self.r['id']]}]})
        self.assertEqual(self.s.dispatch('training')['library']['folders'][0]['name'],'Strength')

    def test_active_edit_preserves_completed_sets_and_template(self):
        w=self.call('training_session',mode='start',routine_id=self.r['id']);rows=copy.deepcopy(w['sets']);rows[0]['completed']=True
        w=self.call('training_session',mode='save',id=w['id'],expected_revision=1,sets=rows)
        self.send('training_session',{'mode':'save','id':w['id'],'sets':rows+[copy.deepcopy(rows[1])]})
        t=self.s.dispatch('training');self.assertTrue(t['active']['sets'][0]['completed']);self.assertEqual(len(t['active']['sets']),4);self.assertEqual(len(t['routines'][0]['sets']),3)

    def test_unsupported_completion_and_stale_active_edit_rejected(self):
        w=self.call('training_session',mode='start',routine_id=self.r['id'])
        for mode in ('finish','discard','start'):
            with self.subTest(mode=mode),self.assertRaises(Invalid):self.send('training_session',{'mode':mode,'id':w['id']})
        self.assertIsNotNone(self.s.dispatch('training')['active']);self.assertEqual(self.s.dispatch('workouts'),[])

    def test_invalid_reference_or_late_failure_leaves_nothing(self):
        for ref in ('$missing','foreign-id'):
            before=self.s.dispatch('training')
            with self.subTest(ref=ref),self.assertRaises(Invalid):
                self.send('batch_update',{'changes':[{'action':'routine_save','args':{'ref':'new','name':'New','sets':[{'exercise':'Bench','reps':8}]}},{'action':'program_save','args':{'name':'Bad','mode':'cycle','steps':[{'routine_id':ref}]}}]})
            self.assertEqual(self.s.dispatch('training'),before)

    def test_cross_account_and_invented_edit_ids_rejected(self):
        other=Store(Path(self.tmp.name)/'other.sqlite')
        r=other.dispatch('routine_save',{'request_id':'foreign-r','name':'Foreign','sets':self.rows})
        p=other.dispatch('program_save',{'request_id':'foreign-p','name':'Foreign','mode':'cycle','steps':[{'routine_id':r['id']}]})
        for action,args in [('program_save',{'id':p['id'],'name':'No'}),('routine_save',{'id':r['id'],'name':'No','sets':self.rows}),('program_activate',{'program_id':p['id']})]:
            with self.subTest(action=action),self.assertRaises(Invalid):self.send(action,args)
        self.assertEqual(other.dispatch('training')['programs'],[p])

    def test_omitted_group_identity_does_not_erase_remembered_values(self):
        self.send('routine_save',{'id':self.r['id'],'sets':[{'exercise':self.movement['name'],'movement_id':self.movement['id'],'weight':140,'reps':12} for _ in range(3)]})
        rows=self.s.dispatch('training')['routines'][0]['sets']
        self.assertEqual([r['reps'] for r in rows],[8,7,6]);self.assertTrue(all(r['weight']==100 and r['rest_seconds']==120 and r['exercise_group']=='bench' for r in rows))

    def test_manual_review_rejects_concurrent_program_edit_atomically(self):
        self.call('settings',chat_auto_save=False);p=self.program()
        row=self.send('batch_update',{'changes':[{'action':'routine_save','args':{'id':self.r['id'],'name':'Changed'}},{'action':'program_save','args':{'id':p['id'],'name':'Changed'}}]})
        self.call('program_save',**{**p,'expected_revision':1,'name':'Edited elsewhere'})
        with self.assertRaises(Invalid):self.c.accept(row['id'])
        self.assertEqual(self.s.dispatch('training')['routines'][0]['name'],'Push')

    def test_concurrent_change_during_generation_is_not_overwritten(self):
        p=self.program()
        def model(messages, *args, **kwargs):
            self.call('program_save',**{**p,'expected_revision':1,'name':'Newer'})
            return {'message':'Updated','proposal':{'action':'program_save','args':{'id':p['id'],'name':'Stale'}}}
        with patch.object(self.c,'connection',return_value={'name':'test'}),patch.object(self.c,'model',side_effect=model),self.assertRaises(Invalid):
            self.c.send('stale','Rename my program')
        self.assertEqual(self.s.dispatch('training')['programs'][0]['name'],'Newer')

    def test_advice_no_mutation_and_evidence_and_catalogue_supplied(self):
        before=self.s.dispatch('training');row=self.send(message='How should I progress?')
        self.assertFalse(row.get('saved'));self.assertEqual(self.s.dispatch('training'),before)
        system=self.model_messages[0]['content']
        for text in ('ACSM 2026','38970765','coaching_notes','never a future prescribed weight','program_activate'):
            self.assertIn(text,system)
        context=json.loads(self.model_messages[1]['content'].split(': ',1)[1])
        catalogue = context['movement_catalogue']
        decoded = [dict(zip(catalogue['columns'], row)) for row in catalogue['rows']]
        self.assertEqual(decoded, [{key: move[key] for key in catalogue['columns']}
                                   for move in self.s.dispatch('movements', {})])
        self.assertIn('aliases', catalogue['columns'])
        self.assertTrue(any(move['id'] == self.movement['id'] for move in decoded))
        self.assertIn('program_state',context['training'])


    def test_structured_rep_range_without_future_load(self):
        rows=copy.deepcopy(self.rows)
        for row in rows:
            row['rep_range']={'min':8,'max':12,'increment':5,'unit':'lb'}
            row['weight']=200
        self.send('routine_save',{'id':self.r['id'],'sets':rows},'Set an 8–12 rep range with 5 lb increments')
        result=self.s.dispatch('training')['routines'][0]
        self.assertEqual([r['weight'] for r in result['sets']],[100]*3)
        self.assertTrue(all(r['rep_range']['max']==12 for r in result['sets']))
        rows=copy.deepcopy(result['sets'])
        for row in rows:row.pop('rep_range');row['rest_seconds']=150
        self.send('routine_save',{'id':self.r['id'],'sets':rows},'Change the rest to 2:30')
        result=self.s.dispatch('training')['routines'][0]
        self.assertTrue(all(r['rep_range']['max']==12 for r in result['sets']))
        for row in result['sets']:row['rep_range']=None
        self.send('routine_save',{'id':self.r['id'],'sets':result['sets']},'Remove the rep range')
        self.assertTrue(all('rep_range' not in r for r in self.s.dispatch('training')['routines'][0]['sets']))


if __name__=='__main__':unittest.main()
