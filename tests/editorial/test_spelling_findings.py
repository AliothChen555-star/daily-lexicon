from copy import deepcopy
import unittest

from fixtures import ROOT, read_json
from study_scope import load_scope, spelling_findings


class SpellingFindingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = load_scope()
        data = read_json(ROOT / 'src/data/content.json')
        cls.cards = {w['word'].casefold(): w for w in data['words']}

    def test_source_forms_accounted_for_without_losing_original_rows(self):
        result = spelling_findings(self.scope, self.cards)
        self.assertEqual(set(result), {
            'cance', 'celcius', 'connecxion', 'humourous', 'instalation', 'jewelery', 'sobre',
        })
        self.assertEqual(result['cance']['action'], 'retain-source-only')
        self.assertEqual(result['celcius']['headwords'], ['Celsius'])
        self.assertEqual(result['jewelery']['headwords'], ['jewellery', 'jewelry'])
        self.assertEqual(result['connecxion']['variant'], 'connexion')
        self.assertTrue(all(self.scope['entries'][k]['required'] for k in result))
        self.assertTrue(set(result).isdisjoint(self.cards))

    def test_stale_evidence_and_missing_teaching_spelling_stop_build(self):
        scope = {**self.scope, 'official': {**self.scope['official'], 'rawSha256': 'stale'}}
        with self.assertRaisesRegex(ValueError, 'PDF'):
            spelling_findings(scope, self.cards)
        source = deepcopy(self.scope['entries']['connecxion'])
        source['evidence'][0]['slot'] += 1
        scope = {**self.scope, 'entries': {**self.scope['entries'], 'connecxion': source}}
        with self.assertRaisesRegex(ValueError, '来源'):
            spelling_findings(scope, self.cards)
        missing = {**self.cards, 'connection': {**self.cards['connection'], 'variants': []}}
        with self.assertRaisesRegex(ValueError, 'connexion'):
            spelling_findings(self.scope, missing)
        with self.assertRaisesRegex(ValueError, 'Celsius'):
            spelling_findings(self.scope, {**self.cards, 'celsius': None})

    def test_corrected_terms_and_examples_do_not_revert(self):
        for word, expected, error in [('hectare', '公顷', '公亩'), ('gum', '口香糖', '牙膏'),
                                      ('violinist', '小提琴手', '小提及手'),
                                      ('nephew', '外甥', '侄子；侄儿'), ('twin', '单人床', '买了双人床'),
                                      ('riddle', '谜语', '谜或题'), ('salesgirl', '售货员', '售货了'),
                                      ('toll', '通行费', '汽油税'), ('crunch', '咯吱', '咬碎前行')]:
            with self.subTest(word=word):
                card = self.cards[word]
                text = ' '.join([card['meaning'], *(p['zh'] for p in card['examples'] + card['phrases'])])
                self.assertIn(expected, text)
                self.assertNotIn(error, text)
