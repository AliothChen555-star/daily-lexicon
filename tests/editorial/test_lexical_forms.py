import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from lexical_forms import mentions_card_word


class LexicalFormTests(unittest.TestCase):
    def test_matches_a_complete_multiword_expression(self):
        card = {"word": "according to", "pos": "prep.", "forms": []}
        self.assertTrue(mentions_card_word(card, "According to the map, we are close."))
        self.assertFalse(mentions_card_word(card, "He wanted to look at the map."))

    def test_punctuation_accents_and_curly_apostrophes(self):
        for word, sentence in [
            ("x-ray", "The doctor took an X-ray."),
            ("résumé", "She emailed her résumé."),
            ("coup d'état", "The historian described the coup d’état."),
            ("apt.", "They moved into Apt. 5."),
        ]:
            with self.subTest(word=word):
                self.assertTrue(mentions_card_word({"word": word, "pos": "n.", "forms": []}, sentence))

    def test_allows_inflection_and_rejects_unlisted_derivation(self):
        self.assertTrue(mentions_card_word({"word": "scrub", "pos": "v.", "forms": []}, "She scrubbed the sink."))
        self.assertTrue(mentions_card_word({"word": "see", "pos": "v.", "forms": ["过去式 saw"]}, "I saw the house."))
        self.assertFalse(mentions_card_word({"word": "abrupt", "pos": "adj.", "forms": []}, "He stopped abruptly."))

    def test_does_not_treat_arbitrary_notes_or_ipa_as_surface_forms(self):
        for word, pos, note, text in [
            ('read','v.','过去式 read /red/', 'It is red.'),
            ('I','pron.','宾格 me', 'The figure is small.'),
            ('information','n.','一条信息 a piece of information','A cat slept.'),
            ('study','v.', '', 'He studys all day.'),
        ]:
            with self.subTest(word=word):
                self.assertFalse(mentions_card_word({'word':word,'pos':pos,'forms':[note]},text))

    def test_target_text_is_used_by_client_highlighting(self):
        from lexical_forms import matched_forms
        for word,pos,forms,text,want in [
            ('teach','v.',['过去式与过去分词 taught'],'I taught him. He teaches me.', ['taught','teaches']),
            ('spell','n.',['过去式和过去分词 spelled 或 spelt'],'She spelled it as I had spelt it.', ['spelled','spelt']),
            ('be','v.',['过去式 was / were'],'They were there.', ['were']),
            ('child','n.',['复数 children'],'Children learning together.', ['Children']),
            ('do','v.',[], 'He does well.', ['does']),
            ('study','v.',[], 'She studied.', ['studied']),
            ('coup d\'état','n.',[], 'A coup d’état.', ['coup d’état']),
        ]:
            self.assertEqual(matched_forms({'word':word,'pos':pos,'forms':forms}, text),want)

    def test_corrupt_numbers_and_contractions(self):
        from lexical_forms import usage_issues
        for en,zh in [('He didn- t eat.', '他没吃。'),('She can、t eat.', '她不能吃。'),('2 024', '2024'),('300 meters','30含米'),('a odd idea','奇怪的主意')]:
            self.assertTrue(usage_issues(en,zh),en)
        for en in ['an hour','a uniform','a European','an umbrella','A and B','a one-way ticket','an honest answer']:
            self.assertEqual(usage_issues(en,'中文'),[],en)
