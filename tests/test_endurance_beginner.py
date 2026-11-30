import copy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import unittest
from grocery import Store
from endurance import BEGINNER_ID
from tests import test_endurance as fixtures


class BeginnerProgramTests(unittest.TestCase):
    setUp=fixtures.EnduranceTests.setUp
    tearDown=fixtures.EnduranceTests.tearDown
    call=fixtures.EnduranceTests.call
    view=fixtures.EnduranceTests.view
    active=fixtures.EnduranceTests.active

    def test_reading_is_read_only_and_default_is_beginner_not_inferred_ability(self):
        self.call('endurance_run_save',distance_m=10000,moving_seconds=3600,continuous=True,intensity='easy')
        self.assertTrue(self.view()['beginner_available'])
        self.assertEqual(self.view()['plans'],[])
        self.assertIsNone(self.active())
        self.assertTrue(self.call('endurance_beginner')['created'])
        a=self.active();p=a['plan']
        self.assertEqual(p['name'],'Beginner 5K')
        self.assertEqual(p['target_distance_m'],5000)
        self.assertEqual(p['starting_point'],{'mode':'new','seconds':0})
        self.assertEqual(p['weekdays'],[0,2,4])
        self.assertEqual([r['seconds'] for r in p['workouts'][0]['steps'] if r['kind']=='run'],[60]*8)
        self.assertEqual(a['cursor'],0)
        self.assertTrue(all(m['achieved_date'] is None for m in a['milestones']))
        self.assertFalse(self.view()['beginner_available'])

    def test_duplicate_and_concurrent_initializers_create_one_enrollment(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.call('endurance_beginner'),range(8)))
        self.assertEqual(sum(r['created'] for r in results),1)
        self.assertEqual(len(self.view()['plans']),1)
        original=copy.deepcopy(self.active())
        self.call('endurance_beginner')
        self.assertEqual(self.active(),original)
        with self.s.connection() as db:self.assertEqual(len(self.s.all(db,'endurance_enrollment')),1)

    def test_default_preserves_active_saved_paused_and_deleted_programs(self):
        self.call('endurance_beginner');original=copy.deepcopy(self.active())
        self.call('endurance_adjust',mode='pause',enrollment_id=original['id'],expected_revision=original['revision'])
        paused=copy.deepcopy(self.active());self.call('endurance_beginner');self.assertEqual(self.active(),paused)
        p=paused['plan']
        self.call('endurance_plan_delete',id=p['id'],expected_revision=p['revision'],expected_state_revision=self.view()['state']['revision'])
        self.assertFalse(self.view()['beginner_available'])
        self.assertFalse(self.call('endurance_beginner')['created'])
        self.assertIsNone(self.active())
        self.assertEqual(self.view()['plans'],[])

    def test_existing_saved_plan_is_not_activated_or_overwritten(self):
        self.call('endurance_plan_save',name='My program',expected_revision=0)
        before=self.view();self.assertFalse(self.call('endurance_beginner')['created'])
        self.assertEqual(self.view(),before)

    def test_units_and_account_isolation(self):
        other=Store(Path(self.tmp.name)/'other.sqlite')
        self.call('settings',unit_system='metric')
        self.call('endurance_beginner')
        self.assertEqual(self.active()['plan']['distance_units'],'metric')
        self.assertEqual(other.dispatch('endurance')['plans'],[])
        other.dispatch('endurance_beginner',{'request_id':'default'})
        self.assertEqual(other.dispatch('endurance')['active']['plan_id'],BEGINNER_ID)
        self.assertEqual(other.dispatch('endurance')['active']['plan']['distance_units'],'imperial')
        self.assertEqual(self.active()['plan']['distance_units'],'metric')
