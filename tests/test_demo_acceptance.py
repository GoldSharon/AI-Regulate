"""Recheck the recorded real run against original PDFs, not against its saved scores."""
import csv
import json
import os
import unittest
from unittest.mock import patch

from verification.report import ROOT, benchmark, digest


class DemoAcceptanceTests(unittest.TestCase):
    def test_three_circulars_to_review_and_owner_task(self):
        path = ROOT/'artifacts/recorded-run/snapshot.json'
        cache = ROOT/'public_demo/.cache/published'
        if not path.exists() or not cache.is_dir():
            self.skipTest('Requires the recorded live API run and original RBI PDF cache.')
        archive = json.loads(path.read_text())
        snapshot = archive['snapshot']
        self.assertEqual(digest(snapshot), archive['digest'])
        with patch.dict(os.environ, PUBLIC_DEMO_CACHE=str(cache)):
            actual, micro = benchmark(snapshot['cases'], json.loads((ROOT/'public_demo/gold.json').read_text()))
        self.assertEqual(len(actual), 3)
        self.assertEqual(micro, snapshot['micro'])
        self.assertEqual(actual, snapshot['benchmark'])
        findings = [finding for case in snapshot['cases'] for finding in case['findings']]
        for finding in findings:
            self.assertTrue(all(finding[key].strip() for key in ('answer','actor','deadline','owner','action','severity')))
            documents = {row['document'] for row in finding['citations']}
            self.assertTrue(any(name.startswith('RBI-DEMO-') for name in documents))
            self.assertTrue(documents & {'MOCK-POL','MOCK-REG'})
        with (ROOT/'public_demo/controls.tsv').open() as register:
            controls = {row['control_id']: row for row in csv.DictReader(register, delimiter='\t')}
        for case in snapshot['cases']:
            documents = {row['document'] for finding in case['findings'] for row in finding['citations']}
            self.assertTrue({'MOCK-POL','MOCK-REG'} <= documents)
            self.assertTrue(any(finding['kind']=='gap' for finding in case['findings']))
            cited = {row['id'] for finding in case['findings'] for row in finding['citations'] if row['document']=='MOCK-REG'}
            for control in cited:
                self.assertTrue(all(controls[control][field] for field in ('policy_id','system','owner')))
        self.assertEqual({action['decision'] for finding in findings for action in finding['history']}, {'approve','edit','reject'})
        for task in snapshot['tasks']:
            parent = next(finding for finding in findings if finding['id']==task['finding_id'])
            self.assertEqual((parent['status'],parent['kind'],parent['owner'],parent['action']), ('approved','gap',task['owner'],task['action']))
        self.assertTrue(snapshot['tasks'])
