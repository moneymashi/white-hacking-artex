import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from artex_sample_catalog import validate, render_sql


class SampleCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((Path(__file__).resolve().parents[1]/'config/artex-sample-catalog.json').read_text())

    def test_complete_unverified_catalog_and_transaction(self):
        validate(self.catalog)
        sql = render_sql(self.catalog)
        self.assertIn('BEGIN;', sql)
        self.assertIn('COMMIT;', sql)
        self.assertIn('WHERE NOT EXISTS', sql)
        self.assertEqual(len(self.catalog['assets']), 20)
        self.assertEqual(len(self.catalog['findings']), 20)

    def test_live_target_and_confirmed_claim_are_rejected(self):
        doc = copy.deepcopy(self.catalog)
        doc['assets'][0]['domain'] = 'www.kblife.co.kr'
        with self.assertRaises(ValueError):
            validate(doc)
        doc = copy.deepcopy(self.catalog)
        doc['findings'][0]['status'] = 'confirmed'
        with self.assertRaises(ValueError):
            validate(doc)

    def test_dangling_asset_reference_is_rejected(self):
        doc = copy.deepcopy(self.catalog)
        doc['findings'][0]['asset_refs'] = ['NOT-AN-ASSET']
        with self.assertRaises(ValueError):
            validate(doc)
