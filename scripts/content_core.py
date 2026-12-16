"""Local content production: review evidence, a portable SQLite catalogue, release gates."""
from pathlib import Path
import hashlib, json, re, sqlite3, tempfile, os, threading
from datetime import datetime, timezone
from contextlib import closing
from functools import lru_cache
from audio_assets import audio_duration, audio_filename, matching_opus_synthesis, matching_wav_synthesis
from delivery_artifacts import approved_artifact
from study_scope import load_scope

ROOT = Path(__file__).resolve().parents[1]
REVIEW_AXES = {
    'meaning': '词性与核心释义', 'pronunciation': '音标与三段发音',
    'usage': '搭配与英文例句', 'translation': '中文翻译',
    'classification': '语义位置与构词关系', 'license': '来源与再分发许可',
}
LOCK = threading.RLock()

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name+'.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)

def _batch_sources(root):
    """Bind each spelling to its own evidence and the batch-wide authorship."""
    sources = {}
    for path in sorted((root/'content/batches').glob('*.json')):
        batch = read_json(path)
        common = {k:v for k,v in batch.items() if k not in (
            'topics','sourceRecords','referenceChecks','retainedNormalizationQuestions')}
        records = {k.casefold():v for k,v in batch.get('sourceRecords',{}).items()}
        checks = batch.get('referenceChecks',{})
        if isinstance(checks,list):
            # Older batches grouped several spellings under one set of reference URLs.
            grouped = {}
            for check in checks:
                for word in check['words']:
                    grouped.setdefault(word.casefold(),[]).append(check)
            checks = grouped
        else:
            checks = {k.casefold():v for k,v in checks.items()}
        for topic in batch['topics']:
            words = topic['words']
            for word in words.split() if isinstance(words,str) else words:
                key = word.casefold()
                sources.setdefault(key,[]).append({
                    'batch':common, 'topic':topic.get('id'), 'spelling':word,
                    'sourceRecords':records.get(key), 'referenceChecks':checks.get(key),
                })
    return sources

def _inputs(root):
    data = read_json(root/'src/data/content.json')
    unhashed = {k:v for k,v in data.items() if k != 'hash'}
    if data['hash'] != digest(unhashed):
        raise ValueError('词包内容与校验值不一致，请先重新生成词包。')
    scope = load_scope(root)  # validates pinned sources, row counts and adopted file hashes
    if data.get('scopeId') and not scope['study']:
        raise ValueError('当前词包需要正式范围索引，请先生成学习范围。')
    groups = {g['id']:digest(g) for g in data['families']}
    locations = {g['id']:digest(g) for name in ('topics','scenes','concepts') for g in data[name]}
    manifest = read_json(root/'public/audio/manifest.json')
    by_file = {a['file']:a for a in manifest}
    if len(by_file) != len(manifest):
        raise ValueError('音频清单存在重复文件。')
    provenance = root/'content/audio-provenance.json'
    voice = read_json(provenance) if provenance.exists() else None
    source = digest({'reference':scope['source'],'official':scope['official'],'study':scope['study'],
                     'license':data['license'],'audioProvenance':voice})
    originals={}
    for file in (root/'content/editorial').glob('*.tsv'):
        for line in file.read_text(encoding='utf-8').splitlines():
            if not line.strip(): continue
            key=line.split('|',1)[0].casefold()
            if key in originals: raise ValueError(f'原稿词目重复：{key}')
            originals[key]=(file.stem,line)
    return {'root':root, 'data':data, 'scope':scope, 'groups':groups, 'locations':locations,
            'manifest':by_file, 'originals':originals, 'source':source, 'batches':_batch_sources(root),
            'words':{word['id']:word for word in data['words']}}

