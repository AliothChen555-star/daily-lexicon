"""Scope release tests use disposable copies and synthetic decisions only."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import make_official_fixture
from content_core import ROOT, atomic_json, read_json, release_report, workspace
from study_scope import load_scope


class ScopeEvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='lexicon-scope-evidence-')
        self.addCleanup(directory.cleanup)
        self.root = make_official_fixture(Path(directory.name))
        self.ws = workspace(self.root)
        self.path = self.root/'content/release-policy.json'
        self.policy = read_json(self.path)
        self.signed = {'reviewer':'isolated-test-only','evidence':'仅用于验证隔离词库中的校验行为，不能作为真实审核证据。'}
        self.policy['officialScope'].update(**self.signed,status='approved',
                                            adoptedSha256=self.ws['scope']['study']['adoptedSha256'])

    def report(self):
        atomic_json(self.path,self.policy)
        return release_report(self.ws)

    def test_aggregate_approval_and_empty_generated_queues_cannot_bypass_signed_decisions(self):
        atomic_json(self.root/'content/scope/normalization-queue.json',[])
        atomic_json(self.root/'content/scope/homographs.json',{})
        report = self.report()
        checks = {c['id']:c['passed'] for c in report['checks']}
        self.assertFalse(checks['official-scope'])
        for kind,total in [('normalization',212),('homographs',84),('deferred',7)]:
            self.assertFalse(checks['scope-'+kind])
            self.assertEqual(len(report['pendingScopeAdjudications'][kind]),total)

    def test_partial_or_contradictory_scope_evidence_does_not_resolve_an_item(self):
        variant = {**self.signed,'recordId':'cet16-021-01','slot':0,'expression':'a/an',
                   'variants':{'a':'include','an':'include'}}
        homograph = {**self.signed,'word':'bank','records':{
            'cet16-030-30':'隔离测试记录甲','cet16-030-31':'隔离测试记录乙'}}
        deferred = {**self.signed,'word':'ice cream','decision':'exclude'}
        self.policy['scopeAdjudications'] = {'normalization':[variant],'homographs':[homograph]}
        self.policy['scopeDecisions'] = [deferred]
        report = self.report()
        self.assertIn('pendingScopeAdjudications',report)
        pending = report['pendingScopeAdjudications']
        self.assertEqual(len(pending['normalization']),211)
        self.assertNotIn('bank',pending['homographs'])
        self.assertNotIn('ice cream',pending['deferred'])
        variant['variants']['an']='exclude'  # conflicts with actual scope
        homograph['records'].pop('cet16-030-31')
        self.policy['scopeDecisions'].append({**deferred,'decision':'include'})
        pending = self.report()['pendingScopeAdjudications']
        self.assertEqual(len(pending['normalization']),212)
        self.assertIn('bank',pending['homographs'])
        self.assertIn('ice cream',pending['deferred'])

    def test_every_official_cell_row_and_deferred_spelling_needs_current_evidence(self):
        scope = self.root/'content/scope'
        variants = read_json(scope/'normalization-queue.json')
        homographs = read_json(scope/'homographs.json')
        self.policy['scopeAdjudications'] = {
            'normalization':[{**self.signed,'recordId':r['recordId'],'slot':r['slot'],'expression':r['expression'],
                              'variants':{spelling:'include' for spelling in r['variants']}} for r in variants],
            'homographs':[{**self.signed,'word':word,
                           'records':{r:'isolated fixture '+r for r in ids}} for word,ids in homographs.items()],
        }
        self.policy['scopeDecisions'] = [{**self.signed,'word':row['word'],'decision':'exclude'}
                                         for row in self.ws['source']['deferredEntries']]
        checks = {c['id']:c['passed'] for c in self.report()['checks']}
        self.assertTrue(checks['official-scope'])
        self.policy['scopeAdjudications']['normalization'][0]['reviewer']='  '
        self.policy['scopeAdjudications']['homographs'][0]['evidence']=''
        self.policy['scopeDecisions'][0]['reviewer']=''
        checks = {c['id']:c['passed'] for c in self.report()['checks']}
        self.assertFalse(checks['official-scope'])
        for kind in ('normalization','homographs','deferred'):
            self.assertFalse(checks['scope-'+kind])


class PreparedScopeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='lexicon-prepared-scope-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.script = self.root/'scripts/prepare-scope-source.py'
        self.script.parent.mkdir()
        shutil.copyfile(ROOT/'scripts'/self.script.name,self.script)
        self.out = self.root/'content/scope'
        self.commit = '1'*40
        self.csv = b'word,tag,translation\nSee,gk cet4,omitted\nice cream,zk,omitted\n'
        self.license = b'Test licence\n'

    def prepare(self,*args):
        def open_fixture(request,timeout):
            url = request.full_url
            if '/commits/' in url:
                return io.BytesIO(json.dumps({'sha':self.commit}).encode())
            if url.endswith('/ecdict.csv'): return io.BytesIO(self.csv)
            if url.endswith('/LICENSE'): return io.BytesIO(self.license)
            raise AssertionError(url)
        with patch('urllib.request.urlopen',open_fixture),patch.object(sys,'argv',[str(self.script),*args]):
            runpy.run_path(str(self.script),run_name='__main__')

    def test_prepared_snapshot_is_immediately_loadable_with_exact_hashes(self):
        self.prepare('--revision',self.commit)
        source = read_json(self.out/'source.json')
        adopted = b'word\ttags\nsee\tcet4 gk\n'
        self.assertEqual(source.get('adoptedSha256'),hashlib.sha256(adopted).hexdigest())
        self.assertEqual(source.get('licenseSha256'),hashlib.sha256(self.license).hexdigest())
        self.assertEqual(load_scope(self.root)['reference'],{'see':['cet4','gk']})
        self.assertEqual(source['deferredEntries'][0]['word'],'ice cream')

    def test_corrupt_cache_cannot_replace_a_registered_source(self):
        self.prepare('--revision',self.commit)
        original = (self.out/'source.json').read_bytes()
        raw = self.root/'.toolchain/sources'/self.commit/'ecdict.csv'
        raw.write_bytes(self.csv.replace(b'See',b'New'))
        with self.assertRaises((ValueError,SystemExit)):
            self.prepare()
        self.assertEqual((self.out/'source.json').read_bytes(),original)
        self.assertEqual((self.out/'ecdict-words.tsv').read_bytes(),b'word\ttags\nsee\tcet4 gk\n')
