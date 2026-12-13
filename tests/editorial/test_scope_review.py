"""Review sheets preserve the pinned spellings, physical rows and separate decisions."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))


def sheet(name):
    path = ROOT / f'content/reports/scope-review-{name}.tsv'
    return list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8')), delimiter='\t'))


class ScopeReviewTests(unittest.TestCase):
    def test_checked_in_sheets_are_reproducible_and_unsigned(self):
        policy = ROOT / 'content/release-policy.json'
        before = policy.read_bytes()
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-B', 'scripts/scope_review.py', '--check'],
            cwd=ROOT, capture_output=True, encoding='utf-8',
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(policy.read_bytes(), before)
        for name in ('variants', 'homographs', 'decisions'):
            for row in sheet(name):
                self.assertEqual((row['reviewer'], row['decision'], row['evidence']), ('', '', ''))
                self.assertTrue(row['proposal'] and row['source'] and row['reason'])

    def test_all_spelling_choices_survive_even_if_casefolded_keys_are_equal(self):
        rows = sheet('variants')
        groups = {}
        for row in rows:
            key = (row['recordId'], int(row['slot']), row['expression'])
            groups.setdefault(key, []).append(row['spelling'])
        queue = json.loads((ROOT / 'content/scope/normalization-queue.json').read_bytes())
        self.assertEqual(len(groups), 212)
        self.assertEqual(len(rows), 426)
        self.assertEqual(groups, {(q['recordId'], q['slot'], q['expression']):q['variants'] for q in queue})
        biblical = [r for r in rows if r['word'] == 'biblical']
        self.assertEqual([r['spelling'] for r in biblical], ['Biblical', 'biblical'])
        self.assertEqual({r['gradeBasis'] for r in biblical}, {'inherited-from-row'})
        self.assertEqual({r['card'] for r in biblical}, {'Biblical'})
        self.assertEqual({r['cardId'] for r in biblical}, {'dl-biblical'})
        self.assertEqual(groups['cet16-091-40', 0, 'math(ematics)/maths'], ['math', 'mathematics', 'maths'])
        self.assertEqual(groups['cet16-049-10', 0, "coup(d'état)"], ['coup', "coup d'état"])

    def test_numbered_heads_case_pairs_and_overlapping_variants_remain_distinct(self):
        rows = sheet('homographs')
        by_word = {}
        for row in rows:
            by_word.setdefault(row['word'], []).append(row['recordId'])
        self.assertEqual(len(rows), 172)
        self.assertEqual(len(by_word), 84)
        self.assertEqual(by_word, json.loads((ROOT / 'content/scope/homographs.json').read_bytes()))
        self.assertEqual(sum(bool(r['printedIndex']) for r in rows), 154)
        self.assertEqual([r['printedIndex'] for r in rows if r['word'] == 'bound'], ['1', '2', '3'])
        self.assertEqual([r['grade'] for r in rows if r['word'] == 'appropriate'], ['cet4', 'cet6'])
        self.assertEqual([r['mark'] for r in rows if r['word'] == 'appropriate'], ['', '★'])
        self.assertEqual({r['studyLevel'] for r in rows if r['word'] == 'appropriate'}, {'基础'})
        self.assertEqual([r['expression'] for r in rows if r['word'] == 'may'], ['May', 'may'])
        self.assertEqual([r['printedIndex'] for r in rows if r['word'] in ('may', 'tire')], ['', '', '', ''])
        self.assertEqual([r['printedIndex'] for r in rows if r['word'] == 'check'], ['1', '2'])
        self.assertIn('banker', next(r['rowForms'] for r in rows if r['recordId'] == 'cet16-030-30'))
        self.assertNotIn('prayer', by_word)
        extra = [r for r in sheet('supplement') if r['word'] == 'prayer']
        self.assertEqual([(r['slot'], r['printedIndex']) for r in extra], [('1', '1'), ('2', '2')])

    def test_missing_deferred_and_extension_decisions_are_disjoint_and_traceable(self):
        rows = sheet('decisions')
        self.assertEqual(len(rows), 27)
        by_kind = {kind:{r['word'] for r in rows if r['kind'] == kind}
                   for kind in ('missing', 'deferred', 'extension')}
        self.assertEqual(by_kind['missing'], set('cance celcius connecxion humourous instalation jewelery sobre'.split()))
        self.assertEqual(by_kind['deferred'], {'b.c.', 'i.e.', 'ice cream', 'mr.', 'ms.', 'no.', 'p.m.'})
        self.assertEqual(len(by_kind['extension']), 13)
        keyed = {r['word']:r for r in rows}
        self.assertEqual(len(keyed), 27)
        self.assertEqual(keyed['celcius']['spelling'], 'Celcius')
        self.assertEqual(keyed['cance']['tags'], 'gk')
        self.assertEqual(keyed['cance']['recordId'], '')
        self.assertEqual(keyed['cance']['cardId'], '')
        self.assertEqual(keyed['ice cream']['studyLevel'], '')
        self.assertIn('#page=20', keyed['connecxion']['references'])
        self.assertIn('#page=46', keyed['connecxion']['source'])
        self.assertIn('connexion', keyed['connecxion']['reason'])
        self.assertIn('ice-cream', keyed['ice cream']['reason'])
        self.assertEqual(keyed['frequently']['tags'], 'cet4 cet6')
        self.assertEqual(keyed['biodiversity']['tags'], '')
        self.assertIn('catalogs/0.1.0.json', keyed['creativity']['source'])
        self.assertIn('catalogs/0.2.0.json', keyed['frequently']['source'])
        self.assertEqual({r['word'] for r in sheet('variants') if not r['card']},
                         by_kind['missing'] - {'cance'})

    def test_pdf_check_refuses_unregistered_bytes_before_extracting_printed_indices(self):
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-B', 'scripts/scope_review.py',
             '--check', '--verify-pdf', '-'],
            cwd=ROOT, input=b'%PDF-1.7\nnot the registered edition\n', capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'SHA-256', result.stderr)


class ReviewCopyTests(unittest.TestCase):
    """Synthetic input is kept in memory and never submitted to the real release policy."""

    def setUp(self):
        from scope_review import draft, tables
        self.draft = draft
        self.report = tables()
        self.copies = {k:sheet(k) for k in ('variants', 'homographs', 'decisions')}

    def fill(self, name, word, decision):
        for row in self.copies[name]:
            if row['word'] == word:
                row.update(decision=decision, reviewer='isolated-test-only',
                           evidence='synthetic fixture ' + row['spelling'])

    def test_no_signed_rows_means_no_decisions_even_when_proposals_are_present(self):
        pending = self.draft(self.report, self.copies)
        self.assertEqual(pending, {'scopeDecisions':[],
                                   'scopeAdjudications':{'normalization':[], 'homographs':[]}})

    def test_generator_preserves_hand_filled_data_and_rejects_duplicate_columns(self):
        from scope_review import read_sheet, render
        rows = self.copies['decisions']
        self.fill('decisions', 'cance', 'exclude')
        raw = render(rows)
        with self.assertRaises(ValueError):
            read_sheet(raw, generated=True)
        self.assertEqual(read_sheet(b'\xef\xbb\xbf' + raw)[0]['decision'], 'exclude')
        with self.assertRaises(ValueError):
            read_sheet(raw.replace(b'reviewer\t', b'decision\t'))

    def test_complete_groups_survive_sorting_with_original_case_slot_and_record_ids(self):
        self.fill('variants', 'biblical', 'include')
        self.fill('decisions', 'ice cream', 'exclude')
        self.fill('homographs', 'bank', 'test')
        for row in self.copies['homographs']:
            if row['word'] == 'bank':
                row['decision'] += ' ' + row['recordId']
        self.copies['variants'].reverse()
        output = self.draft(self.report, self.copies)
        self.assertEqual(output['scopeDecisions'], [
            {'word':'ice cream', 'decision':'exclude', 'reviewer':'isolated-test-only',
             'evidence':'synthetic fixture ice cream'}])
        item, = output['scopeAdjudications']['normalization']
        self.assertEqual((item['recordId'], item['slot'], item['expression']),
                         ('cet16-032-42', 1, 'Biblical/biblical'))
        self.assertEqual(item['variants'], {'Biblical':'include', 'biblical':'include'})
        self.assertIn('synthetic fixture biblical', item['evidence'])
        item, = output['scopeAdjudications']['homographs']
        self.assertEqual(item['records'], {'cet16-030-30':'test cet16-030-30',
                                           'cet16-030-31':'test cet16-030-31'})

    def test_stale_duplicate_or_incomplete_rows_are_not_silently_joined(self):
        row = self.copies['variants'][0]
        for change in ({'expression':'a'}, {'decision':'include'}, {'reviewer':' ', 'evidence':'test'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.draft(self.report, {**self.copies, 'variants':[{**row, **change}, *self.copies['variants'][1:]]})
        self.copies['variants'][1] = row.copy()
        with self.assertRaises(ValueError):
            self.draft(self.report, self.copies)

    def test_conflicting_decisions_and_partial_groups_do_not_export(self):
        self.fill('variants', 'celsius', 'include')
        with self.assertRaises(ValueError):
            self.draft(self.report, self.copies)
        self.fill('variants', 'celcius', 'exclude')
        self.fill('decisions', 'celcius', 'include')
        with self.assertRaises(ValueError):
            self.draft(self.report, self.copies)
        self.fill('decisions', 'celcius', 'exclude')
        output = self.draft(self.report, self.copies)
        self.assertEqual(output['scopeAdjudications']['normalization'][0]['variants'],
                         {'Celsius':'include', 'Celcius':'exclude'})
        self.fill('variants', 'biblical', 'include')
        next(r for r in self.copies['variants'] if r['spelling'] == 'Biblical')['decision'] = 'exclude'
        with self.assertRaises(ValueError):
            self.draft(self.report, self.copies)
