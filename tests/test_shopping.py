import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from grocery import Store, Invalid
from chat import Chat
from shopping import worker

class ShoppingTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=Store(self.root/'db.sqlite');self.chat=Chat(self.store,'alice')
        self.env=patch.dict('os.environ',{'OPENAI_API_KEY':'test','SUNDAY_CHAT_MODEL':'test','SUNDAY_SHOPPING_CONNECTIONS_FILE':''});self.env.start()
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def test_navigation_cannot_reach_checkout_or_another_origin(self):
        for url in ('https://www.amazon.com/checkout','https://amazon.com/buy/now','https://amazon.com/ap/signin','https://evil.test/dp/1','http://amazon.com/dp/1','https://amazon.com.evil.test/dp/1'):
            self.assertFalse(worker.allowed_url(url),url)
        self.assertTrue(worker.allowed_url('https://www.amazon.com/fmc/grocery-gateway'))
    def test_verification_is_a_handoff(self):
        self.assertTrue(worker.blocked_page('https://www.amazon.com/checkpoint/continue',''))
        self.assertTrue(worker.blocked_page('https://www.amazon.com/fmc/','We’re noticing unusual browser activity'))
        self.assertFalse(worker.blocked_page('https://www.amazon.com/fmc/','Delivery windows are currently full'))
    def test_unsupported_click_and_cart_write_in_inspect_mode(self):
        browser=object.__new__(worker.Browser);browser.call=MagicMock()
        observation={'url':'https://www.amazon.com/dp/1','text':'Eggs','elements':[]}
        for action in ({'kind':'checkout'},{'kind':'click','index':0},{'kind':'add_to_cart','index':0}):
            with self.assertRaises(ValueError):browser.act(action,observation)
        browser.call.assert_not_called()
    def test_chat_uses_authenticated_account_and_does_not_write_food(self):
        with patch('chat.shopping_client.connection',return_value={'socket':'private'}), patch('chat.shopping_client.run',return_value={'message':'Fresh has delivery options; which time works?','status':'complete','purchased':False}) as shop, patch.object(self.chat,'model',return_value={'message':'Checking','proposal':None,'shopping_request':{'mode':'inspect','task':'Check Amazon delivery','account_id':'owner'}}):
            result=self.chat.send('one','Check Amazon delivery')
            shop.assert_not_called()
            self.assertIn('Instacart',result['assistant'])
            self.assertEqual(result,self.chat.send('one','Check Amazon delivery'))
            self.assertEqual(shop.call_count,0)
            self.assertEqual(self.store.dispatch('orders',{}),[])
            self.assertEqual(self.store.dispatch('nutrition',{}),[])
    def test_unconnected_account_never_reaches_worker(self):
        with patch('chat.shopping_client.run') as shop, patch.object(self.chat,'model',return_value={'message':'Checking','shopping_request':{'mode':'inspect','task':'Check delivery'}}):
            self.assertIn('Instacart',self.chat.send('one','Check Amazon')['assistant'])
            shop.assert_not_called()
    def test_journal_replay_never_repeats_actions(self):
        with patch.object(worker,'JOURNAL',self.root),patch.object(worker,'Browser') as Browser,patch.object(worker,'model',return_value={'message':'Delivery windows are full for this store. Check Fresh?','browser_action':None}):
            Browser.return_value.snapshot.return_value={'url':'https://www.amazon.com/fmc/','title':'Groceries','text':'Delivery windows full','elements':[]}
            first=worker.execute('alice','one','Check delivery',{})
            self.assertEqual(first,worker.execute('alice','one','Check delivery',{}))
            self.assertEqual(Browser.call_count,1)
            with self.assertRaises(ValueError):worker.execute('alice','one','Different task',{})
    def test_interrupted_add_is_not_replayed(self):
        with patch.object(worker,'JOURNAL',self.root),patch.object(worker,'Browser') as Browser,patch.object(worker,'model',return_value={'message':'Adding','browser_action':{'kind':'add_to_cart','index':1}}):
            Browser.return_value.snapshot.return_value={'url':'https://www.amazon.com/dp/1','title':'Rice','text':'Rice','elements':[]}
            Browser.return_value.act.side_effect=RuntimeError('connection lost after action')
            with self.assertRaises(RuntimeError):worker.execute('alice','one','Add rice',{'allow_cart':True})
            result=worker.execute('alice','one','Add rice',{'allow_cart':True})
            self.assertEqual(result['status'],'needs_review')
            self.assertEqual(Browser.return_value.act.call_count,1)
