import copy
import unittest
from unittest.mock import patch

from grocery import Invalid
from endurance_goals import MILE
from tests import test_chat_endurance as chat_fixtures
from tests import test_cardio_practice as practice_fixtures


class ProgressionEditTests(unittest.TestCase):
    setUp=practice_fixtures.PracticeTests.setUp
    tearDown=practice_fixtures.PracticeTests.tearDown
    call=practice_fixtures.PracticeTests.call
    view=practice_fixtures.PracticeTests.view
    active=practice_fixtures.PracticeTests.active
    review=practice_fixtures.PracticeTests.review
    adjust=practice_fixtures.PracticeTests.adjust
    start=practice_fixtures.PracticeTests.start
    finish=practice_fixtures.PracticeTests.finish
    practice=practice_fixtures.PracticeTests.practice

    def test_agent_can_choose_initial_repetitions_and_increment(self):
        self.practice(progression={'comfortable_runs':6,'increase_m':MILE*.05})
        a=self.active();self.assertEqual(a['progression']['required_runs'],6)
        self.assertEqual([w['steps'][1]['distance_m'] for w in a['plan']['workouts'][:6]],[MILE]*6)
        self.assertAlmostEqual(a['plan']['workouts'][6]['steps'][1]['distance_m'],1.05*MILE)

    def test_changes_preserve_credit_history_and_prior_progression(self):
        self.practice()
        for _ in range(4):self.finish(distance=MILE*1.1,continuous=True,difficulty=3)
        old=copy.deepcopy(self.active())
        self.adjust('progression',comfortable_runs=6,increase_m=MILE*.05)
        a=self.active()
        self.assertEqual(a['id'],old['id']);self.assertEqual(a['cursor'],4)
        self.assertEqual(a['attempts'],old['attempts'])
        self.assertEqual(a['original_schedule'],old['original_schedule'])
        self.assertEqual(a['plan']['workouts'][:4],old['plan']['workouts'][:4])
        self.assertEqual(a['progression']['comfortable_runs'],1)
        self.assertEqual(a['progression']['required_runs'],6)
        self.assertAlmostEqual(a['progression']['next_distance_m'],1.15*MILE)
        for _ in range(4):self.finish(distance=MILE*1.1,continuous=True,difficulty=3)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],1.1*MILE)
        self.finish(distance=MILE*1.1,continuous=True,difficulty=3)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],1.15*MILE)

    def test_changed_dose_does_not_reuse_old_attempts_or_resume(self):
        self.practice()
        self.finish(distance=MILE,continuous=True,difficulty=3)
        self.finish(distance=MILE,continuous=True,difficulty=2)
        self.adjust('pause');old=copy.deepcopy(self.active())
        self.adjust('progression',distance_m=MILE*.75,comfortable_runs=4)
        a=self.active()
        self.assertEqual(a['cursor'],1)
        self.assertTrue(a['paused']);self.assertEqual(a['schedule'],[])
        self.assertEqual(a['attempts'],old['attempts'])
        self.assertEqual(a['original_schedule'],old['original_schedule'])
        self.assertEqual(a['progression']['comfortable_runs'],0)
        self.assertAlmostEqual(a['progression']['distance_m'],MILE*.75)
        self.adjust('resume')
        for _ in range(4):self.finish(distance=MILE*.75,continuous=True,difficulty=3)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],MILE*.85)

    def test_missing_feedback_and_difficulty_still_hold_customized_rule(self):
        self.practice(progression={'comfortable_runs':2,'increase_m':MILE*.05})
        for _ in range(3):self.finish(distance=MILE,continuous=True)
        self.assertEqual(self.active()['cursor'],1)
        self.finish(distance=MILE,continuous=True,difficulty=3)
        self.finish(distance=MILE,continuous=True,difficulty=2)
        self.assertEqual(self.active()['progression']['comfortable_runs'],0)
        for _ in range(2):self.finish(distance=MILE,continuous=True,difficulty=3)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],1.05*MILE)

    def test_stale_invalid_and_pending_changes_leave_plan_unchanged(self):
        self.practice();old=copy.deepcopy(self.active())
        for args in ({'comfortable_runs':0},{'comfortable_runs':True},{'increase_m':0},
                     {'increase_m':10000},{'distance_m':6000},{}):
            with self.assertRaises(Invalid):self.adjust('progression',**args)
            self.assertEqual(self.active(),old)
        with self.assertRaises(Invalid):
            self.call('endurance_adjust',mode='progression',enrollment_id=old['id'],expected_revision=0,comfortable_runs=4)
        self.today=self.active()['schedule'][0]['date']
        self.call('endurance_run_save',date=self.today,distance_m=MILE,moving_seconds=800)
        pending=copy.deepcopy(self.active())
        with self.assertRaisesRegex(Invalid,'Review the pending run'):
            self.adjust('progression',comfortable_runs=4)
        self.assertEqual(self.active(),pending)

    def test_repeated_edits_keep_the_latest_rules_and_review_corrections_still_apply(self):
        self.practice()
        for _ in range(2):self.finish(distance=MILE,continuous=True,difficulty=3)
        self.adjust('progression',comfortable_runs=6,increase_m=MILE*.05)
        self.adjust('progression',comfortable_runs=4)
        a=self.active();self.assertEqual(a['progression']['comfortable_runs'],2)
        self.assertEqual(a['progression']['required_runs'],4)
        self.finish(distance=MILE,continuous=True,difficulty=3)
        self.finish(distance=MILE,continuous=True,difficulty=3)
        self.assertAlmostEqual(self.active()['progression']['distance_m'],MILE*1.05)
        first=self.active()['attempts'][0]
        self.call('endurance_feedback',id=first['id'],expected_revision=first['revision'],completion='shortened')
        self.assertEqual(self.active()['cursor'],0)

    def test_schedule_edit_after_progression_edit_retains_rules(self):
        self.practice();self.finish(distance=MILE,continuous=True,difficulty=3)
        self.adjust('progression',comfortable_runs=4,increase_m=MILE*.05)
        a=self.active();p=a['plan']
        self.call('endurance_plan_save',id=p['id'],expected_revision=p['revision'],weekdays=[1,3,5])
        self.assertEqual(self.active()['progression'],a['progression'])
        self.assertEqual(self.active()['original_schedule'],a['original_schedule'])
        self.assertEqual(self.active()['plan']['progression_policy'],p['progression_policy'])


