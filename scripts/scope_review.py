"""Prepare offline CET scope worksheets. No study data or release decisions are changed."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

from official_scope import PDF_SHA256, PDF_URL, comparable
from study_scope import ROOT, load_scope, read_json


# Checked against the printed indices of the pinned PDF. The cues are questions
# for the whole group. The outline assigns no definitions to its numbered rows.
NUMBERED = {
    'appropriate': '形容词与动词的读音及 appropriation',
    'bank': '金融机构、河岸及 banking、banker',
    'bore': '使厌烦、钻孔与 bear 的过去式',
    'bound': '三处分列与受约束、前往、边界、跳跃等用法',
    'bow': '弓、船首与鞠躬的读音',
    'box': '箱盒与拳击',
    'can': '情态动词与罐、装罐',
    'check': '检查与支票，注意第二行的 cheque',
    'compound': '复合物、复合的、加重及重音',
    'content': '内容与满意，联系 contented 核对重音',
    'contract': '合同、订约与收缩，对读 contractor、contraction',
    'converse': '交谈与相反，核对跨级标记和重音',
    'court': '法院、庭院、球场与动词用法',
    'date': '日期、约会与椰枣',
    'deal': '处理、交易、发牌与数量短语',
    'defect': '缺陷、叛离与重音，对读 defective、defection',
    'desert': '沙漠、遗弃与重音，联系 desertion',
    'fair': '公平、浅色、集市与 fairly',
    'fall': '落下与季节义',
    'fine': '形容词用法与罚款',
    'firm': '坚定、坚固与公司',
    'flat': '平坦、公寓与音乐用语',
    'fly': '飞行与昆虫，联系 flight',
    'hack': '劈砍、计算机用语及 hacker',
    'hail': '冰雹、招呼与来自某地',
    'host': '主人、主持与表示数量的短语',
    'implement': '工具与实施，联系 implementation',
    'invalid': '无效与病人，核对读音及跨级标记',
    'jam': '果酱与堵塞',
    'jar': '罐与使震动、不协调',
    'just': '公正与刚刚、仅仅',
    'lead': '带领与金属，联系 leader 并核对读音',
    'lie': '说谎与躺卧，联系 liar 并核对两套过去式',
    'light': '光与轻，联系 lighting',
    'like': '喜欢与相似，注意 likely 和 likelihood',
    'live': '生活与现场的，跨页核对两个读音',
    'long': '长度与渴望',
    'mean': '三处分别核对表示、刻薄和平均值等用法',
    'mine': '三处分别核对代词、矿井和地雷等用法',
    'minute': '分钟与微小，核对读音',
    'miss': '错过、思念与大写称谓',
    'mount': '登上、装配与山名',
    'novel': '小说与新颖，对读 novelist、novelty',
    'object': '物体、目标、反对与重音，联系 objection',
    'orient': '定向与东方，注意大小写与词性',
    'park': '公园与停车',
    'patient': '有耐心与病人，联系 patience',
    'post': '邮递、岗位与柱子',
    'pound': '重量、货币与猛击',
    'present': '三处分列与在场、当下、礼物、呈现等用法及重音',
    'press': '新闻出版与按压，联系 pressure',
    'project': '项目、投射与重音，联系 projector、projection',
    'race': '族群与竞赛，联系 racial',
    'resort': '度假地与求助、诉诸',
    'rest': '休息与余下部分',
    'row': '一排、划船与争吵的读音',
    'second': '第二、秒与附议',
    'sound': '声音与健全、可靠',
    'stamp': '邮票、印章与跺脚',
    'staple': '主要产品与订书钉，核对 stapler 及跨级标记',
    'stem': '茎、源自与遏止',
    'stick': '棍棒、粘住与坚持，联系 sticky',
    'still': '仍然、静止与名词用法',
    'store': '商店与储存，联系 storage',
    'story': '故事与楼层，第二行同时核对 storey',
    'strain': '压力、拉伤与品系',
    'stroke': '击打、笔画、抚摸与中风',
    'subject': '主题、主语、受制于、使遭受及重音',
    'suit': '适合、套装与诉讼，联系 suitable',
    'swallow': '吞咽与燕子',
    'tear': '眼泪与撕裂，核对读音和动词变形',
    'tense': '紧张与时态，联系 tension',
    'utter': '说出与完全的，联系 utterly',
    'well': '好、健康与水井',
    'wind': '风与缠绕，核对读音和动词变形',
}
UNNUMBERED = {
    'march': '分开核对月份 March 和小写 march，不按同一拼写键合并用法。',
    'may': '分开核对月份 May 和情态动词 may，保留原始大小写。',
    'aesthetic': '对读 esthetic/aesthetic 和附列的 aesthetics、esthetics/aesthetics，核对重复收录。',
    'despatch': '对读 dispatch/despatch，保留两个不同的行级别。',
    'enquire': '对读 inquire/enquire 及两行附列形式 enquiry。',
    'ensure': '对读 insure/ensure 与 insurance，核对语境后再确定重合范围。',
    'gaol': '对读 jail/gaol 与单列的 gaol，核对地区拼写。',
    'petrol': '对读 gasoline/petrol 和单列的 petrol，核对地区用词。',
    'tire': '对读 tired 等附列形式与 tyre/tire，分别核对疲劳和轮胎用法。',
}

DEFERRED = {
    'b.c.': '仅有参考四六级标签。核对纪年缩写的大小写和句点后再定体例。',
    'i.e.': '仅有参考四六级标签。核对拉丁缩写的句点及衔接用法。',
    'ice cream': '与 PDF 第79页 ice-cream（cet16-079-11）对读，优先核对同卡异拼。',
    'mr.': '有基础标签。核对称谓的大小写、句点和朗读方式，另查 mister。',
    'ms.': '有基础标签。核对称谓的大小写、句点和朗读方式，勿径并入 miss。',
    'no.': '有基础标签。先辨编号缩写与第97页的 no（cet16-097-35），保留句点。',
    'p.m.': '仅有参考四六级标签。核对时间缩写的大小写、句点和朗读方式。',
}

SPELLING_NOTES = {
    'cance': '固定参考表仅有 gk 标签，无大纲行。原意未明，不据近形词猜改。',
    'celcius': '原栏为 Celsius/-cius。对照 SI 单位名称 Celsius，保留原文供核。',
    'connecxion': 'PDF 第20页说明明列 connection/connexion。第46页 -xion 等长替换多留了 c，'
                  '建议排除误展开，另审 connexion 的收录方式。',
    'humourous': '对照同一行的名词和形容词。核对词典的 humorous，勿机械保留名词中的 u。',
    'instalation': '核对名词 installation，勿把动词 instal(l) 的括号规则直接套用到名词。',
    'jewelery': '对读本栏的 jewellery 和基础参考另收的 jewelry，保留原栏供核。',
    'sobre': '原栏为 sober/-re。核对 sober 的英语用法，其他语种的同形词不足以确定异拼。',
}

HAND_FILLED = ('decision', 'reviewer', 'evidence')
REVIEW_SHEETS = ('decisions', 'variants', 'homographs')
FACTS = ('kind', 'word', 'spelling', 'card', 'cardId', 'studyLevel', 'tags', 'proposal', 'reason',
         'recordId', 'slot', 'expression', 'printedIndex', 'role', 'mark', 'grade', 'gradeBasis', 'pdfPage', 'printedPage',
         'row', 'rowForms', 'source', 'references')


def variant_advice(expression, spelling):
    key = spelling.casefold()
    if key in SPELLING_NOTES:
        return '建议不单列', SPELLING_NOTES[key]
    if key in {'honourary', 'glamourous', 'cigaret', 'instal'}:
        return '保留待辨', '对照批次词典线索核对使用频率和推荐拼写，避免两形无区别地并教。'
    if expression in ('Biblical/biblical', 'Internet/internet'):
        return '同卡分记', '大小写不同，保留两个原拼写的裁定，勿重复统计卡片。'
    if expression in ('advisor/-er', 'labo(u)r', 'skeptical/sceptical', 'judg(e)ment', 'specialty/speciality'):
        return '建议保留', '第20页说明也列出这组异拼，核对两个拼写的展示与索引。'
    if expression == 'connection/-xion':
        return '建议保留', '第20页说明直接列有 connection，另核对同栏的缩写式替换。'
    if expression == 'a/an':
        return '分别保留', '核对两个冠词形式与后接读音的搭配。'
    if expression == "coup(d'état)":
        return '分别保留', '核对独立词和含空格的短语，保留撇号及重音符号。'
    if expression == 'homosexual/homo':
        return '保留待辨', '核对缩略用法的语体风险及与大写 Homo 的区别。'
    if expression in ('check/cheque', 'insure/ensure', 'practise/-ice', 'license/-ce', 'stor(e)y',
                      'tyre/tire', 'meter/-tre', 'program(me)', 'disk/disc', 'electric(al)'):
        return '分别核对', '逐形核对词性、地区和适用语境，注意只在部分用法重合的可能。'
    if expression in ('chairman/chairperson', 'hero/heroine', 'landlord/landlady', 'prince/princess',
                      'spokesman/spokeswoman', 'sportsman/sportswoman', 'steward(ess)', 'waiter/waitress'):
        return '分别保留', '核对称谓所指及使用语境，分别保留词形。'
    if expression in ('advertisement/ad', 'apartment/apt.', 'auto(mobile)', 'barbecue/BBQ',
                      'bicycle/bike', 'demonstration/demo', 'dormitory/dorm', 'exam(ination)',
                      'gym(nasium)', 'hamburger/burger', 'influenza/flu', 'kilogram(me)/kilo',
                      'laboratory/lab', 'math(ematics)/maths', 'memorandum/memo', 'photo(graph)',
                      'refrigerator/fridge', 'technology/tech', 'telephone/phone', 'television/TV'):
        return '分别保留', '核对全称、短形及其读法，保留原有大小写与标点。'
    if '/-' in expression:
        return '建议保留', '逐字核对短横线后的替换范围，确认替换后的拼写及地区用法。'
    if '(' in expression:
        return '建议保留', '核对括号所含字母的取舍和用法，分别查验两个拼写。'
    return '建议保留', '原栏完整并列。核对两形的用法、地域和语体差别。'


def sources(root):
    """Read just headwords and provenance. No generated content, topics or senses."""
    cards, catalogs, checks, questions = {}, {}, defaultdict(list), {}
    for path in sorted((root / 'content/editorial').glob('*.tsv')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            spelling = line.split('|', 1)[0]
            key = spelling.casefold()
            if key in cards:
                raise ValueError(f'原稿词目重复 {spelling}')
            cards[key] = spelling
    if not cards:
        raise ValueError('找不到词卡原稿。')
    for path in sorted((root / 'content/catalogs').glob('*.json')):
        for card_id in read_json(path)['wordIds']:
            catalogs.setdefault(card_id, path.relative_to(root).as_posix())
    for path in sorted((root / 'content/batches').glob('*.json')):
        batch = read_json(path)
        questions.update(batch.get('retainedNormalizationQuestions', {}))
        references = batch.get('referenceChecks', {})
        if isinstance(references, list):
            for group in references:
                for word in group['words']:
                    checks[word.casefold()].extend(group['urls'])
        else:
            for word, urls in references.items():
                checks[word.casefold()].extend(urls)
    for word, item in questions.items():
        checks[word].extend(item['references'])
    for form in ('advisor/-er', 'labo(u)r', 'skeptical/sceptical', 'judg(e)ment',
                 'specialty/speciality', 'connection/-xion'):
        checks[form].append(PDF_URL + '#page=20')
    for key, page in (('ice cream', 79), ('no.', 97), ('resume', 20), ('résumé', 20)):
        checks[key].append(f'{PDF_URL}#page={page}')
    return cards, catalogs, checks, questions


def location(record, form, index=''):
    forms = record['forms']
    return {
        'recordId':record['id'], 'slot':str(form['slot']), 'expression':form['expression'],
        'printedIndex':index, 'role':form['role'], 'grade':record['grade'],
        'mark':'★' if record['starred'] else '',
        'gradeBasis':'printed-head-mark' if form['role'] == 'head' else 'inherited-from-row',
        'pdfPage':str(record['pdfPage']), 'printedPage':str(record['printedPage']),
        'row':str(record['row']), 'rowForms':' | '.join(f['expression'] for f in forms),
        'source':f"{PDF_URL}#page={record['pdfPage']}",
    }


def tables(root=ROOT):
    scope = load_scope(root)
    data = read_json(root / 'content/scope/cet2016-records.json')
    if data['pdfSha256'] != PDF_SHA256 or scope['official']['rawSha256'] != PDF_SHA256:
        raise ValueError('原始 PDF 与所核词表不符。')
    entries = scope['entries']
    cards, catalogs, checks, questions = sources(root)
    result = {name:[] for name in ('variants', 'homographs', 'decisions', 'supplement')}
    cells, heads = defaultdict(list), defaultdict(list)
    proposed = []
    for record in data['records']:
        for form in record['forms']:
            if form['expansion'] == 'proposed':
                proposed.append((record, form))
            for word in dict.fromkeys(s.casefold() for s in form['variants']):
                cells[word].append((record, form))
                if form['role'] == 'head':
                    heads[word].append((record, form))
    groups = {key:rows for key, rows in heads.items() if len(rows) > 1}
    if (len(proposed) != scope['study']['normalizationCells']
            or groups.keys() != NUMBERED.keys() | UNNUMBERED.keys()):
        raise ValueError('大纲分列或变体发生变化，请重新核对原页。')
    # Numbered groups on these pages run from 1 in physical order, including
    # page breaks. The optional PDF check independently reads the glyphs.
    indices = {(record['id'], form['slot']):str(i)
               for word in NUMBERED for i, (record, form) in enumerate(groups[word], 1)}
    indices.update({('cet16-108-38', 1):'1', ('cet16-108-38', 2):'2'})

    def add(sheet, kind, spelling, where, proposal, reason, tags=None):
        word = spelling.casefold()
        urls = checks.get(word, []) + checks.get(where.get('expression'), [])
        if tags is None:
            tags = scope['reference'].get(word, [])
        row = {
            'kind':kind, 'word':word, 'spelling':spelling, 'card':cards.get(word, ''),
            'cardId':('dl-' + word) if word in cards else '',
            'studyLevel':entries.get(word, {}).get('level', '扩展' if word in cards else ''),
            'tags':' '.join(tags), 'proposal':proposal, 'reason':reason, **where,
            'references':' '.join(dict.fromkeys(urls)),
        }
        fields = FACTS + HAND_FILLED if sheet in REVIEW_SHEETS else FACTS
        result[sheet].append({k:row.get(k, '') for k in fields})

    def locate(record, form):
        return location(record, form, indices.get((record['id'], form['slot']), ''))

    for record, form in proposed:
        for spelling in form['variants']:
            add('variants', 'normalization', spelling, locate(record, form),
                *variant_advice(form['expression'], spelling))

    for word, rows in sorted(groups.items()):
        for record, form in rows:
            spelling = next(s for s in form['variants'] if s.casefold() == word)
            if word in NUMBERED:
                kind, proposal = 'numbered', '逐行核对'
                reason = f"本行上标 {indices[record['id'], form['slot']]}。组内对照{NUMBERED[word]}。"
            else:
                kind = 'case' if word in ('march', 'may') else 'overlap'
                proposal, reason = '分记来源', UNNUMBERED[word]
            add('homographs', kind, spelling, locate(record, form), proposal, reason)

    # Preserve the difference between the seven ECDICT entry types held aside
    # before merging and the target spellings which currently have no card.
    target = {word for word, entry in entries.items() if entry['required']}
    ecdict = 'content/scope/ecdict-words.tsv'
    for word in sorted(target - cards.keys()):
        entry = entries[word]
        question = questions.get(word)
        if question and (question['display'] != entry['display'] or question['evidence'] != entry['evidence']):
            raise ValueError(f'词目 {word} 的批次证据与范围索引不符。')
        if word in SPELLING_NOTES and not question:
            raise ValueError(f'找不到 {word} 的批次核对记录。')
        where = locate(*cells[word][0]) if cells[word] else {'source':ecdict}
        proposal = '建议不单列' if word in SPELLING_NOTES else '核对缺卡'
        add('decisions', 'missing', entry['display'], where, proposal,
            SPELLING_NOTES.get(word, '暂定目标缺卡。先核对来源是否支持独立收录。'))
    for item in scope['source']['deferredEntries']:
        word = item['word']
        where = {'source':'content/scope/source.json#deferredEntries'}
        add('decisions', 'deferred', word, where, '暂不单列',
            DEFERRED.get(word, '单独核对收录体例和大小写。'), item['tags'])
    for word in sorted(cards.keys() - target):
        card_id = 'dl-' + word
        source = catalogs.get(card_id, 'content/editorial') + '#' + card_id
        reason = ('仅有参考四六级标签，无官方行或基础标签。' if word in scope['reference']
                  else '固定参考索引和官方展开均未收录。')
        add('decisions', 'extension', cards[word], {'source':source}, '保留为扩展',
            reason + '保留原卡及学习记录。若移出课程，须先验证归档迁移。')

    for word, rows in sorted(cells.items()):
        if word in ('resume', 'résumé'):
            kind, reason = 'accent', '第20页说明举例 resume。分开核对原表的 resume 与 résumé，勿去重音符号。'
        elif word not in groups and len(rows) > 1:
            kind, reason = 'listed', '同一拼写出现于多个格，核对其词目或附列角色及行级别。'
            if word == 'prayer':
                reason = '同一行有两个带上标的 prayer。按槽位分别核对，不按 recordId 合并。'
        else:
            continue
        for record, form in rows:
            add('supplement', kind, word, locate(record, form), '补充核对', reason)
    return result


def read_sheet(raw, generated=False):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''), delimiter='\t')
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not set(HAND_FILLED).issubset(fields):
        raise ValueError('复核表缺列或含有重名列。')
    rows = list(reader)
    if generated and any(row.get(k) for row in rows for k in HAND_FILLED):
        raise ValueError('生成表含人工填写内容。请先将已填表格另存为复核副本。')
    return rows


def draft(report, copies):
    """Group only explicitly supplied human entries, retaining the original spelling keys."""
    def identity(row):
        return tuple(row[field] for field in FACTS)

    output = {'scopeDecisions':[], 'scopeAdjudications':{'normalization':[], 'homographs':[]}}
    choices = {}
    for name in REVIEW_SHEETS:
        submitted = {}
        for row in copies[name]:
            if row.keys() != report[name][0].keys() or None in row.values():
                raise ValueError(f'{name} 的列与复核表不符。')
            key = identity(row)
            if key in submitted:
                raise ValueError(f"{name} 重复行 {row['word']} {row['recordId']}")
            submitted[key] = {k:row[k].strip() for k in HAND_FILLED}
        if submitted.keys() != {identity(r) for r in report[name]}:
            raise ValueError(f'{name} 缺行或依据已变化，请核对最新原表。')

        groups = defaultdict(list)
        for row in report[name]:
            key = (row['recordId'], row['slot']) if name == 'variants' else row['word']
            groups[key].append({**row, **submitted[identity(row)]})
        for key, rows in groups.items():
            if not any(r[k] for r in rows for k in HAND_FILLED):
                continue
            first = rows[0]
            reviewer = first['reviewer']
            if not reviewer or any(r['reviewer'] != reviewer or len(r['evidence']) < 10
                                   or not r['decision'] for r in rows):
                raise ValueError(f'{key} 同组各行需填写裁定、同一份署名及至少十字的依据。')
            if name != 'homographs':
                for row in rows:
                    word, decision = row['word'], row['decision']
                    if decision not in ('include', 'exclude') or choices.setdefault(word, decision) != decision:
                        raise ValueError(f'{word} 裁定无效或与其他行冲突。')
            if name == 'decisions':
                output['scopeDecisions'].append({k:first[k] for k in ('word', *HAND_FILLED)})
            elif name == 'variants':
                output['scopeAdjudications']['normalization'].append({
                    'recordId':key[0], 'slot':int(key[1]), 'expression':first['expression'],
                    'variants':{r['spelling']:r['decision'] for r in rows}, 'reviewer':reviewer,
                    'evidence':' / '.join(f"{r['spelling']} {r['evidence']}" for r in rows),
                })
            else:
                output['scopeAdjudications']['homographs'].append({
                    'word':key, 'records':{r['recordId']:r['decision'] for r in rows}, 'reviewer':reviewer,
                    'evidence':' / '.join(f"{r['recordId']} {r['evidence']}" for r in rows),
                })
    return output


def verify_pdf(raw, report):
    """Check the indices omitted by the original 9–10.5 pt spelling extraction."""
    if hashlib.sha256(raw).hexdigest() != PDF_SHA256:
        raise ValueError('PDF SHA-256 与登记值不符。')
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError('原页复算需要 requirements-scope.txt 中的 pypdf。') from exc

    reader = PdfReader(io.BytesIO(raw))
    if 'connection/connexion' not in comparable(reader.pages[19].extract_text()):
        raise ValueError('PDF 第20页异拼说明未对齐。')
    pages = defaultdict(list)
    for row in read_json(ROOT / 'content/scope/cet2016-records.json')['records']:
        pages[row['pdfPage']].append(row)
    actual = {}
    for number, records in pages.items():
        # The pinned typeface places small digits about 4.5 pt above a row's baseline.
        # Ignore page numbers and running titles, which use larger sizes.
        def visit(text, cm, tm, font, size):
            if not (5 < size < 5.5 and text.strip().isdecimal()):
                return
            x, y = cm[4] + tm[4], cm[5] + tm[5]
            record = min(records, key=lambda r:abs(y - r['baseline'] - 4.5))
            slot = 0 if x < 169 else 1 if x < 251 else 2
            key = (record['id'], str(slot))
            if abs(y - record['baseline'] - 4.5) > 2 or key in actual:
                raise ValueError(f'上标定位不明确 {key}')
            actual[key] = str(int(text.strip()))
        reader.pages[number - 1].extract_text(visitor_text=visit)
    expected = {(r['recordId'], r['slot']):r['printedIndex']
                for name in ('homographs', 'supplement') for r in report[name] if r['printedIndex']}
    if actual != expected:
        raise ValueError(f'印刷上标不符 {sorted(actual.items() ^ expected.items())}')
    print(f'PDF SHA-256 OK, printed indices={len(actual)}', file=sys.stderr)


def render(rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, rows[0].keys(), delimiter='\t', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='只读比对生成物')
    mode.add_argument('--review', type=Path, help='只读校验已填副本目录，向标准输出打印人工填写的策略片段')
    parser.add_argument('--verify-pdf', metavar='PDF', help='用已登记的原 PDF 核对上标，- 表示从标准输入读取')
    args = parser.parse_args()
    report = tables()
    if args.verify_pdf:
        raw = sys.stdin.buffer.read() if args.verify_pdf == '-' else Path(args.verify_pdf).read_bytes()
        verify_pdf(raw, report)
    if args.review:
        copies = {}
        for name in REVIEW_SHEETS:
            path = args.review / f'scope-review-{name}.tsv'
            copies[name] = read_sheet(path.read_bytes())
        print(json.dumps(draft(report, copies), ensure_ascii=False, indent=2))
        return
    changed = {}
    for name, rows in report.items():
        path = ROOT / f'content/reports/scope-review-{name}.tsv'
        data = render(rows)
        current = path.read_bytes() if path.exists() else None
        if current != data:
            changed[path] = data
            if current and name in REVIEW_SHEETS and not args.check:
                read_sheet(current, generated=True)
    if args.check and changed:
        raise SystemExit('范围复核表需重建 ' + ', '.join(path.name for path in changed))
    for path, data in changed.items():
        path.write_bytes(data)
    print(' '.join(f'{name}={len(rows)}' for name, rows in report.items()))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
