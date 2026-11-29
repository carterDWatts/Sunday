import tempfile
import unittest
from pathlib import Path
from grocery import Store, Invalid

class ThemeTest(unittest.TestCase):
 def test_theme_persists_and_is_account_scoped(self):
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'a.sqlite';a=Store(path);b=Store(Path(folder)/'b.sqlite')
   a.dispatch('settings',{'request_id':'winter','theme':'evil-winter'})
   self.assertEqual(Store(path).dispatch('status',{})['settings']['theme'],'evil-winter')
   self.assertNotIn('theme',b.dispatch('status',{})['settings'])
   with self.assertRaises(Invalid):a.dispatch('settings',{'request_id':'bad','theme':'invalid'})
   self.assertEqual(a.dispatch('status',{})['settings']['theme'],'evil-winter')
   a.dispatch('settings',{'request_id':'sun','theme':'sunday'})
   self.assertEqual(a.dispatch('status',{})['settings']['theme'],'sunday')