def _inspect_card(inputs, word):
    key = word['word'].casefold()
    topic, original = inputs['originals'].get(key,(None,None))
    expected=[word['word'],word['ipa'],word['pos'],word['meaning'],word['level'],word['family'],
              ';'.join(p['en']+'::'+p['zh'] for p in word['phrases']),
              *[e['en']+'::'+e['zh'] for e in word['examples']]]
    matches = topic==word['topic'] and original=='|'.join(expected)
    audio_directory = (inputs['root']/'public/audio').resolve()
    assets, issues = [], []
    for clip, text in [(word,word['word']+'.'), *[(e,e['en']) for e in word['examples']]]:
        asset = clip['audio']
        name = audio_filename(asset)
        path = (audio_directory/name).resolve()
        if path.parent != audio_directory:
            raise ValueError('音频路径超出了内容目录。')
        audio = path.read_bytes() if path.is_file() else None
        sha = hashlib.sha256(audio).hexdigest() if audio is not None else None
        entry = inputs['manifest'].get(name, {})
        if (not sha or sha != entry.get('sha256') or text != entry.get('text')
                or (path.suffix == '.ogg' and not matching_opus_synthesis(
                    entry, clip.get('synthesisText', text), clip.get('audioPhonemes')))
                or (path.suffix == '.wav' and not matching_wav_synthesis(
                    entry, clip.get('synthesisText', text), clip.get('audioPhonemes')))):
            issues.append({'word':word['word'],'asset':asset,'issue':'audio-missing-or-changed'})
        if audio is not None:
            try:
                if round(audio_duration(audio, path.suffix), 3) != entry.get('seconds'):
                    raise ValueError('audio-duration')
            except ValueError:
                issues.append({'word':word['word'],'asset':asset,'issue':'audio-format-or-duration'})
        assets.append({'path':asset,'sha256':sha,'manifest':entry})
    fingerprint = digest({
        'word':{k:v for k,v in word.items() if k != 'reviewStatus'},
        'family':inputs['groups'][word['family']],
        'location':[inputs['locations'][word[k]] for k in ('topic','scene','concept')],
        'source':inputs['source'],'batch':inputs['batches'].get(key),'audio':assets,
        'editorialTopic':topic,'editorialLine':original,
    })
    return fingerprint, matches, issues

def _reviews(root):
    reviews = read_json(root/'content/reviews.json')
    if reviews.get('schemaVersion') != 1 or not isinstance(reviews.get('records'), list):
        raise ValueError('校审记录格式不兼容。')
    return reviews

def workspace(root=ROOT):
    root = Path(root)
    inputs = _inputs(root)
    scope = inputs['scope']
    fingerprints, issues, source_issues = {}, [], []
    for word in inputs['data']['words']:
        fingerprint, matches, audio_issues = _inspect_card(inputs,word)
        fingerprints[word['id']] = fingerprint
        if not matches: source_issues.append(word['id'])
        issues.extend(audio_issues)
    reviews = _reviews(root)
    return {'root':root,'data':inputs['data'],'source':scope['source'],'scope':scope,
            'candidates':{w:e['tags'] for w,e in scope['entries'].items()},
            'latest':{r['wordId']:r for r in reviews['records']},'reviews':reviews,
            'fingerprints':fingerprints,'audioIssues':issues,'sourceIssues':source_issues}

def valid_approval(record):
    return (record.get('decision') == 'approved' and
            isinstance(record.get('reviewer'),str) and bool(record['reviewer'].strip()) and
            isinstance(record.get('evidence'),str) and len(record['evidence'].strip()) >= 10 and
            set(record.get('checks',{})) == set(REVIEW_AXES) and
            all(value is True for value in record['checks'].values()) and
            bool(re.fullmatch(r'[0-9a-f]{64}',record.get('fingerprint',''))) and
            bool(re.fullmatch(r'\d{4}-\d\d-\d\dT.*(?:Z|\+00:00)',record.get('reviewedAt',''))))

def review_status(ws, word_id):
    record = ws['latest'].get(word_id)
    if not record: return 'pending'
    if record.get('fingerprint') != ws['fingerprints'][word_id]: return 'stale'
    if record.get('decision') == 'changes-requested': return 'changes-requested'
    return 'approved' if valid_approval(record) else 'pending'

def reference_level(tags):
    return '基础' if set(tags)&{'zk','gk'} else '四级' if 'cet4' in tags else '六级'

def _review_check(cards, approved, stale):
    return {'id':'reviews','label':'词卡逐项人工校审','passed':approved==cards,
            'detail':f'{approved}/{cards}张有效通过，{stale}张因内容变更待重审'}

def _signed(item):
    return (isinstance(item,dict) and isinstance(item.get('reviewer'),str)
            and bool(item['reviewer'].strip()) and isinstance(item.get('evidence'),str)
            and len(item['evidence'].strip()) >= 10)

