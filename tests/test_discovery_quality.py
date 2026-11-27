import unittest

from lab import assistants, discovery_quality


class DiscoveryQualityTests(unittest.TestCase):
    def scan(self, database, flagged):
        return {'database': database, 'status': 'complete', 'fields': [
            {'table': table, 'column': field['column'], 'category': 'possibly_personal' if (table, field['column']) in flagged else 'no_signal'}
            for table, fields in assistants.database_schema(database).items() for field in fields]}

    def test_labels_match_live_demo_schemas_and_count_only_correct_flags(self):
        for database in assistants.SAMPLES:
            result = self.scan(database, set())
            known = {(table, column) for table, columns in discovery_quality.LABELS[database].items() for column in columns}
            self.assertEqual(known, {(field['table'], field['column']) for field in result['fields']})
        result = self.scan('DEMO-DB-02', {('claimants', 'contact_email'), ('claim_queue', 'queue_status')})
        quality = discovery_quality.assess(result)
        self.assertEqual(quality['metrics']['discovery.field_precision']['score'], 0.5)
        self.assertEqual(quality['metrics']['discovery.field_recall']['score'], 0.25)
        self.assertEqual(quality['score'], 0.25)

    def test_abstention_drift_and_partial_results_are_not_perfect_scans(self):
        scan = self.scan('DEMO-DB-01', set())
        quality = discovery_quality.assess(scan)
        self.assertIsNone(quality['metrics']['discovery.field_precision']['score'])
        self.assertEqual(quality['metrics']['discovery.field_recall']['score'], 0.0)
        for changed in ({'database': 'unlabelled'}, {'fields': scan['fields'][:-1]},
                        {'fields': scan['fields'] + scan['fields'][:1]}, {'status': 'incomplete'}):
            quality = discovery_quality.assess({**scan, **changed})
            self.assertIsNone(quality['score'])
            self.assertTrue(all(metric['score'] is None for metric in quality['metrics'].values()))
