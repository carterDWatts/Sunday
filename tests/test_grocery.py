import concurrent.futures
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grocery import Store, Invalid, ROOT, convert


class GroceryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(Path(self.tmp.name) / 'test.sqlite')
        self.n = 0
        self.call('catalogue_import', catalogue=json.loads((ROOT/'tests/fixtures/catalogue.json').read_text()))
        self.recipe = self.s.dispatch('recipes', {'recipe_id':'7'})
        self.steak = self.recipe['ingredients'][0]['item_id']

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, action, **args):
        self.n += 1
        return self.s.dispatch(action, {'request_id': f'test-{self.n}', **args})

    def test_backdated_recipe_updates_only_its_day(self):
        self.count_recipe()
        self.call('meal', event_id='backdated', recipe_id='7', prepared=1, eaten=1, date='2026-11-14')
        self.assertEqual(self.s.dispatch('daily', {'date':'2026-11-14'})['calories'], self.recipe['calories'])
        self.assertIsNone(self.s.dispatch('daily', {'date':'2026-11-15'}))

    def test_quick_meal_defaults_to_today_and_undo_restores_stock(self):
        self.count_recipe()
        before=self.qty(self.steak)
        event=self.call('meal',event_id='quick',recipe_id='7',prepared=1,eaten=1)
        self.assertEqual(event['date'],self.s.dispatch('status',{})['today'])
        self.assertEqual(event['calories'],self.recipe['calories'])
        self.assertLess(self.qty(self.steak),before)
        self.call('meal',event_id='quick',recipe_id='7',expected_revision=event['revision'],prepared=0,eaten=0,date=event['date'])
        self.assertEqual(self.qty(self.steak),before)
        self.assertEqual(self.s.dispatch('daily',{'date':event['date']})['calories'],0)

    def count_recipe(self, amount=100):
        for line in self.recipe['ingredients']:
            if line['quantity'] is not None:
                self.call('count', item_id=line['item_id'], quantity=amount)

    def qty(self, iid):
        return next(i['quantity'] for i in self.s.dispatch('inventory') if i['item_id']==iid)

    def product(self, iid=None):
        return self.call('product', product_id='steak-pack', item_id=iid or self.steak, name='Test steak',
                         pack_quantity=1, unit='lb', price=12, retailer='Test shop', url='https://example.test/steak',
                         label_source='Test fixture label', label_checked=True, peanut_suitable=True)

    def order(self):
        self.product()
        start = datetime.now(timezone.utc) + timedelta(days=1)
        end = start + timedelta(hours=2)
        w = {'start':start.isoformat(), 'end':end.isoformat()}
        self.call('settings', home_windows=[w], budget=30)
        self.call('order_draft', order_id='order1', retailer='Test shop', lines=[{'product_id':'steak-pack','packs':1}], window=w, fees=3, tax=0, tip=0)
        self.call('order_placed', order_id='order1', reviewed_by_user=True, actual_total=15, confirmation='test-confirmation')

    def test_catalogue_whole_meal(self):
        self.assertEqual(self.s.dispatch('status')['recipes'],7)
        event = self.call('meal', event_id='dinner',recipe_id='7')
        self.assertEqual((event['calories'],event['protein'],event['prepared'],event['eaten']),(710,61,1,1))

    def test_retry_and_conflicting_retry(self):
        self.count_recipe()
        a = {'request_id':'same-message','event_id':'dinner','recipe_id':'7'}
        first = self.s.dispatch('meal',a)
        self.assertEqual(first,self.s.dispatch('meal',a))
        self.assertEqual(self.qty(self.steak),92)
        with self.assertRaises(Invalid):
            self.s.dispatch('meal',{**a,'eaten':0})

    def test_concurrent_retry(self):
        self.count_recipe()
        a={'request_id':'concurrent','event_id':'dinner','recipe_id':'7'}
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results=list(pool.map(lambda _: self.s.dispatch('meal',a),range(12)))
        self.assertTrue(all(r==results[0] for r in results))
        self.assertEqual(self.qty(self.steak),92)

    def test_leftovers_and_correction(self):
        self.count_recipe()
        self.call('meal',event_id='batch',recipe_id='7',prepared=3,eaten=1)
        self.assertEqual(self.qty(self.steak),76)
        self.assertEqual(self.qty('batch:batch'),2)
        self.call('meal',event_id='lunch',mode='leftover',batch_id='batch:batch')
        self.assertEqual(self.qty(self.steak),76)
        self.assertEqual(self.qty('batch:batch'),1)
        self.call('meal',event_id='lunch',expected_revision=1,mode='leftover',batch_id='batch:batch',eaten=0.5)
        self.assertEqual(self.qty('batch:batch'),1.5)
        jobs=self.s.dispatch('nutrition')
        self.assertEqual(sum(j['calories'] for j in jobs),1065)

    def test_prepared_balance_can_be_corrected_and_removed(self):
        self.call('meal',event_id='pot',recipe_id='7',prepared=6,eaten=2)
        self.call('count',item_id='batch:pot',quantity=2.5)
        self.call('stock_change',event_id='clear',item_id='batch:pot',kind='remove',quantity='remaining')
        self.assertEqual(self.s.dispatch('inventory',{'prepared_only':True}),[])
        self.assertEqual(len(self.s.dispatch('nutrition')),1)
        with self.assertRaises(Invalid):
            self.call('count',item_id='batch:missing',name='New batch',unit='serving',state='prepared',quantity=4)

    def test_prepared_batch_eaten_over_several_days(self):
        self.count_recipe()
        self.call('meal',event_id='pot',recipe_id='7',prepared=6,eaten=0,date='2026-11-15')
        self.assertEqual(self.s.dispatch('nutrition'),[])
        self.assertIsNone(self.s.dispatch('daily',{'date':'2026-11-15'}))
        expected_stock=self.qty(self.steak)
        self.call('plan_slot',date='2026-11-16',slot='lunch',recipe_id='7',servings=1)
        params=dict(mode='leftover',event_id='serving',batch_id='batch:pot',date='2026-11-16',plan_slot='lunch',eaten=1)
        event=self.call('meal',**params)
        batch=self.s.dispatch('inventory',{'prepared_only':True})[0]
        self.assertEqual((batch['quantity'],batch['servings_made']),(5,6))
        self.assertEqual(self.call('plan',week='2026-11-15')['meals'][0]['status'],'cooked')
        self.assertEqual(self.s.dispatch('nutrition')[0]['quantity_text'],'1 serving')
        for day,count in [('2026-11-14',1),('2026-11-17',6)]:
            with self.assertRaises(Invalid):
                self.call('meal',event_id='bad',mode='leftover',batch_id='batch:pot',date=day,eaten=count)
        self.call('meal',**{**params,'expected_revision':event['revision'],'eaten':0})
        self.assertEqual(self.call('plan',week='2026-11-15')['meals'][0]['status'],'planned')
        self.assertEqual(self.qty('batch:pot'),6)
        self.assertEqual(self.s.dispatch('nutrition'),[])
        self.assertEqual(self.qty(self.steak),expected_stock)

    def test_correction_of_fresh_meal(self):
        self.count_recipe()
        self.call('meal',event_id='dinner',recipe_id='7')
        self.call('meal',event_id='dinner',expected_revision=1,recipe_id='7',prepared=.5,eaten=.5)
        self.assertEqual(self.qty(self.steak),96)
        self.assertEqual(sum(j['calories'] for j in self.s.dispatch('nutrition')),355)

    def test_consumed_batch_correction_rolls_back(self):
        self.count_recipe()
        self.call('meal',event_id='batch',recipe_id='7',prepared=3,eaten=1)
        self.call('meal',event_id='lunch',mode='leftover',batch_id='batch:batch')
        with self.assertRaises(Invalid):
            self.call('meal',event_id='batch',expected_revision=1,recipe_id='7',prepared=1,eaten=1)
        self.assertEqual(self.qty(self.steak),76)
        self.assertEqual(self.qty('batch:batch'),1)

    def test_unknown_stock_still_logs_nutrition(self):
        e=self.call('meal',event_id='dinner',recipe_id='7')
        self.assertEqual(e['stock_status'],'needs reconciliation')
        self.assertIsNone(self.qty(self.steak))
        self.assertEqual(len(self.s.dispatch('nutrition')),1)

    def test_stock_shortage_not_negative(self):
        self.call('count',item_id=self.steak,quantity=4)
        e=self.call('meal',event_id='dinner',recipe_id='7')
        self.assertEqual(self.qty(self.steak),4)
        self.assertTrue(any(x['reason']=='insufficient stock' for x in e['unresolved']))

    def test_units(self):
        self.assertEqual(convert(1,'lb','oz'),16)
        self.assertEqual(convert(1,'US cup','tbsp'),16)
        with self.assertRaises(Invalid):convert(1,'fl oz','oz')

    def test_shopping_rounds_and_unknown(self):
        self.call('count',item_id=self.steak,quantity=8)
        self.product()
        cart=self.s.dispatch('shopping',{'meals':[{'recipe_id':'7','servings':2}]})
        line=next(i for i in cart['items'] if i['item_id']==self.steak)
        self.assertEqual((line['shortage'],line['packs'],line['expected_remaining']),(8,1,8))
        self.assertFalse(cart['ready'])
        unknown=next(i for i in cart['items'] if i['on_hand'] is None)
        self.assertIsNone(unknown['shortage'])

    def test_plan_never_changes_stock(self):
        self.count_recipe()
        self.call('plan',week='2026-11-15',meals=[{'date':'2026-11-15','slot':'dinner','recipe_id':'7'}])
        self.assertEqual(self.qty(self.steak),100)
        with self.assertRaises(Invalid):
            self.call('plan',week='2026-11-16',meals=[])

    def test_product_requires_label_check(self):
        with self.assertRaises(Invalid):
            self.call('product',product_id='bad',item_id=self.steak,name='steak',pack_quantity=16,unit='oz',price=12)

    def test_delivery_requires_full_home_window(self):
        self.product()
        start=datetime.now(timezone.utc)+timedelta(days=1)
        self.call('settings',home_windows=[{'start':start.isoformat(),'end':(start+timedelta(hours=1)).isoformat()}])
        with self.assertRaises(Invalid):
            self.call('order_draft',order_id='x',retailer='Test shop',lines=[{'product_id':'steak-pack','packs':1}],
                      window={'start':start.isoformat(),'end':(start+timedelta(hours=2)).isoformat()})

    def test_receipt_cumulative_and_missing(self):
        self.call('count',item_id=self.steak,quantity=0)
        self.order()
        self.assertEqual(self.qty(self.steak),0)
        lines=[{'product_id':'steak-pack','total_received_quantity':8,'unit':'oz','location':'fridge'}]
        order=self.call('receive',order_id='order1',lines=lines)
        self.assertEqual(order['status'],'partially_received')
        self.assertEqual(self.qty(self.steak),8)
        self.call('receive',order_id='order1',lines=lines)
        self.assertEqual(self.qty(self.steak),8)
        order=self.call('receive',order_id='order1',lines=[{**lines[0],'total_received_quantity':16}])
        self.assertEqual(order['status'],'received')
        self.assertEqual(self.qty(self.steak),16)

    def test_unchecked_substitution_rejected(self):
        self.call('count',item_id=self.steak,quantity=0)
        self.order()
        with self.assertRaises(Invalid):
            self.call('receive',order_id='order1',lines=[{'product_id':'other','total_received_quantity':16}])
        self.assertEqual(self.qty(self.steak),0)

    def test_waste_and_purchase(self):
        self.call('count',item_id=self.steak,quantity=16)
        self.call('stock_change',event_id='waste',item_id=self.steak,kind='waste',quantity=2)
        self.assertEqual(self.qty(self.steak),14)
        self.assertEqual(self.s.dispatch('nutrition'),[])

    def test_nan_rejected(self):
        with self.assertRaises((Invalid,ValueError)):
            self.call('count',item_id=self.steak,quantity=float('nan'))

    def test_restart_persistence(self):
        self.call('count',item_id=self.steak,quantity=8)
        other=Store(self.s.path)
        self.assertEqual(next(x['quantity'] for x in other.dispatch('inventory') if x['item_id']==self.steak),8)

    def test_native_nutrition_is_atomic(self):
        self.count_recipe()
        self.call('daily_update', date='2026-11-14', calories=1000, protein_g=60)
        event=self.call('meal',event_id='dinner',recipe_id='7',date='2026-11-14')
        self.assertEqual(event['daily_totals']['calories'],1710)
        self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-14'})['protein_g'],121)
        self.assertEqual(len(self.s.dispatch('nutrition')),1)
        self.call('meal',event_id='dinner',expected_revision=1,recipe_id='7',prepared=.5,eaten=.5)
        self.assertEqual(self.s.dispatch('daily',{'date':'2026-11-14'})['calories'],1355)
        self.assertEqual(len(self.s.dispatch('nutrition')),1)

    def test_source_write_actions_removed(self):
        for action in ('fitness_prepare','fitness_ack','outbox'):
            with self.assertRaises(Invalid):self.call(action)

    def test_unknown_day_begins_with_reported_intake(self):
        self.call('meal',event_id='dinner',recipe_id='7',date='2026-11-14')
        day=self.s.dispatch('daily',{'date':'2026-11-14'})
        self.assertEqual(day['calories'],710)
        self.assertIn('completeness unknown',day['total_semantics'])

    def test_batch_increase_after_consumption(self):
        self.count_recipe()
        self.call('meal',event_id='batch',recipe_id='7',prepared=3,eaten=1)
        self.call('meal',event_id='lunch',mode='leftover',batch_id='batch:batch')
        self.call('meal',event_id='batch',expected_revision=1,recipe_id='7',prepared=4,eaten=1)
        self.assertEqual(self.qty('batch:batch'),2)
        self.assertEqual(self.qty(self.steak),68)

    def test_pantry_does_not_satisfy_measured_stock(self):
        self.call('pantry_confirm',item_id=self.steak,available=True)
        cart=self.s.dispatch('shopping',{'meals':[{'recipe_id':'7'}]})
        self.assertEqual(next(i['status'] for i in cart['items'] if i['item_id']==self.steak),'confirm quantity')



