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
            'days':self.days,**extra})

    def test_chat_saves_scoped_plan_without_changing_actuals_or_body_goals(self):
        chat = Chat(self.store, 'synthetic')
        def reply(messages):
            self.assertIn('nutrition_target_plan', messages[0]['content'])
            self.assertIn('nutrition_targets', messages[1]['content'])
            return {'message':'Here are the dates.', 'proposal':{'action':'nutrition_target_plan',
                'args':{'days':self.days}}}
        with patch.object(chat,'connection',return_value={'provider':'codex'}), patch.object(chat,'model',side_effect=reply):
            result=chat.send('synthetic-plan','Save the temporary targets we agreed.')
        self.assertTrue(result.get('saved'), result.get('assistant'))
        plan=self.store.dispatch('nutrition_targets')['plans'][0]
        self.assertEqual(plan['days'], self.days)
        for day,calories,protein in [('2026-12-01',2100,125),('2026-12-02',1800,135),
                                     ('2026-12-04',1600,125),('2026-12-06',2100,125)]:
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
        self.assertEqual(days['2026-12-04']['calorie_goal'],2050)
        self.assertEqual(days['2026-12-05']['calorie_goal'],1950)
        self.assertNotIn('shared_allowance',str(resolved))
        self.assertNotIn('food_budget_cal',str(resolved))
        self.assertNotIn('Weekend drinks',str(resolved))
        with self.store.connection() as db:
            self.assertEqual(self.store.get(db,'nutrition_target_plan','old'),legacy)
        saved=self.store.dispatch('nutrition_target_plan',{'id':'old','expected_revision':3,
            'request_id':'retry-from-old-client','days':legacy['days'],'shared_allowance':legacy['shared_allowance']})
        self.assertEqual(saved,{**resolved['plans'][0],'revision':4})

    def test_old_pending_proposals_save_only_daily_totals(self):
        self.save(days=[{'date':d} for d in self.allowance['dates']],shared_allowance=self.allowance)
        targets=self.store.dispatch('nutrition_targets')['days']
        for row in targets.values():
            self.assertEqual(row['calorie_goal'],450)
            self.assertNotIn('shared_allowance',row)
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

    def test_priority_rollover_uses_closed_actuals_and_preserves_fixed_protein(self):
        week = '2026-11-29'
        wed, sat = '2026-12-02', '2026-12-05'
        self.save()
        rule = {'week_start': week, 'daily_offset': -350, 'priority_date': sat,
                'daily_calories': 1650, 'from_date': wed}
        with patch.object(self.store, 'current_day', return_value=wed):
            self.store.dispatch('daily_update', {'request_id':'w', 'date':wed, 'calories':1500})
            # Missing calorie entries (including days with weight only) keep their allocation.
            self.store.dispatch('daily_update', {'request_id':'wt', 'date':week, 'weight_lb':150})
            self.store.dispatch('nutrition_target_plan', {'request_id':'rolling', 'id':'roll', 'rolling':rule})
            def days():
                return self.store.dispatch('nutrition_targets')['days']
            baseline = days()[sat]['calorie_goal']
            self.assertEqual(baseline, 7*2050 - 3*2050 - 3*1650)
            self.assertEqual(days()[wed]['protein_goal_g'],135)
            self.assertEqual(days()[wed]['calorie_goal'],1650)
            def finish(value,revision,request):
                return self.store.dispatch('nutrition_target_plan', {'id':'roll','expected_revision':revision,'request_id':request,
                    'day_status':{'date':wed,'finished':value}})
            finish(True,1,'close')
            self.assertEqual(days()[sat]['calorie_goal'],baseline+150)
            finish(True,1,'close')
            self.assertEqual(days()[sat]['carry_calories'],150)
            self.store.dispatch('daily_update', {'request_id':'correct','date':wed,'calories':1750})
            self.assertEqual(self.store.dispatch('day_plan',{'date':sat})['calorie_goal'],baseline-100)
            finish(False,2,'reopen')
            self.assertEqual(days()[sat]['calorie_goal'],baseline)
            self.store.dispatch('settings',{'request_id':'maintenance','tdee':2500})
            self.assertEqual(days()[sat]['calorie_goal'],baseline)
        with patch.object(self.store, 'current_day', return_value='2026-12-03'):
            self.assertEqual(days()[sat]['calorie_goal'],baseline-100)
            self.store.dispatch('nutrition_target_plan',{'id':'roll','expected_revision':3,'remove':True,'request_id':'end'})
            self.assertEqual(days()[sat]['calorie_goal'],1500)

    def test_even_distribution_and_priority_midweek(self):
        week = '2026-11-29'
        with patch.object(self.store, 'current_day', return_value='2026-12-02'):
            self.store.dispatch('daily_update',{'request_id':'sun','date':week,'calories':1400})
            # Two unlogged past days hold their then-current budgets; Sunday's 600 is shared over six days.
            rule = {'week_start':week,'average_calories':2000}
            def put(rule, revision, key):
                return self.store.dispatch('nutrition_target_plan',{'id':'roll','rolling':rule,'expected_revision':revision,'request_id':key})
            put(rule,0,'even')
            def target(day): return self.store.dispatch('day_plan',{'date':day})['calorie_goal']
            self.assertEqual(target('2026-12-02'),2100)
            self.assertEqual(target('2026-12-06'),2100)  # account baseline outside the week
            for bad in ({**rule,'priority_date':'2026-12-06'},{**rule,'daily_offset':-350},{**rule,'daily_calories':1650}):
                with self.assertRaises(Invalid): put(bad,1,'bad')
            with self.assertRaises(Invalid):
                self.store.dispatch('nutrition_target_plan',{'id':'roll','expected_revision':1,'request_id':'empty',
                    'day_status':{'date':'2026-12-02','finished':True}})
            put({**rule,'priority_date':'2026-12-01','daily_calories':1800},1,'mid')
            self.store.dispatch('daily_update',{'request_id':'tue','date':'2026-12-01','calories':3000})
            self.assertEqual(target('2026-12-01'),3600)
            self.assertEqual(target('2026-12-02'),1950)
            self.store.dispatch('daily_update',{'request_id':'overspent','date':week,'calories':18000})
            self.assertEqual(target('2026-12-01'),0)
            self.assertEqual(target('2026-12-02'),0)

    def test_chat_saves_rolling_rule_and_finishes_today_without_relogging(self):
        today='2026-12-02'
        self.store.dispatch('daily_update', {'request_id':'intake','date':today,'calories':1500})
        chat=Chat(self.store,'synthetic')
        def reply(messages):
            self.assertIn('daily_offset:-350',messages[0]['content'])
            return {'message':'Saved.', 'proposal':{'action':'nutrition_target_plan','args':{
                'rolling':{'week_start':'2026-11-29','daily_offset':-350,'priority_date':'2026-12-05','daily_calories':1650},
                'day_status':{'date':today,'finished':True}}}}
        with patch.object(self.store,'current_day',return_value=today), patch.object(chat,'connection',return_value={'provider':'codex'}), patch.object(chat,'model',side_effect=reply):
            result=chat.send('budget-test','Average 350 below maintenance and put the extra on Saturday. I’m done eating today.')
            self.assertTrue(result.get('saved'), result.get('assistant'))
            self.assertEqual(self.store.dispatch('nutrition_targets')['days']['2026-12-05']['carry_calories'],150)
            self.assertEqual(self.store.dispatch('daily',{'date':today})['calories'],1500)
