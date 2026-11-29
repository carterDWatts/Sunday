import json
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from chat import Chat
from chat_health_context import health_context
from grocery import Store


class HealthContextTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name)/'health.sqlite')
    def tearDown(self):self.temp.cleanup()
    def test_blank_future_rows_cannot_displace_measured_history(self):
        with self.store.connection() as db:
            for i in range(120):db.execute('INSERT INTO daily_metrics(day) VALUES(?)',((date(2026,11,1)+timedelta(days=i)).isoformat(),))
            db.execute("UPDATE daily_metrics SET weight_lb=152.25,sleep_hours=8 WHERE day='2026-11-12'")
            db.execute("UPDATE daily_metrics SET calories=0 WHERE day='2026-11-13'")
            db.execute("UPDATE daily_metrics SET weight_lb=120 WHERE day='2027-01-10'");db.commit()
        context=health_context(self.store,'2026-11-29',[{'id':'scan','day':'2026-11-12','total_mass_lb':155.5}])
        self.assertEqual([r['day'] for r in context['recent_daily']],['2026-11-12','2026-11-13'])
        self.assertEqual(context['scan_daily_pairs'][0]['daily']['weight_lb'],152.25)
        self.assertEqual(context['weight_history'],[{'day':'2026-11-12','weight_lb':152.25}])
    def test_older_scan_dates_and_explicit_history_are_retrievable(self):
        self.store.dispatch('health_log',{'request_id':'old','date':'2024-11-12','weight_lb':152.25})
        c=health_context(self.store,'2026-11-29',[{'id':'old-scan','day':'2024-11-12','total_mass_lb':155.5}], 'November 12, 2024 and 2026-11-13')
        self.assertEqual(c['recent_daily'],[])
        self.assertEqual(c['scan_daily_pairs'][0]['daily']['weight_lb'],152.25)
        self.assertEqual(c['referenced_daily'][0]['record']['weight_lb'],152.25)
        self.assertIsNone(c['referenced_daily'][1]['record'])
        other=Store(Path(self.temp.name)/'other.sqlite')
        self.assertEqual(health_context(other,'2026-11-29',[])['weight_history'],[])
    def test_actual_model_context_receives_weight_and_scan_pair(self):
        with self.store.connection() as db:
            today=self.store.current_day(db)
            db.execute('INSERT INTO daily_metrics(day,weight_lb) VALUES(?,?)',(today,152.25))
            db.execute('INSERT INTO body_scans(id,day,total_mass_lb) VALUES(?,?,?)',('scan',today,155.5));db.commit()
        chat=Chat(self.store,'owner')
        with patch.object(chat,'connection',return_value={'name':'test'}),patch.object(chat,'model',return_value={'message':'Found the scale record.','proposal':None}) as model:
            chat.send('context','Use my morning weight from the scan day.')
        messages=model.call_args.args[0]
        context=json.loads(messages[1]['content'].split(': ',1)[1])
        self.assertEqual(context['scan_daily_pairs'][0]['daily']['weight_lb'],152.25)
        self.assertIn('scan_daily_pairs',messages[0]['content'])


if __name__=='__main__':unittest.main()
