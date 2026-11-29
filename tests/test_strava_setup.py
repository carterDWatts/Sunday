import unittest
from grocery import Invalid
from scripts.connect_strava import connection


class StravaSetupTests(unittest.TestCase):
    def test_reconnect_preserves_webhook_and_account_binding(self):
        tokens={'athlete':{'id':42},'access_token':'fake','refresh_token':'fake-refresh','expires_at':123}
        first=connection({},'client','secret',tokens,'owner')
        second=connection({**first,'subscription_id':99},'client','secret',tokens,'owner')
        self.assertEqual(second['webhook_key'],first['webhook_key'])
        self.assertEqual(second['verify_token'],first['verify_token'])
        self.assertEqual(second['subscription_id'],99)
        self.assertGreaterEqual(len(first['webhook_key']),32)
        with self.assertRaises(Invalid):connection(first,'client','secret',tokens,'another')
        with self.assertRaises(Invalid):connection(first,'client','secret',{**tokens,'athlete':{'id':43}},'owner')
        with self.assertRaises(Invalid):connection({},'client','secret',{},'owner')


if __name__ == '__main__':unittest.main()
