import copy
import json
import time
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

from grocery import Store
from cardio_coach import CardioCoach, KIND, enqueue
from endurance_goals import MILE
from tests import test_cardio_practice as fixtures


class CardioCoachTests(unittest.TestCase):
    setUp=fixtures.PracticeTests.setUp
    tearDown=fixtures.PracticeTests.tearDown
    call=fixtures.PracticeTests.call
    view=fixtures.PracticeTests.view
    active=fixtures.PracticeTests.active
    review=fixtures.PracticeTests.review
    adjust=fixtures.PracticeTests.adjust
    start=fixtures.PracticeTests.start
    finish=fixtures.PracticeTests.finish
    practice=fixtures.PracticeTests.practice

    def job(self):
        with self.s.connection() as db:return self.s.get(db,KIND,'current')

    def records(self,kind):
        with self.s.connection() as db:return self.s.all(db,kind)

    def reply(self,**args):
        return {'message':'I shortened the upcoming runs after the difficult efforts.',
                'evidence_ids':[self.view()['activities'][0]['id']],
                'changes':[{'action':'endurance_adjust','args':{'mode':'progression',**(args or {'distance_m':MILE*.75})}}]}

    def coach(self,reply=None):
        self.notify=Mock();self.model=Mock(return_value=reply or self.reply())
        self.worker=CardioCoach(self.s,notifier=self.notify,model=self.model)
        return self.worker

    def drain(self,worker=None):
        return (worker or self.worker).drain_one(self.s,'owner',now=time.time()+2000)

    def test_review_applies_in_background_and_posts_only_an_assistant_update(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        old=copy.deepcopy(self.active());w=self.coach()
        self.assertTrue(self.drain(w))
        a=self.active();self.assertEqual(a['id'],old['id'])
        self.assertEqual(a['attempts'],old['attempts']);self.assertEqual(a['original_schedule'],old['original_schedule'])
        self.assertAlmostEqual(a['progression']['distance_m'],MILE*.75)
        turns=self.records('chat_turn');self.assertEqual(len(turns),1)
        self.assertEqual(turns[0]['user'],'');self.assertEqual(turns[0]['source'],'cardio-coach')
        self.assertTrue(self.records('chat_job')[0]['notify']);self.notify.wake.assert_called_once()
        self.assertEqual(self.job()['status'],'complete')
        self.assertFalse(self.drain());self.model.assert_called_once()
        payload=json.loads(self.model.call_args.args[0][1]['content'])
        self.assertEqual(payload['event'],'automatic_running_review')
        self.assertEqual(payload['endurance']['active']['attempts'][0]['difficulty'],1)

    def test_startup_baselines_existing_records_without_changing_a_program(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        with self.s.connection() as db:db.execute('DELETE FROM documents WHERE kind=?',(KIND,));db.commit()
        old=copy.deepcopy(self.active());w=self.coach()
        self.assertEqual(self.job()['status'],'idle');self.assertFalse(self.drain(w))
        self.assertEqual(self.active(),old);self.model.assert_not_called()

    def test_unreviewed_import_can_be_held_without_a_chat_notification(self):
        self.practice();self.today=self.active()['schedule'][0]['date']
        self.call('endurance_run_save',date=self.today,distance_m=MILE,moving_seconds=800)
        w=self.coach({'message':'Waiting for effort and completion feedback.','evidence_ids':[],'changes':[]})
        old=copy.deepcopy(self.active());self.drain(w)
        self.assertEqual(self.active(),old);self.assertEqual(self.records('chat_turn'),[])
        self.notify.wake.assert_not_called();self.assertEqual(self.job()['status'],'complete')
        self.review(completion='completed',continuous=True,difficulty=1)
        self.model.return_value=self.reply();self.assertTrue(self.drain(w))
        self.assertAlmostEqual(self.active()['progression']['distance_m'],MILE*.75)

    def test_unreviewed_data_cannot_be_used_to_change_training(self):
        self.practice();self.today=self.active()['schedule'][0]['date']
        self.call('endurance_run_save',date=self.today,distance_m=MILE,moving_seconds=800)
        old=copy.deepcopy(self.active());self.drain(self.coach())
        self.assertEqual(self.active(),old);self.assertEqual(self.job()['status'],'retry')
        self.assertEqual(self.records('chat_turn'),[])

    def test_explicit_pain_can_pause_even_if_completion_is_unknown(self):
        self.practice();self.today=self.active()['schedule'][0]['date']
        run=self.call('endurance_run_save',date=self.today,distance_m=MILE,moving_seconds=800)
        self.call('endurance_run_review',id=run['id'],expected_revision=0,pain=True)
        reply=self.reply();reply['changes']=[{'action':'endurance_adjust','args':{'mode':'pause'}}]
        self.drain(self.coach(reply))
        self.assertTrue(self.active()['paused']);self.assertEqual(self.job()['status'],'complete')
        self.assertIsNone(self.active()['attempts'][0]['completion'])

    def test_identical_import_refresh_does_not_create_another_review(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        self.drain(self.coach());old=copy.deepcopy(self.job())
        with self.s.connection() as db:
            run=self.s.all(db,'endurance_activity')[0];run['fetched_at']=time.time()
            self.s.put(db,'endurance_activity',run['id'],run);enqueue(self.s,db);db.commit()
        self.assertEqual(self.job(),old);self.assertFalse(self.drain())

    def test_pause_and_other_account_records_are_preserved(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1,pain=True)
        other=Store(Path(self.s.path).parent/'users'/'another'/'health.sqlite')
        other.dispatch('settings',{'request_id':'other','calorie_goal':2100})
        before=other.dispatch('status');old=copy.deepcopy(self.active())
        self.drain(self.coach())
        a=self.active();self.assertTrue(a['paused']);self.assertEqual(a['schedule'],[])
        self.assertEqual(a['pause_reason'],old['pause_reason']);self.assertEqual(other.dispatch('status'),before)

    def test_unsupported_actions_roll_back_the_entire_decision(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        for action,args in [('endurance_adjust',{'mode':'resume'}),('endurance_plan_delete',{'id':self.active()['plan_id']}),
                            ('health_log',{'weight_lb':123}),('endurance_feedback',{'completion':'completed'})]:
            with self.subTest(action=action,args=args):
                reply=self.reply();reply['changes'].append({'action':action,'args':args})
                old=copy.deepcopy(self.active());self.drain(self.coach(reply))
                self.assertEqual(self.active(),old);self.assertEqual(self.records('chat_turn'),[])
                # A fresh evidence event resets the retry budget.
                r=self.active()['attempts'][-1]
                self.call('endurance_feedback',id=r['id'],expected_revision=r['revision'],difficulty=2 if r['difficulty']==1 else 1)

    def test_increase_needs_positive_feedback_and_stays_modest(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        old=copy.deepcopy(self.active());self.drain(self.coach(self.reply(comfortable_runs=2)))
        self.assertEqual(self.active(),old)
        for _ in range(3):self.finish(distance=MILE,continuous=True,difficulty=3)
        self.drain(self.coach(self.reply(comfortable_runs=2)))
        self.assertEqual(self.active()['progression']['required_runs'],2)

    def test_new_feedback_during_inference_discards_the_old_reply(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        w=self.coach();old=copy.deepcopy(self.active())
        def model(messages):
            r=self.active()['attempts'][-1]
            self.call('endurance_feedback',id=r['id'],expected_revision=r['revision'],difficulty=3)
            return self.reply()
        self.model.side_effect=model;self.drain(w)
        self.assertEqual(self.active()['plan'],old['plan']);self.assertEqual(self.records('chat_turn'),[])
        self.assertEqual(self.job()['status'],'queued')

    def test_concurrent_plan_edit_is_not_overwritten(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        w=self.coach()
        def model(messages):self.adjust('progression',distance_m=MILE*.9);return self.reply()
        self.model.side_effect=model;self.drain(w)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],MILE*.9)
        self.assertEqual(self.records('chat_turn'),[]);self.assertEqual(self.job()['status'],'queued')

    def test_disabling_while_reviewing_stops_the_pending_change(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        w=self.coach()
        def model(messages):self.adjust('coaching',enabled=False);return self.reply()
        self.model.side_effect=model;self.drain(w)
        self.assertEqual(self.active()['progression']['distance_m'],MILE)
        self.assertEqual(self.job()['status'],'disabled');self.assertEqual(self.records('chat_turn'),[])
        self.practice()
        self.assertFalse(self.active()['auto_adjust'],'Changing a goal preserves the automatic-coaching preference')

    def test_model_failure_retries_after_restart_without_duplicate_changes(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        w=self.coach();self.model.side_effect=TimeoutError('test outage');self.drain(w)
        self.assertEqual(self.job()['status'],'retry');self.assertEqual(self.records('chat_turn'),[])
        self.drain(self.coach());self.assertEqual(self.job()['status'],'complete')
        self.assertEqual(len(self.records('chat_turn')),1)

    def test_leases_and_chat_queue_prevent_competing_jobs(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1);w=self.coach()
        with self.s.connection() as db:
            self.s.put(db,'chat_job','typing',{'id':'typing','status':'queued'});db.commit()
        self.assertFalse(self.drain(w));self.model.assert_not_called()
        with self.s.connection() as db:
            db.execute("DELETE FROM documents WHERE kind='chat_job'")
            j=self.job();j.update(status='running',lease_until=time.time()+5000);self.s.put(db,KIND,'current',j);db.commit()
        self.assertFalse(self.drain(w));self.model.assert_not_called()
        self.assertTrue(w.drain_one(self.s,'owner',now=time.time()+6000))

    def test_no_op_does_not_bump_program_revision_or_post_an_update(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1);self.adjust('pause')
        reply=self.reply();reply['changes']=[{'action':'endurance_adjust','args':{'mode':'pause'}}]
        old=copy.deepcopy(self.active());self.drain(self.coach(reply))
        self.assertEqual(self.active(),old);self.assertEqual(self.records('chat_turn'),[])

    def test_target_time_can_ease_without_changing_distance_or_history(self):
        self.practice();self.adjust('pace',target_seconds=720,distance_m=MILE)
        self.finish(distance=MILE,continuous=True,difficulty=1)
        old=copy.deepcopy(self.active());reply=self.reply()
        reply['changes']=[{'action':'endurance_adjust','args':{'mode':'pace','target_seconds':900,'distance_m':MILE}}]
        self.drain(self.coach(reply));a=self.active()
        self.assertEqual(a['progression']['distance_m'],MILE)
        self.assertAlmostEqual(a['schedule'][0]['prescription']['target_seconds'],900)
        self.assertEqual(a['attempts'],old['attempts']);self.assertEqual(a['original_schedule'],old['original_schedule'])
        self.assertAlmostEqual(a['attempts'][0]['prescription']['target_seconds'],720)
        self.assertEqual(self.job()['status'],'complete')

    def test_faster_pace_needs_feedback_and_cannot_accompany_a_distance_increase(self):
        self.practice();self.adjust('pace',target_seconds=720,distance_m=MILE)
        self.finish(distance=MILE,continuous=True,difficulty=1)
        reply=self.reply();reply['changes']=[{'action':'endurance_adjust','args':{'mode':'pace','target_seconds':700,'distance_m':MILE}}]
        old=copy.deepcopy(self.active());self.drain(self.coach(reply));self.assertEqual(self.active(),old)
        for _ in range(3):self.finish(distance=MILE,continuous=True,difficulty=3)
        old=copy.deepcopy(self.active())
        reply=self.reply();reply['changes']=[
            {'action':'endurance_adjust','args':{'mode':'pace','target_seconds':700,'distance_m':MILE}},
            {'action':'endurance_adjust','args':{'mode':'progression','distance_m':1.2*MILE}}]
        self.drain(self.coach(reply));self.assertEqual(self.active(),old)
        # The same modest pace change on its own is supported with good evidence.
        reply['changes'].pop();self.drain(self.coach(reply))
        self.assertAlmostEqual(self.active()['pace_targets']['easy']['seconds_per_m']*MILE,700)

    def test_pace_reset_and_invalid_values_preserve_original_targets(self):
        from grocery import Invalid
        self.practice();self.adjust('pace',target_seconds=800,distance_m=MILE)
        self.finish(distance=MILE,continuous=True,difficulty=3)
        old=copy.deepcopy(self.active())
        for args in ({'target_seconds':0,'distance_m':MILE},{'seconds_per_m':0},{'seconds_per_m':1,'target_seconds':600}):
            with self.assertRaises(Invalid):self.adjust('pace',**args)
        self.assertEqual(self.active(),old)
        self.adjust('pace',seconds_per_m=None)
        self.assertEqual(self.active()['pace_targets'],{})
        self.assertEqual(self.active()['attempts'],old['attempts'])

    def test_elevation_is_in_context_and_an_elevation_correction_queues_review(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=3)
        from cardio_coach import messages
        old_token=self.job()['token']
        with self.s.connection() as db:
            run=self.s.all(db,'endurance_activity')[0];run['elevation_m']=120
            self.s.put(db,'endurance_activity',run['id'],run);enqueue(self.s,db);db.commit()
        self.assertNotEqual(self.job()['token'],old_token)
        payload=json.loads(messages(self.s)[1]['content'])
        self.assertEqual(payload['endurance']['activities'][0]['elevation_m'],120)

    def test_expired_worker_cannot_commit_over_a_new_claim(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        worker=self.coach()
        def slow(messages):
            other=CardioCoach(self.s,model=lambda _:self.reply(distance_m=MILE*.9))
            other.drain_one(self.s,'owner',now=time.time()+5000)
            return self.reply(distance_m=MILE*.75)
        self.model.side_effect=slow;self.drain(worker)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],MILE*.9)
        self.assertEqual(len(self.records('chat_turn')),1)

    def test_time_based_program_can_edit_upcoming_sessions_without_rewriting_history(self):
        self.start({'mode':'time','seconds':600});self.finish(distance=2000,difficulty=1)
        # One completed easy review keeps its prescription. Shorten the next target.
        old=copy.deepcopy(self.active());workouts=copy.deepcopy(old['plan']['workouts'])
        workouts[old['cursor']]['steps'][1]['seconds']=120
        reply=self.reply();reply['changes']=[{'action':'endurance_plan_save','args':{'id':old['plan_id'],'workouts':workouts}}]
        self.drain(self.coach(reply));a=self.active()
        self.assertEqual(a['plan']['workouts'][a['cursor']]['steps'][1]['seconds'],120)
        self.assertEqual(a['attempts'],old['attempts']);self.assertEqual(a['original_schedule'],old['original_schedule'])

    def test_followup_chat_context_has_no_fake_user_message(self):
        from chat import Chat
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1);self.drain(self.coach())
        chat=Chat(self.s,'owner')
        with patch.object(chat,'connection',return_value={'name':'test'}),patch.object(chat,'model',return_value={'message':'It was based on your run feedback.','proposal':None}) as model:
            chat.send('followup','Why did you shorten that run?')
        prompt=model.call_args.args[0]
        self.assertFalse(any(m['role']=='user' and not m['content'] for m in prompt))
        self.assertTrue(any('automatic running review' in m['content'] for m in prompt))

    def test_future_custom_sessions_cannot_hide_an_increase_after_an_easier_next_run(self):
        self.start({'mode':'time','seconds':600});self.finish(distance=2000,difficulty=1)
        old=copy.deepcopy(self.active());workouts=copy.deepcopy(old['plan']['workouts'])
        workouts[old['cursor']]['steps'][1]['seconds']=120
        workouts[old['cursor']+1]['steps'][1]['seconds']=3000
        reply=self.reply();reply['changes']=[{'action':'endurance_plan_save','args':{'id':old['plan_id'],'workouts':workouts}}]
        self.drain(self.coach(reply))
        self.assertEqual(self.active(),old);self.assertEqual(self.records('chat_turn'),[])

    def test_custom_effort_can_be_reduced_without_positive_feedback(self):
        self.start({'mode':'time','seconds':600});self.finish(distance=2000,difficulty=1)
        old=copy.deepcopy(self.active());workouts=copy.deepcopy(old['plan']['workouts'])
        workouts[old['cursor']]['intensity']='hard'
        self.call('endurance_plan_save',id=old['plan_id'],expected_revision=old['plan']['revision'],workouts=workouts)
        old=copy.deepcopy(self.active());workouts[old['cursor']]['intensity']='easy'
        reply=self.reply();reply['changes']=[{'action':'endurance_plan_save','args':{'id':old['plan_id'],'workouts':workouts}}]
        self.drain(self.coach(reply))
        self.assertEqual(self.active()['plan']['workouts'][old['cursor']]['intensity'],'easy')
        self.assertEqual(self.active()['attempts'],old['attempts']);self.assertEqual(self.job()['status'],'complete')

    def test_new_data_is_processed_by_the_server_worker_without_a_browser(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        w=self.coach()
        with self.s.connection() as db:
            j=self.job();j['available_at']=0;self.s.put(db,KIND,'current',j);db.commit()
        w.start()
        try:
            deadline=time.time()+5
            while time.time()<deadline and self.job()['status']!='complete':time.sleep(.02)
            self.assertEqual(self.job()['status'],'complete')
            self.assertEqual(len(self.records('chat_turn')),1)
        finally:
            w.close();w.thread.join(timeout=2)

    def test_failed_jobs_stop_retrying_until_new_evidence_arrives(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=1)
        w=self.coach();self.model.side_effect=TimeoutError('test outage')
        for _ in range(3):self.drain(w)
        self.assertEqual(self.job()['status'],'failed');self.assertFalse(self.drain(w))
        self.assertEqual(self.model.call_count,3)
        r=self.active()['attempts'][-1]
        self.call('endurance_feedback',id=r['id'],expected_revision=r['revision'],difficulty=2)
        self.assertEqual(self.job()['status'],'queued');self.assertEqual(self.job()['attempts'],0)


if __name__=='__main__':unittest.main()
