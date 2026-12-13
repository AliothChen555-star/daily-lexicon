"""Regression checks for concrete editorial errors in the development pack."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from lexical_forms import matched_forms, usage_issues


class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT/'src/data/content.json').read_text('utf-8'))
        cls.cards = {w['word'].lower():w for w in cls.data['words']}

    def test_core_usage(self):
        for spelling, pos, meaning in [
            ('f','n.','字母'),('thirty','num.','三十'),('hyphen','n.','连字符'),
            ('psychiatric','adj.','精神科'),('lime','n.','青柠'),('classified','adj.','机密'),
            ('sake','n.','缘故'),('namely','adv.','即'),('lunar','adj.','月球'),
        ]:
            with self.subTest(spelling=spelling):
                self.assertIn(meaning,self.cards[spelling]['meaning'])
                self.assertEqual(pos,self.cards[spelling]['pos'])
        self.assertNotIn('三十三',self.cards['thirty']['meaning'])
        self.assertTrue(any('五月' in x['meaning'] for x in self.cards['may'].get('additionalSenses',[])))

    def test_examples_and_phrases(self):
        errors=[]
        for k,w in self.cards.items():
            if 'rr' in w['ipa'] or w['ipa'].count('ˈ')>1:
                errors.append((k,'transcription'))
            for group in ('examples','phrases'):
                for x in w[group]:
                    forms=matched_forms(w,x['en'])
                    if not forms or usage_issues(x['en'],x['zh']):
                        errors.append((k,x['en']))
                    elif group=='examples' and {f.lower() for f in forms}!={k} and x.get('targets')!=forms:
                        errors.append((k,'missing targets'))
        self.assertEqual(len(errors),0,errors[:10])

    def test_semantics_and_derivation(self):
        self.assertLess(max(len(c['words']) for c in self.data['concepts']),100)
        for a,b in [('learn','learner'),('teach','teaching'),('read','reading'),('write','writing'),
                    ('analyze','analyse'),('flavor','flavour'),('tire','tyre')]:
            self.assertEqual(self.cards[a]['family'], self.cards[b]['family'])
        for a,b in [('gasoline','petrol'),('tire','tiring')]:
            self.assertNotEqual(self.cards[a]['family'],self.cards[b]['family'])
        for k in ['football','gasoline','elephant','radioactivity','blueprint','mining']:
            self.assertNotIn(self.cards[k]['concept'],('col-food','col-person','col-law','col-plants'))

    def test_context_phonemes(self):
        manifest=json.loads((ROOT/'public/audio/manifest.json').read_text('utf-8'))
        by_name={a['file']:a for a in manifest}
        for key,i,phone in [('classification',1,'juːz'),('pride',2,'ɹɛd'),('door',2,'lɪv'),
                            ('valve',1,'kloʊz'),('chamber',2,'ɹɪkɔːɹd'),('shy',2,'pɹɪzɛnt')]:
            with self.subTest(key=key):
                file=self.cards[key]['examples'][i-1]['audio'].split('/')[1]
                phones=' '.join(''.join(group) for group in by_name[file]['phonemes'])
                self.assertIn(phone,phones.replace('ˈ','').replace('ˌ',''))
        for w in self.cards.values():
            for line in [w,*w['examples']]:
                if 'audioPhonemes' in line:
                    self.assertEqual(by_name[line['audio'][6:]]['phonemes'],[line['audioPhonemes']])


    def test_register_and_modern_meanings(self):
        for key, meaning in [('homo','冒犯'),('gay','同性恋'),('jack','千斤顶'),('gas','汽油')]:
            self.assertIn(meaning,self.cards[key]['meaning'])
        self.assertNotIn('初婚',self.cards['virgin']['meaning'])
        self.assertNotIn('配偶',self.cards['mistress']['meaning'])
        self.assertIn('冒犯',self.cards['retarded']['usageNote'])
