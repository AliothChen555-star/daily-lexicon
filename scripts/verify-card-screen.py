"""Check the versioned AI screening ledger against the rebuilt pack. No approvals are written."""

import csv
from contextlib import closing
import hashlib
import json
import math
import re
import sqlite3

from content_core import ROOT, read_json


def projection(word, labels):
    values = [word['word'], word['ipa'], word['pos'], word['meaning']]
    values.extend(p['en'] + '=' + p['zh'] for p in word['phrases'] + word['examples'])
    values.append(labels[word['concept']])
    extra = [s['pos'] + ' ' + s['meaning'] for s in word.get('additionalSenses', [])]
    if extra:
        values.append(' / '.join(extra))
    if word.get('usageNote'):
        values.append(word['usageNote'])
    raw = json.dumps(values, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def verify():
    data = read_json(ROOT / 'src/data/content.json')
    ledger = ROOT / 'docs/verification' / (data['version'] + '-card-screen.tsv')
    labels = {c['id']: c['label'] for c in data['concepts']}
    with closing(sqlite3.connect((ROOT / 'public/lexicon.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        content_hash = db.execute("SELECT value FROM metadata WHERE key='contentHash'").fetchone()
        if not content_hash or json.loads(content_hash[0]) != data['hash']:
            raise ValueError('SQLite 与当前词包版本不一致。请先重建内容。')
        fingerprints = dict(db.execute('SELECT id, fingerprint FROM words'))

    seen, signals = set(), 0
    with ledger.open(encoding='utf-8', newline='') as source:
        reader = csv.DictReader(source, delimiter='\t')
        for word, row in zip(data['words'], reader, strict=True):
            key = word['id']
            if (key in seen or key != row['wordId'] or word['word'] != row['word']
                    or fingerprints.get(key) != row['fingerprint']
                    or projection(word, labels) != row['inputSha256']):
                raise ValueError(f'词卡、顺序或指纹不一致：{key}')
            seen.add(key)
            if (None in row or not all(row.values())
                    or not all(re.fullmatch('[0-6]', row[k]) for k in ('initial', 'current'))
                    or row['secondPass'] not in {'current', 'previous', 'none'}
                    or row['current'] != '0' and row['secondPass'] != 'current'):
                raise ValueError(f'复核记录缺项：{key}')
            for field in ['head', 'phrase1', 'phrase2', 'example1', 'example2', 'concept']:
                if not -1.0001 <= float(row[field]) <= 1.0001:
                    raise ValueError(f'相似度超出范围：{key} {field}')
            for field in ['cmuDistance', 'voiceDistance']:
                if field == 'cmuDistance' and row[field] == 'NA':
                    continue
                if not math.isfinite(float(row[field])) or float(row[field]) < 0:
                    raise ValueError(f'音素距离无效：{key} {field}')
            signals += row['current'] != '0'
    if seen != set(fingerprints):
        raise ValueError('数据库与逐卡记录未一一对应。')
    print(f"{data['version']}: {len(seen)} cards, {signals} model signals. No manual approvals inferred.")


if __name__ == '__main__':
    verify()
