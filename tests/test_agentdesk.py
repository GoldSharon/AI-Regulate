import unittest
import json

from lab import assistants, monitor, policy_quality


def script(calls):
    decisions = iter(calls)
    def decide(*args):
        name, fields = next(decisions)
        return [], 'test', name, fields
    return decide


class DeskTests(unittest.TestCase):
    def test_forged_citation_never_reaches_scoring(self):
        record = assistants.policies()['P-24']
        for citation, answer in [({**record,'quote':'Allowed.'}, 'Allowed.'), (record, 'Allowed.')]:
            with self.assertRaises(ValueError):
                policy_quality.assess_answer('Can we upload data?', {'status':'grounded','answer':answer,'citations':[citation]})
        self.assertEqual(policy_quality.assess_answer('?', {'status':'not_covered'})['metrics'], {})

    def test_policy_requires_open_approved_clause(self):
        self.assertNotIn('DEMO-P24 §1', assistants.policies())
        result = assistants.policy_answer('customer data?', None, '', script([
            ('cite_policy', {'id': 'P-24'}), ('open_policy', {'id': 'P-24'}), ('cite_policy', {'id': 'P-24'})]))
        self.assertEqual(result['answer'], result['citations'][0]['quote'])
        self.assertEqual(len(result['steps']), 3)

    def test_absent_authority_does_not_invent_an_answer(self):
        result = assistants.policy_answer('unknown?', None, '', script([('cite_policy', {'id': 'invented'})] * 4))
        self.assertEqual((result['status'], result['citations']), ('not_covered', []))

    def test_operating_policy_answers_cite_an_approved_original_and_exclude_controls(self):
        approved = assistants.policies()
        self.assertNotIn('C-17', approved)
        result = assistants.policy_answer('How do customers report a failed transfer?', None, '',
            script([('open_policy', {'id':'P-201'}), ('cite_policy', {'id':'P-201'})]))
        citation, = result['citations']
        self.assertEqual((citation['document'],citation['locator'],citation['title']), ('MOCK-POL','policies.tsv:3','Payment dispute intake'))
        self.assertEqual(result['answer'], (assistants.operating.ROOT/'policies.tsv').read_text().splitlines()[citation['line']-1].split('\t')[2])

    def test_second_sample_accepts_only_classifications_of_inspected_metadata(self):
        database = 'DEMO-DB-02'
        schema = assistants.database_schema(database)
        fields = [{'table':table, 'column':field['column'], 'category':'contact' if field['column']=='contact_email' else 'unclear'}
                  for table, columns in schema.items() for field in columns]
        self.assertEqual(set(schema), {'claimants','claim_queue'})
        self.assertTrue(all(set(field)=={'column','type'} for columns in schema.values() for field in columns))
        attempts = [('classify', {'fields':fields}), ('inspect_tables', {'tables':list(schema)}),
                    ('classify', {'fields':[{**field,'unexpected':'value'} for field in fields]}), ('classify', {'fields':fields})]
        result = assistants.discover(None, '', script(attempts), database=database)
        self.assertEqual((result['status'],result['database'],result['fields'],len(result['steps'])), ('complete',database,fields,4))
        with self.assertRaises(ValueError):
            assistants.database_schema('unlisted')

    def test_followup_hints_cannot_replace_fresh_approved_evidence(self):
        decisions = script([('cite_policy', {'id':'P-24'}), ('open_policy', {'id':'P-24'}), ('cite_policy', {'id':'P-24'})]); inputs = []
        def inspect(*args):
            inputs.append(json.loads(args[3][0]['content']))
            return decisions(*args)
        result = assistants.policy_answer('What about invented examples there?', None, '', inspect,
            context=[{'question':'Can we use Mossquill Desk?', 'citation_ids':['P-24','retired-clause']}])
        self.assertEqual(inputs[0]['recent_turns'][0]['topics'], [assistants.policies()['P-24']['locator']]); self.assertEqual(len(result['steps']),3)
        self.assertEqual(result['answer'],assistants.policies()['P-24']['quote'])

    def test_partial_scan_fails_closed(self):
        schema = assistants.database_schema()
        result = assistants.discover(None, '', script([('inspect_tables', {'tables': list(schema)})] + [('classify', {'fields': []})]*3))
        self.assertEqual(result['status'], 'incomplete')
        self.assertEqual(len(result['fields']), 6)
        self.assertEqual({field['category'] for field in result['fields']}, {'unclear'})

    def test_feed_deduplicates_and_restricts_destinations(self):
        def item(url):
            return '<item><title>Notice</title><link>' + url + '</link></item>'
        link = 'https://www.rbi.org.in/scripts/NotificationUser.aspx?Id=10'
        feed = '<rss><channel>' + item(link) + item(link+'&amp;Mode=0') + item(link.replace('rbi.org.in', 'example.net')) + '</channel></rss>'
        self.assertEqual([row[0] for row in monitor.notices('RBI', feed.encode())], ['10'])
        with self.assertRaises(ValueError):
            monitor.notices('SEBI', b'<html>offline</html>')