if __name__=='__main__':
    unittest.main()

class RestaurantReplacementTest(unittest.TestCase):
    def test_actual_food_replaces_plan_without_cooking_or_duplicate_retry(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/'test.sqlite')
            s.dispatch('catalogue_import',{'request_id':'catalogue','catalogue':json.loads((ROOT/'tests/fixtures/catalogue.json').read_text())})
            s.dispatch('plan',{'request_id':'plan','week':'2026-11-15','meals':[{'date':'2026-11-16','slot':'lunch','recipe_id':'2','servings':1}]})
            before=s.dispatch('inventory',{})
            args={'request_id':'out','event_id':'out','date':'2026-11-16','description':'Restaurant lunch','calories':700,'protein_g':40,'replaces_planned_slot':{'slot':'lunch','recipe_id':'2'}}
            s.dispatch('food_log',args);s.dispatch('food_log',args)
            self.assertEqual(s.dispatch('inventory',{}),before)
            self.assertEqual(s.dispatch('daily',{'date':'2026-11-16'})['calories'],700)
            with s.connection() as db:self.assertEqual(s.get(db,'plan','2026-11-15')['meals'][0]['status'],'skipped')
            self.assertEqual(len(s.dispatch('nutrition',{})),1)
    def test_already_skipped_replacement_logs_once_but_changed_or_cooked_slot_rejects(self):
        for status,rid,success in [('skipped','2',True),('planned','1',False),('cooked','2',False)]:
            with self.subTest(status=status,recipe=rid),tempfile.TemporaryDirectory() as d:
                s=Store(Path(d)/'test.sqlite')
                s.dispatch('catalogue_import',{'request_id':'catalogue','catalogue':json.loads((ROOT/'tests/fixtures/catalogue.json').read_text())})
                s.dispatch('plan',{'request_id':'plan','week':'2026-11-15','meals':[{'date':'2026-11-18','slot':'lunch','recipe_id':rid,'status':status},{'date':'2026-11-18','slot':'dinner','recipe_id':'1'}]})
                before=s.dispatch('inventory',{})
                args={'request_id':'out','event_id':'out','date':'2026-11-18','description':'Restaurant bowl','calories':900,'protein_g':45,'replaces_planned_slot':{'slot':'lunch','recipe_id':'2'}}
                if success:
                    s.dispatch('food_log',args);s.dispatch('food_log',args)
                    self.assertEqual(len(s.dispatch('nutrition',{})),1)
                    self.assertEqual(s.dispatch('daily',{'date':'2026-11-18'})['calories'],900)
                    with self.assertRaises(Invalid):s.dispatch('food_log',{**args,'request_id':'different-retry'})
                else:
                    with self.assertRaises(Invalid):s.dispatch('food_log',args)
                    self.assertEqual(s.dispatch('nutrition',{}),[])
                self.assertEqual(s.dispatch('inventory',{}),before)
                with s.connection() as db:self.assertEqual(s.get(db,'plan','2026-11-15')['meals'][1]['status'],'planned')
