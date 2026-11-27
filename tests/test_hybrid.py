import unittest

from lab.corpus import Corpus, load_pack
from lab.hybrid import register
from verification.report import metrics


class InventoryTests(unittest.TestCase):
    def setUp(self):
        manifest, index, _ = load_pack()
        self.corpus = Corpus('DEMO-VA-01', manifest, index)

    def inventory(self, rows):
        steps = []
        inventory = register(self.corpus, lambda *args: ([], '', 'dispose', {'rows': rows}), steps)
        self.assertEqual([row['clause'] for row in inventory], self.corpus.focal)
        return inventory

    def test_missing_or_duplicate_batch_cannot_silently_pass(self):
        row = {'id': self.corpus.focal[0], 'label':'not_obligation', 'reason':'background', 'duties':[]}
        for invalid in ([row], [row,row]):
            self.assertTrue(all(item['label'] == 'unclear' for item in self.inventory(invalid)))

    def test_fabricated_extraction_quote_is_not_an_obligation(self):
        rows = [{'id': key,'label':'obligation','reason':'duty','duties':[{'summary':'test','quote':'not in the pinned record'}]} for key in self.corpus.focal]
        self.assertTrue(all(item['label'] == 'unclear' and not item['duties'] for item in self.inventory(rows)))

    def test_two_duties_per_clause_and_explicit_negative(self):
        first, second = self.corpus.focal
        quote1, quote2 = self.corpus.records[first]['text'].split('. ')[:2]
        rows = [{'id':first,'label':'obligation','reason':'two independent actions','duties':[
            {'summary':'review','quote':quote1},{'summary':'remove','quote':quote2}]},
            {'id':second,'label':'not_obligation','reason':'test-only negative','duties':[]}]
        result = self.inventory(rows)
        self.assertEqual([duty['id'] for duty in result[0]['duties']], [first+'/d1',first+'/d2'])
        self.assertEqual(result[1]['label'],'not_obligation')

    def test_metrics_do_not_replace_an_empty_denominator_with_perfection(self):
        self.assertIsNone(metrics(0,0,2)['precision'])
        self.assertEqual(metrics(2,1,2)['recall'],0.5)