class AgentProgressionTests(unittest.TestCase):
    setUp=chat_fixtures.ChatEnduranceTests.setUp
    tearDown=chat_fixtures.ChatEnduranceTests.tearDown
    send=chat_fixtures.ChatEnduranceTests.send

    def begin(self):
        self.send([{'action':'endurance_start','args':{'paused':True,'plan':{'kind':'goal','starting_point':{'mode':'practice','distance_m':MILE}}}}])
        return self.s.dispatch('endurance')['active']

    def test_chat_updates_selected_plan_atomically_and_retries_once(self):
        old=self.begin()
        result=self.send([
            {'action':'endurance_plan_save','args':{'id':old['plan_id'],'weekdays':[1,3,5]}},
            {'action':'endurance_adjust','args':{'mode':'progression','comfortable_runs':6,'increase_m':MILE*.05}}])
        a=self.s.dispatch('endurance')['active']
        self.assertTrue(result['saved']);self.assertEqual(a['id'],old['id'])
        self.assertEqual(a['plan']['weekdays'],[1,3,5]);self.assertTrue(a['paused'])
        self.assertEqual(a['progression']['required_runs'],6)
        self.assertEqual(a['original_schedule'],old['original_schedule'])
        self.assertTrue(self.context['endurance']['planning_summary']['progression_edit']['supported'])
        with patch.object(self.c,'connection',return_value={'name':'test'}),patch.object(self.c,'model') as model:
            self.c.send(result['id'],result['user'])
        model.assert_not_called();self.assertEqual(self.s.dispatch('endurance')['active'],a)

    def test_bad_rule_rolls_back_schedule_edit_in_same_proposal(self):
        old=self.begin()
        with self.assertRaises(Invalid):self.send([
            {'action':'endurance_plan_save','args':{'id':old['plan_id'],'weekdays':[1,3,5]}},
            {'action':'endurance_adjust','args':{'mode':'progression','comfortable_runs':0}}])
        self.assertEqual(self.s.dispatch('endurance')['active'],old)

    def test_a_concurrent_change_is_not_overwritten_by_the_agent(self):
        old=self.begin()
        def model(messages):
            self.s.dispatch('endurance_adjust',{'request_id':'concurrent','enrollment_id':old['id'],
                'expected_revision':old['revision'],'mode':'progression','comfortable_runs':5})
            return {'message':'Updated.','proposal':{'action':'endurance_adjust','args':{'mode':'progression','comfortable_runs':6}}}
        with patch.object(self.c,'connection',return_value={'name':'test'}),patch.object(self.c,'model',side_effect=model):
            with self.assertRaisesRegex(Invalid,'changed while replying'):
                self.c.send('stale-agent','Use six comfortable runs now.')
        self.assertEqual(self.s.dispatch('endurance')['active']['progression']['required_runs'],5)

    def test_review_setting_keeps_changes_pending_until_user_accepts(self):
        old=self.begin()
        self.s.dispatch('settings',{'request_id':'review-mode','chat_auto_save':False})
        result=self.send([{'action':'endurance_adjust','args':{'mode':'progression','comfortable_runs':4}}])
        self.assertFalse(result.get('saved'));self.assertEqual(self.s.dispatch('endurance')['active'],old)
        # The prepared proposal uses the same account-bound, validated action as approval.
        proposal=result['proposal']
        self.s.dispatch(proposal['action'],dict(proposal['args'],request_id='approved-edit'))
        self.assertEqual(self.s.dispatch('endurance')['active']['progression']['required_runs'],4)


if __name__=='__main__':unittest.main()
