from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chat import Chat
from grocery import Invalid, Store


class TemporaryTargets(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(Path(directory.name) / 'test.sqlite')
        self.store.dispatch('settings', {'request_id':'base','tdee':2400,'calorie_offset':-300,
                                        'protein_goal_g':125,'calorie_reserve':100,'chat_auto_save':True})
        self.days = [{'date':'2026-12-02','calorie_goal':1800,'protein_goal_g':135},
                     {'date':'2026-12-04','calorie_goal':1600}, {'date':'2026-12-05','calorie_goal':1500}]
        self.allowance = {'calories':900,'dates':['2026-12-04','2026-12-05']}

    def save(self, **extra):
        return self.store.dispatch('nutrition_target_plan', {'request_id':'first','id':'week',
            'days':self.days,'shared_allowance':self.allowance,**extra})

    def test_chat_saves_scoped_plan_without_changing_actuals_or_body_goals(self):
        chat = Chat(self.store, 'synthetic')
        def reply(messages):
            self.assertIn('nutrition_target_plan', messages[0]['content'])
            self.assertIn('nutrition_targets', messages[1]['content'])
            return {'message':'Here are the dates.', 'proposal':{'action':'nutrition_target_plan',
                'args':{'days':self.days,'shared_allowance':self.allowance}}}
        with patch.object(chat,'connection',return_value={'provider':'codex'}), patch.object(chat,'model',side_effect=reply):
            result=chat.send('synthetic-plan','Save the temporary targets we agreed.')
        self.assertTrue(result.get('saved'), result.get('assistant'))
        plan=self.store.dispatch('nutrition_targets')['plans'][0]
        self.assertEqual(plan['days'], self.days)
        for day,calories,protein in [('2026-12-01',2100,125),('2026-12-02',1800,135),
                                     ('2026-12-04',None,125),('2026-12-06',2100,125)]:
            summary=self.store.dispatch('day_plan',{'date':day})
            self.assertEqual((summary['calorie_goal'],summary['protein_minimum_g']), (calories,protein))
        self.assertEqual(self.store.dispatch('status')['settings']['calorie_offset'],-300)
        self.assertFalse(self.store.dispatch('nutrition'))
        self.assertFalse(self.store.dispatch('goals'))
        with self.store.connection() as db:
            self.store.put(db,'plan','2026-11-29',{'week':'2026-11-29','meals':[]})
            db.commit()
        fri=self.store.dispatch('plan_assessments')[0]['days'][5]
        self.assertEqual(fri['meal_calorie_budget'],1500)

    def test_old_categorized_plans_resolve_as_one_budget_without_rewriting_records(self):
        legacy={'id':'old','revision':3,'days':[
            {'date':'2026-12-01','calorie_goal':1850,'food_budget_cal':1550},
            {'date':'2026-12-02','food_budget_cal':1700},
            {'date':'2026-12-04','food_budget_cal':1600},
            {'date':'2026-12-05','food_budget_cal':1500}],
            'shared_allowance':{**self.allowance,'label':'Weekend drinks'}}
        with self.store.connection() as db:
            self.store.put(db,'nutrition_target_plan','old',legacy)
            db.commit()
        resolved=self.store.dispatch('nutrition_targets')
        days=resolved['days']
        self.assertEqual(days['2026-12-01']['calorie_goal'],1850)
        self.assertEqual(days['2026-12-02']['calorie_goal'],1700)
        for date,base in [('2026-12-04',1600),('2026-12-05',1500)]:
            self.assertEqual(days[date]['base_calories'],base)
            self.assertIsNone(days[date]['calorie_goal'])
            self.assertEqual(days[date]['shared_allowance'],self.allowance)
        self.assertNotIn('food_budget_cal',str(resolved))
        self.assertNotIn('Weekend drinks',str(resolved))
        with self.store.connection() as db:
            self.assertEqual(self.store.get(db,'nutrition_target_plan','old'),legacy)
        saved=self.store.dispatch('nutrition_target_plan',{'id':'old','expected_revision':3,
            'request_id':'retry-from-old-client','days':legacy['days'],'shared_allowance':legacy['shared_allowance']})
        self.assertEqual(saved,{**resolved['plans'][0],'revision':4})

    def test_whole_amount_shared_has_no_invented_daily_base(self):
        self.save(days=[{'date':d} for d in self.allowance['dates']])
        targets=self.store.dispatch('nutrition_targets')['days']
        for row in targets.values():
            self.assertIsNone(row['base_calories'])
            self.assertIsNone(row['calorie_goal'])
            self.assertEqual(row['shared_allowance'],self.allowance)
        with self.assertRaises(Invalid):
            self.save(request_id='empty',expected_revision=1,days=[{'date':'2026-12-01'}],shared_allowance=None)

    def test_edit_clear_retry_and_conflicts(self):
        self.save()
        self.assertEqual(self.save()['revision'],1)
        with self.assertRaises(Invalid): self.save(id='other',request_id='overlap')
        with self.assertRaises(Invalid): self.save(request_id='stale')
        with self.assertRaises(Invalid): self.save(request_id='invalid',expected_revision=1,
            shared_allowance={**self.allowance,'dates':['2026-12-03','2026-12-04']})
        updated=self.save(request_id='edit',expected_revision=1,days=self.days[:1],shared_allowance=None)
        self.assertEqual(updated['revision'],2)
        self.assertEqual(self.store.dispatch('day_plan',{'date':'2026-12-04'})['calorie_goal'],2100)
        self.store.dispatch('nutrition_target_plan',{'id':'week','remove':True,'expected_revision':2,'request_id':'delete'})
        self.assertFalse(self.store.dispatch('nutrition_targets')['days'])