def _unique_signed(items, *fields):
    """Reject conflicting records instead of accepting the last one silently."""
    unique = {}
    for item in items if isinstance(items,list) else []:
        if not isinstance(item,dict): continue
        keys = tuple(item.get(field) for field in fields)
        if not all(type(key) is int if name=='slot' else isinstance(key,str) and key.strip()
                   for name,key in zip(fields,keys)): continue
        key = keys[0] if len(keys)==1 else keys
        unique[key] = item if key not in unique and _signed(item) else None
    return {key:value for key,value in unique.items() if value}

def _scope_pending(ws, policy, decisions, expected):
    # Reconstruct the inventory from the pinned records, never from editable queue counts.
    deferred = {row['word'] for row in ws['source'].get('deferredEntries',[])}
    pending = {'normalization':[], 'homographs':[], 'deferred':sorted(deferred-decisions.keys())}
    official = ws['scope']['official']
    if not official: return pending
    raw = (ws['root']/'content/scope/cet2016-records.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != official['adoptedSha256']:
        raise ValueError('官方词表索引与来源校验值不一致。')
    items = policy.get('scopeAdjudications',{})
    if not isinstance(items,dict): items = {}
    variants = _unique_signed(items.get('normalization'), 'recordId','slot')
    homographs = _unique_signed(items.get('homographs'),'word')
    heads = {}
    for row in json.loads(raw)['records']:
        for form in row['forms']:
            if form['role']=='head':
                for spelling in form['variants']:
                    heads.setdefault(spelling.casefold(),set()).add(row['id'])
            if form['expansion']=='proposed':
                key = (row['id'],form['slot'])
                decision = variants.get(key,{})
                choices = {word:'include' if word.casefold() in expected else 'exclude'
                           for word in form['variants']}
                if decision.get('expression')!=form['expression'] or decision.get('variants')!=choices:
                    pending['normalization'].append(f'{key[0]}:{key[1]}')
    for word, ids in sorted(heads.items()):
        if len(ids)<2: continue
        rows = homographs.get(word,{}).get('records')
        if (not isinstance(rows,dict) or rows.keys()!=ids or
                not all(isinstance(note,str) and note.strip() for note in rows.values())):
            pending['homographs'].append(word)
    return pending

def release_report(ws):
    root, data = ws['root'], ws['data']
    policy = read_json(root/'content/release-policy.json')
    app_version = read_json(root/'package.json')['version']
    cards = {w['word'].lower():w for w in data['words']}
    decisions = {w:d for w,d in _unique_signed(policy['scopeDecisions'],'word').items()
                 if d.get('decision') in ('include','exclude')}
    invalid_decisions = len(policy['scopeDecisions'])-len(decisions)
    expected = {w for w,e in ws['scope']['entries'].items() if e['required'] and decisions.get(w,{}).get('decision') != 'exclude'}
    expected.update(w for w,d in decisions.items() if d['decision'] == 'include')
    missing = sorted(expected-set(cards))
    outside = sorted(set(cards)-{w for w,e in ws['scope']['entries'].items() if e['required']})
    unresolved = [w for w in outside if w not in decisions]
    invalid_included = [w for w in cards if decisions.get(w,{}).get('decision') == 'exclude']
    level_issues = [w for w,card in cards.items() if card['level'] != ws['scope']['entries'].get(w,{}).get('level','扩展')]
    approved = sum(review_status(ws,w['id']) == 'approved' for w in data['words'])
    stale = sum(review_status(ws,w['id']) == 'stale' for w in data['words'])
    scope = policy['officialScope']
    scope_hash=ws['scope']['study']['adoptedSha256'] if ws['scope']['study'] else ws['source']['adoptedSha256']
    pending = _scope_pending(ws,policy,decisions,expected)
    scope_approved = (scope['status']=='approved' and scope.get('adoptedSha256')==scope_hash
                      and _signed(scope) and not any(pending.values()) and not invalid_decisions)
    def check(key, label, ok, detail): return {'id':key,'label':label,'passed':bool(ok),'detail':detail}
    checks = [
        check('version','正式发行版本',app_version==policy['targetVersion'],f'当前为{app_version}，目标为{policy["targetVersion"]}'),
        check('official-scope','正式范围裁定与验收',scope_approved,
              scope['evidence'] if scope_approved else '需完成逐项裁定并对当前范围校验值署名验收'),
        check('scope-normalization','变体单元逐项裁定',not pending['normalization'],
              f'{len(pending["normalization"])}个变体单元缺少与当前范围一致的逐拼写裁定'),
        check('scope-homographs','同形分列逐项裁定',not pending['homographs'],
              f'{len(pending["homographs"])}个同形拼写缺少逐行义项或排除依据'),
        check('scope-deferred','暂缓体例逐项裁定',not pending['deferred'],
              f'{len(pending["deferred"])}个暂缓体例缺少纳入或排除依据'),
        check('coverage','目标词卡覆盖',not missing,f'{len(expected)}个当前目标拼写，{len(missing)}个尚未成卡'),
        check('scope-decisions','差异词裁定',not unresolved and not invalid_included and not invalid_decisions,
              f'{len(unresolved)}个扩展词未裁定，{len(invalid_included)}个已排除词仍在课程中，{invalid_decisions}条重复或无效裁定'),
        check('levels','参考层级核对',not level_issues,f'{len(level_issues)}张卡与当前范围参考层级不一致'),
        _review_check(len(cards),approved,stale),
        check('source-snapshot','原稿与词包一致',not ws['sourceIssues'],f'{len(ws["sourceIssues"])}张卡与原稿不同，需重新生成内容'),
        check('audio','离线音频完整且匹配正文',not ws['audioIssues'],f'{len(ws["audioIssues"])}项缺失、文本或校验值问题'),
    ]
    if ws['scope']['official']:
        official=ws['scope']['official']
        checks.insert(1,check('official-extraction','官方词表提取校验',official['crossCheckedPages']==129 and official['crossCheckMismatches']==0,'129页文字序列交叉核对通过，公布计数与物理行数分开记录'))
    audit_path = root/'content/reports/scope.json'
    audit = read_json(audit_path) if audit_path.exists() else {}
    checks.append(check('structure','词卡结构校验',audit.get('contentHash')==data['hash'] and audit.get('structuralIssues')==[], '要求当前词包的结构报告，无旧报告替代'))
    for platform, label in [('windows','Windows安装与升级'),('android','安卓真机与升级')]:
        result = policy['platforms'][platform]
        try:
            approved_artifact(root,platform,result,app_version,data['hash'])
            ok = True
        except ValueError:
            ok = False
        checks.append(check(platform,label,ok,result.get('evidence') or '待本次发行产物的验证记录'))
    distribution = policy['distribution']
    checks.append(check('distribution','正式签名与开源分发',distribution['status']=='approved' and len(distribution.get('evidence','').strip())>=10,distribution.get('evidence') or '待正式签名、许可与下载产物核验'))
    return {'schemaVersion':1,'appVersion':app_version,'contentVersion':data['version'],
            'catalogVersion':data.get('catalogVersion',data['version']),'contentHash':data['hash'],
            'candidateWords':len(ws['candidates']),'targetWords':len(expected),'referenceWords':len(ws['scope']['reference']),
            'officialScope':ws['scope']['official'],'studyScope':ws['scope']['study'],
            'cards':len(cards),'targetCards':len(set(cards)&expected),'nonTargetCards':len(set(cards)-expected),'missingCards':len(missing),
            'approvedCards':approved,'staleCards':stale,'levelIssues':level_issues,
            'unresolvedScopeWords':unresolved,'pendingScopeAdjudications':pending,
            'ready':all(c['passed'] for c in checks),'checks':checks}

SCHEMA = '''
PRAGMA foreign_keys=ON;
PRAGMA user_version=2;
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sources(id TEXT PRIMARY KEY, license TEXT NOT NULL, revision TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE candidates(word TEXT PRIMARY KEY, display TEXT NOT NULL, level TEXT NOT NULL, tags TEXT NOT NULL, source_id TEXT NOT NULL REFERENCES sources(id),required INTEGER NOT NULL CHECK(required IN (0,1)),evidence TEXT NOT NULL);
CREATE TABLE topics(id TEXT PRIMARY KEY,label TEXT NOT NULL,ordinal INTEGER NOT NULL);
CREATE TABLE scenes(id TEXT PRIMARY KEY,label TEXT NOT NULL,topic_id TEXT NOT NULL REFERENCES topics(id));
CREATE TABLE concepts(id TEXT PRIMARY KEY,label TEXT NOT NULL,scene_id TEXT NOT NULL REFERENCES scenes(id));
CREATE TABLE families(id TEXT PRIMARY KEY,label TEXT NOT NULL,kind TEXT NOT NULL,note TEXT NOT NULL);
CREATE TABLE words(id TEXT PRIMARY KEY, word TEXT UNIQUE COLLATE NOCASE NOT NULL, ipa TEXT NOT NULL,pos TEXT NOT NULL,meaning TEXT NOT NULL,level TEXT NOT NULL,topic_id TEXT NOT NULL REFERENCES topics(id),scene_id TEXT NOT NULL REFERENCES scenes(id),concept_id TEXT NOT NULL REFERENCES concepts(id),family_id TEXT NOT NULL REFERENCES families(id),audio TEXT NOT NULL,ordinal INTEGER UNIQUE NOT NULL,fingerprint TEXT NOT NULL,review_status TEXT NOT NULL,source TEXT NOT NULL REFERENCES sources(id),data TEXT NOT NULL);
CREATE TABLE phrases(word_id TEXT NOT NULL REFERENCES words(id),ordinal INTEGER NOT NULL,en TEXT NOT NULL,zh TEXT NOT NULL,PRIMARY KEY(word_id,ordinal));
CREATE TABLE examples(word_id TEXT NOT NULL REFERENCES words(id),ordinal INTEGER NOT NULL,en TEXT NOT NULL,zh TEXT NOT NULL,audio TEXT NOT NULL,PRIMARY KEY(word_id,ordinal));
CREATE TABLE forms(word_id TEXT NOT NULL REFERENCES words(id),ordinal INTEGER NOT NULL,text TEXT NOT NULL,PRIMARY KEY(word_id,ordinal));
CREATE TABLE reviews(ordinal INTEGER PRIMARY KEY,word_id TEXT NOT NULL REFERENCES words(id),fingerprint TEXT NOT NULL,decision TEXT NOT NULL,reviewer TEXT NOT NULL,reviewed_at TEXT NOT NULL,data TEXT NOT NULL);
CREATE INDEX words_topic ON words(topic_id);
CREATE INDEX words_status ON words(review_status);
CREATE INDEX reviews_by_word ON reviews(word_id,ordinal);
'''

def build_database(root=ROOT):
    with LOCK:
        return _build_database(root)

def _build_database(root):
    ws = workspace(root)
    root, data = ws['root'], ws['data']
    output = root/'public/lexicon.sqlite'
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='lexicon.',suffix='.sqlite.tmp',dir=output.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(name)) as db:
            db.executescript(SCHEMA)
            report = release_report(ws)
            metadata = {'schemaVersion':2,'packId':data['id'],'contentVersion':data['version'],'catalogVersion':data.get('catalogVersion',data['version']),'contentHash':data['hash'],'releaseReport':report}
            metadata['reviewHistoryHash'] = digest(ws['reviews'])
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v,ensure_ascii=False)) for k,v in metadata.items()])
            source = ws['source']
            db.execute('INSERT INTO sources VALUES (?,?,?,?)',(source['id'],source['license'],source['revision'],json.dumps(source,ensure_ascii=False)))
            official=ws['scope']['official']
            if official:
                db.execute('INSERT INTO sources VALUES (?,?,?,?)',(official['id'],'spelling-and-grade-facts',official['rawSha256'],json.dumps(official,ensure_ascii=False)))
            for source_id in sorted({w['source'] for w in data['words']}):
                origin={'id':source_id,'kind':'original-editorial','license':data['license'],'attribution':'Daily Lexicon contributors','provenance':'content/editorial/README.md'}
                db.execute('INSERT INTO sources VALUES (?,?,?,?)',(source_id,data['license'],source_id,json.dumps(origin,ensure_ascii=False)))
            db.executemany('INSERT INTO candidates VALUES (?,?,?,?,?,?,?)',[(w,e['display'],e['level'],' '.join(e['tags']),official['id'] if official and 'official' in e['origins'] else source['id'],int(e['required']),json.dumps(e['evidence'],ensure_ascii=False)) for w,e in sorted(ws['scope']['entries'].items())])
            db.executemany('INSERT INTO topics VALUES (?,?,?)',[(t['id'],t['label'],i) for i,t in enumerate(data['topics'])])
            db.executemany('INSERT INTO scenes VALUES (?,?,?)',[(s['id'],s['label'],s['topic']) for s in data['scenes']])
            db.executemany('INSERT INTO concepts VALUES (?,?,?)',[(c['id'],c['label'],c['scene']) for c in data['concepts']])
            db.executemany('INSERT INTO families VALUES (?,?,?,?)',[(f['id'],f['label'],f['kind'],f['note']) for f in data['families']])
            for i,word in enumerate(data['words']):
                status = review_status(ws,word['id'])
                db.execute('INSERT INTO words VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(word['id'],word['word'],word['ipa'],word['pos'],word['meaning'],word['level'],word['topic'],word['scene'],word['concept'],word['family'],word['audio'],i,ws['fingerprints'][word['id']],status,word['source'],json.dumps(word,ensure_ascii=False)))
                db.executemany('INSERT INTO phrases VALUES (?,?,?,?)',[(word['id'],n,x['en'],x['zh']) for n,x in enumerate(word['phrases'])])
                db.executemany('INSERT INTO examples VALUES (?,?,?,?,?)',[(word['id'],n,x['en'],x['zh'],x['audio']) for n,x in enumerate(word['examples'])])
                db.executemany('INSERT INTO forms VALUES (?,?,?)',[(word['id'],n,x) for n,x in enumerate(word['forms'])])
            ids = {w['id'] for w in data['words']}
            db.executemany('INSERT INTO reviews VALUES (?,?,?,?,?,?,?)',[(i,r['wordId'],r['fingerprint'],r['decision'],r['reviewer'],r['reviewedAt'],json.dumps(r,ensure_ascii=False)) for i,r in enumerate(ws['reviews']['records']) if r['wordId'] in ids])
            db.commit()
            assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
        os.replace(name,output)
        atomic_json(root/'content/reports/release.json',report)
        return report
    finally:
        if os.path.exists(name): os.unlink(name)

def _input_revision(root):
    # Hash bytes, not just names, timestamps or sizes. Audio clips are never cached.
    paths = [root/'src/data/content.json',root/'public/audio/manifest.json']
    for pattern in ('editorial/*.tsv','batches/*.json','scope/*','audio-provenance.json'):
        paths.extend((root/'content').glob(pattern))
    revision = []
    for path in sorted(paths):
        if path.is_file():
            with path.open('rb') as stream:
                revision.append((path,hashlib.file_digest(stream,'sha256').digest()))
    return tuple(revision)

@lru_cache(maxsize=1)
def _review_inputs(root, revision):
    return _inputs(root)

def _validated_record(inputs, request):
    record = {key:request.get(key) for key in ('wordId','fingerprint','decision','reviewer','checks','evidence')}
    word_id = record['wordId']
    if not isinstance(word_id,str) or word_id not in inputs['words']:
        raise ValueError('只能校审已制作的词卡，待制词尚无正文。')
    if record['decision'] not in ('approved','changes-requested'): raise ValueError('校审决定无效。')
    if not isinstance(record['reviewer'],str) or not 1 <= len(record['reviewer'].strip()) <= 80: raise ValueError('请填写校审署名。')
    if not isinstance(record['evidence'],str) or not 10 <= len(record['evidence'].strip()) <= 5000: raise ValueError('请填写至少10字的核对依据或修改意见。')
    if not isinstance(record['checks'],dict) or set(record['checks']) != set(REVIEW_AXES) or any(type(v) is not bool for v in record['checks'].values()): raise ValueError('逐项校审字段不完整。')
    record['reviewer'] = record['reviewer'].strip()
    record['evidence'] = record['evidence'].strip()
    if 'requestId' in request:
        if not isinstance(request['requestId'],str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',request['requestId']):
            raise ValueError('校审请求标识无效。')
        record['requestId'] = request['requestId']
    fingerprint, matches, issues = _inspect_card(inputs,inputs['words'][word_id])
    if record['fingerprint'] != fingerprint: raise ValueError('词卡、来源或音频已发生变化，请重新构建后校审。')
    if record['decision']=='approved':
        if not all(record['checks'].values()): raise ValueError('标为通过前，请完成六项校对与校听。')
        if not matches: raise ValueError('原稿与词包不一致，请重新生成内容后校审。')
        if issues: raise ValueError('本卡发音文件缺失或与清单不符，请修复后重新校审。')
    return record

def _previous_submission(records, record, request):
    latest = next((r for r in reversed(records) if r['wordId']==record['wordId']),None)
    if 'requestId' in record:
        prior = next((r for r in reversed(records) if r.get('requestId')==record['requestId']),None)
        if prior:
            if all(prior.get(k)==v for k,v in record.items()): return prior
            raise ValueError('校审请求标识已用于其他内容，请刷新后再提交。')
    elif latest and all(latest.get(k)==v for k,v in record.items()):
        return latest  # Old clients have no request identifier.
    if 'previousReviewAt' in request and request['previousReviewAt'] != (latest and latest['reviewedAt']):
        raise ValueError('这张卡已有新的校审记录，请刷新核对后再提交。')
    return None

def _update_review_summary(db, report):
    counts = dict(db.execute('SELECT review_status,COUNT(*) FROM words GROUP BY review_status'))
    approved, stale = counts.get('approved',0), counts.get('stale',0)
    check = _review_check(report['cards'],approved,stale)
    checks = [check if item['id']=='reviews' else item for item in report['checks']]
    # The desk only checks this card. Only the full release scan can certify all assets.
    if all(item['passed'] for item in checks):
        checks.append({'id':'rescan','label':'全库复核','passed':False,
                       'detail':'校审记录有更新，请运行 npm run release:check 复核全部发行条件。'})
    return {**report,'approvedCards':approved,'staleCards':stale,'checks':checks,'ready':False}

def _save_review(db, root, reviews, record, report):
    record['reviewedAt'] = datetime.now(timezone.utc).isoformat()
    records = reviews['records']
    updated = {**reviews,'records':[*records,record]}
    db.execute('INSERT INTO reviews VALUES (?,?,?,?,?,?,?)',
               (len(records),record['wordId'],record['fingerprint'],record['decision'],
                record['reviewer'],record['reviewedAt'],json.dumps(record,ensure_ascii=False)))
    db.execute('UPDATE words SET review_status=? WHERE id=?',(record['decision'],record['wordId']))
    summary = _update_review_summary(db,report)
    db.executemany('UPDATE metadata SET value=? WHERE key=?',[
        (json.dumps(summary,ensure_ascii=False),'releaseReport'),
        (json.dumps(digest(updated)),'reviewHistoryHash')])

    # SQLite and the release report are derived. Publish reviews.json last, after all
    # SQL mutations. On process interruption the desk rebuilds both from this file.
    report_path = root/'content/reports/release.json'
    review_path = root/'content/reviews.json'
    report_written = reviews_written = False
    try:
        atomic_json(report_path,summary)
        report_written = True
        atomic_json(review_path,updated)
        reviews_written = True
        db.commit()
    except BaseException:
        if reviews_written: atomic_json(review_path,reviews)
        if report_written: atomic_json(report_path,report)
        raise
    return record

def submit_review(root, request):
    root = Path(root)
    with LOCK:
        inputs = _review_inputs(root,_input_revision(root))
        record = _validated_record(inputs,request)
        database = root/'public/lexicon.sqlite'
        if not database.exists(): build_database(root)
        with closing(sqlite3.connect(database)) as db:
            db.execute('BEGIN IMMEDIATE')
            metadata = {key:json.loads(value) for key,value in db.execute('SELECT key,value FROM metadata')}
            reviews = _reviews(root)
            current = db.execute('SELECT fingerprint FROM words WHERE id=?',(record['wordId'],)).fetchone()
            if (current != (record['fingerprint'],) or metadata.get('contentHash') != inputs['data']['hash']
                    or metadata.get('reviewHistoryHash') != digest(reviews)):
                raise ValueError('校审库与当前文件不一致，请重新运行内容构建并刷新工作台。')
            prior = _previous_submission(reviews['records'],record,request)
            if prior: return prior
            return _save_review(db,root,reviews,record,metadata['releaseReport'])
