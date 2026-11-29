"""Source provenance stays beside its database, outside the public codebase."""
import json
import tempfile
import unittest
from pathlib import Path

from grocery import Invalid, ROOT, Store


class SourceConfigurationTest(unittest.TestCase):
    def test_source_pin_is_optional_and_account_local(self):
        catalogue = json.loads((ROOT / 'tests/fixtures/catalogue.json').read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pinned = root / 'pinned'
            pinned.mkdir()
            (pinned / 'source-books.json').write_text(json.dumps({'recipes': 'configured-source'}))
            store = Store(pinned / 'health.sqlite')
            with self.assertRaisesRegex(Invalid, 'Wrong recipe source'):
                store.dispatch('catalogue_import', {'request_id': 'wrong', 'catalogue': catalogue})
            self.assertEqual(store.dispatch('recipes'), [])
            store.dispatch('catalogue_import', {'request_id': 'right', 'catalogue': {
                **catalogue, 'spreadsheet_id': 'configured-source',
            }})
            self.assertEqual(len(store.dispatch('recipes')), 7)
            other = Store(root / 'other' / 'health.sqlite')
            self.assertEqual(other.source_books, {})
            other.dispatch('catalogue_import', {'request_id': 'fixture', 'catalogue': catalogue})
            self.assertEqual(len(other.dispatch('recipes')), 7)
