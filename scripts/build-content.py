from pathlib import Path
import json, hashlib, csv, re
from audio_assets import asset_path
from lexical_forms import matched_forms
from study_scope import load_scope

ROOT = Path(__file__).resolve().parents[1]
roots = {
 'spect':('spec / spect','看，观察','root','inspect、aspect、perspective等词的词源与拉丁语“看”的构词形式有关。词形有变化，不按字母相同判断词根。'),
 'scrib':('scrib / script','写','root','scrib与script是“写”的常见构词形式，可联系describe、prescribe与manuscript。'),
 'dict':('dict','说，表达','root','与拉丁语“说”有关。predict可用“提前说出”辅助理解，contradict可用“反着说”辅助理解。'),
 'cred':('cred','相信','root','credible是“可信的”，incredible引申为“难以置信的、极好的”。credit的多个现代义项需结合语境理解。'),
 'struct':('struct','建造，排列','root','construct、structure、reconstruct与infrastructure可联系“建造、组织”的构词线索。'),
 'port':('port','携带，运送','root','transport、portable、support与report的词源中包含“携带、运送”的线索；现代含义结合例句记忆。'),
 'ject':('ject','投，掷','root','reject可联系“往回投”，inject可联系“向内注入”。这是简化的构词记忆线索。'),
 'tract':('tract','拉，引','root','attract可联系“拉向”，distract可联系“拉开注意力”。注意搭配中介词的使用。'),
 'tribut':('tribut','分配，给予','root','contribute与distribute具有共同的历史构词线索，分别联系“贡献”与“分配”。'),
 'form':('form','形状，形成','root','transform、transformation与reform可联系形式或状态的改变。'),
 'flex':('flex','弯曲','root','flexible从“可弯曲”发展出“灵活”的含义，flexibility是相应名词。'),
 'independent':('独立词','按用法理解','independent','这些词本版不作词根拆解，仍完整参加词根轮。使用搭配与例句建立联系。')
}
family_meanings = {
'see':'看见与理解','look':'看与寻找','notice':'察觉变化','observe':'观察与观察者','perceive':'感知与看法',
'think':'思考与想法','consider':'考虑与重新考虑','reflect':'反映与深思','analyze':'分析与分析结果','assume':'假定与假设','infer':'推断与推论','reason':'理由与合理性',
'learn':'学习','teach':'教学','read':'阅读','write':'写作','explain':'解释','express':'表达','communicate':'交流','discuss':'讨论','conclude':'结论',
'friend':'朋友与友谊','help':'帮助','care':'关心与小心','trust':'信任','believe':'相信与信念','create':'创造','connect':'联系','comfort':'舒适与安慰','patient':'耐心','adapt':'适应','sustain':'持续与可持续性','work':'工作','build':'建造'
}
for key,meaning in family_meanings.items():
    roots[key] = (key+' 词族',meaning,'family','按现代派生或相关词形联系记忆。这是词族分组，不将整个英语单词强行称为古典词根。')

modern = {
 'live':'生活与生命','gradual':'逐渐的与逐渐地','frequent':'频繁的与频繁地','occur':'发生与发生的事',
 'breathe':'呼吸的动词与名词','environment':'环境与环境的','pollute':'污染的行为与结果','protect':'保护的行为与措施',
 'nutrition':'营养与营养物质','immune':'免疫的与免疫力','diagnose':'诊断的行为与结果','ecology':'生态与生态相关构词','conserve':'节约与保护',
 'science':'科学与研究用语','method':'方法与方法论','measure':'测量与测得的数值','accurate':'准确的与准确性',
 'empirical':'实证的与实证方式','vary':'可变的与差异','correlate':'相关与相关性','cause':'因果的与因果关系',
 'verify':'核实与验证','replicate':'重复实验与重现','legislate':'立法与法律','democracy':'民主与民主的',
 'autonomy':'自主权与自主的','collaborate':'合作与合作过程','coordinate':'协调与协调过程','integrate':'整合与整合过程',
 'diverse':'不同、多样与多样性','allocate':'分配与分配结果','implement':'落实与实施','transparent':'透明的与透明度','legitimate':'正当的与正当性',
}
for key,meaning in modern.items():
    roots[key]=(key+' 词族',meaning,'family','把相关的现代词形或构词成分放在一起记忆；不将整个单词强行解释为古典词根。')
roots['ecology']=('eco- 相关词','生态与环境','family','ecology与ecological是相关词形；ecosystem使用相同的eco-生态构词成分，不是ecology的直接派生词。')
roots['nutrition']=('nutri- 相关词','营养与养分','family','nutrition与nutrient是词义和历史词形相关的词，不把nutrient当作nutrition的规则派生。')
roots['sequ']=('sequ / secu','跟随，接续','root','sequence与consequence的词源均可联系拉丁语“跟随”的线索；consequence由此发展出“后果”的含义。')
independent = {
 'function-reference':'指代与限定词','function-links':'连接词与时间用语','function-relations':'关系与方向用语',
 'everyday-actions':'日常动作独立词','everyday-places':'日常生活独立词','say':'say','know':'know','use':'use',
 'time-basics':'基础时间独立词','time-change':'过程与持续独立词','health':'健康相关独立词',
 'nature-resources':'资源与环境独立词','measurement':'测量相关独立词','scientific-reasoning':'研究与推理独立词','civic-practices':'公共生活独立词',
}
for key,label in independent.items():
    roots[key]=(label,'按用法理解','independent','这些词按学习语境归置，不认定具有共同词根或直接派生关系。第二轮仍包含本组的每一个词。')
for group_file in sorted((ROOT/'content').glob('groups-*.json')):
    for key,group in json.loads(group_file.read_text(encoding='utf-8')).items():
        roots[key]=tuple(group[field] for field in ['label','meaning','kind','note'])
roots['science']=('science 词族','科学与科学的','family','science、scientific 和 scientist 可联系记忆。research、experiment 与 theory 各有自己的相关词形，分别归组。')

forms = {
 'see':['过去式 saw','过去分词 seen','第三人称 sees'],
 'think':['过去式与过去分词 thought'],
 'thought':['复数 thoughts','也是think的过去式与过去分词'],
 'teach':['过去式与过去分词 taught'],
 'read':['过去式 read /red/','过去分词 read /red/','本卡主读音为原形 /riːd/'],
 'write':['过去式 wrote','过去分词 written','现在分词 writing'],
 'build':['过去式与过去分词 built'],
 'learn':['过去式 learned 或 learnt','过去分词 learned 或 learnt'],
 'analysis':['复数 analyses /əˈnæləsiːz/'],
 'belief':['复数 beliefs'],
 'family':['复数 families'],
 'manuscript':['复数 manuscripts'],
 'vocabulary':['复数 vocabularies（表示多套词汇时）'],
 'transport':['本卡重点为名词','动词读音的重音可能不同'],
 'suspect':['本卡重点为动词','名词 suspect 的重音不同'],
 'this':['复数 these'], 'that':['复数 those'], 'they':['宾格 them','所有格 their'], 'we':['宾格 us','所有格 our'],
 'he':['宾格 him','所有格 his'], 'she':['宾格 her','所有格 her'], 'it':['所有格 its'],
 'go':['过去式 went','过去分词 gone','现在分词 going'], 'come':['过去式 came','过去分词 come'],
 'take':['过去式 took','过去分词 taken'], 'give':['过去式 gave','过去分词 given'],
 'make':['过去式与过去分词 made'], 'get':['过去式 got','美式过去分词常用 gotten'],
 'have':['过去式与过去分词 had','第三人称 has'], 'do':['过去式 did','过去分词 done','第三人称 does'],
 'say':['过去式与过去分词 said /sed/'], 'know':['过去式 knew','过去分词 known'],
 'find':['过去式与过去分词 found'], 'leave':['过去式与过去分词 left'],
 'bring':['过去式与过去分词 brought'], 'keep':['过去式与过去分词 kept'], 'put':['过去式与过去分词 put'],
 'eat':['过去式 ate','过去分词 eaten'], 'drink':['过去式 drank','过去分词 drunk'],
 'live':['本卡为动词 /lɪv/','形容词live常读 /laɪv/'], 'life':['复数 lives /laɪvz/'],
 'house':['本卡为名词 /haʊs/','动词house读 /haʊz/'], 'person':['常用复数 people','persons用于特定正式语境'],
 'child':['复数 children'], 'good':['比较级 better','最高级 best'],
 'use':['本卡为动词 /juːz/','名词use读 /juːs/'], 'begin':['过去式 began','过去分词 begun'],
 'breathe':['动词 /briːð/','名词breath读 /breθ/'], 'diagnosis':['复数 diagnoses'],
 'hypothesis':['复数 hypotheses'], 'phenomenon':['复数 phenomena'],
 'frequent':['本卡为形容词，重音在首音节','动词frequent的重音不同'],
 'coordinate':['本卡为动词，词尾读 /neɪt/','名词和形容词的词尾常读 /nət/'],
 'legitimate':['本卡为形容词，词尾读 /mət/','动词legitimate的词尾读 /meɪt/'],
}
forms.update({
 'i':['第一人称单数主格，始终大写 I','宾格 me','形容词性物主代词 my','名词性物主代词 mine'],
 'be':['现在时 am / is / are','过去式 was / were','过去分词 been','现在分词 being'],
 'body':['复数 bodies'], 'tooth':['复数 teeth /tiːθ/'], 'foot':['复数 feet /fiːt/'],
 'smell':['过去式与过去分词 smelled 或 smelt'], 'injury':['复数 injuries'],
 'fish':['表示鱼的常用复数为 fish；fishes可指不同鱼种'], 'furniture':['不可数名词','一件家具 a piece of furniture'],
 'knowledge':['通常为不可数名词'], 'information':['不可数名词','一条信息 a piece of information'],
 'software':['不可数名词'], 'hardware':['不可数名词'], 'money':['通常为不可数名词'],
 'mouth':['本卡主读音为名词 /maʊθ/','动词 mouth 读 /maʊð/'],
 'subject':['本卡主读音为名词 /ˈsʌbdʒekt/','动词 subject 读 /səbˈdʒekt/'],
 'graduate':['本卡主读音为动词 /ˈɡrædʒueɪt/','名词 graduate 读 /ˈɡrædʒuət/'],
 'left':['本卡表示左边、左侧','left也可作leave的过去式与过去分词，需结合语境区分'],
 'route':['可读 /ruːt/ 或 /raʊt/；本卡音频使用 /ruːt/'],
 'buy':['过去式与过去分词 bought'], 'sell':['过去式与过去分词 sold'],
 'pay':['付钱义的过去式与过去分词 paid'], 'spend':['过去式与过去分词 spent'],
 'choose':['过去式 chose','过去分词 chosen'], 'poetry':['通常为不可数名词，单首诗用 poem'],
 'upload':['本卡主读音为动词 /ˌʌpˈloʊd/','名词的重音常在首音节'],
 'update':['本卡主读音为动词 /ʌpˈdeɪt/','名词update常读 /ˈʌpdeɪt/'],
 'download':['本卡主读音为名词 /ˈdaʊnloʊd/','动词的重音可因口音而异'],
 'mouse':['动物义复数 mice','鼠标义复数常用 mice，也可见 mouses'],
 'chat':['过去式与过去分词 chatted','现在分词 chatting'],
 'backup':['本卡为一个词的名词或形容词','动词短语写作 back up'],
})
forms.update({
 'excerpt':['本卡主读音为名词 /ˈeksɜːrpt/','动词 excerpt 表示摘录，重音常在第二音节'],
 'glossary':['复数 glossaries'], 'bibliography':['复数 bibliographies'],
 'articulate':['本卡主读音为动词 /ɑːrˈtɪkjəleɪt/','形容词 articulate 表示善于表达的，词尾常读 /lət/'],
 'elaborate':['本卡主读音为动词 /ɪˈlæbəreɪt/','形容词 elaborate 表示精心制作的或复杂的，词尾常读 /rət/'],
 'analogy':['复数 analogies'], 'subtle':['拼写中的 b 不发音'], 'discrepancy':['复数 discrepancies'],
 'referendum':['复数 referendums 或 referenda'], 'ratify':['过去式与过去分词 ratified'],
 'testify':['过去式与过去分词 testified'], 'sue':['过去式与过去分词 sued','现在分词 suing'],
 'convict':['本卡主读音为动词 /kənˈvɪkt/','名词 convict 指已被定罪的人，读 /ˈkɑːnvɪkt/'],
 'deter':['过去式与过去分词 deterred','现在分词 deterring'],
 'levy':['复数或第三人称单数 levies','过去式与过去分词 levied'], 'subsidy':['复数 subsidies'],
 'embargo':['复数 embargoes'],
 'merchandise':['作商品义时通常不可数','本卡名词词尾读 /z/，名词也可读 /s/'],
 'affiliate':['本卡主读音为名词 /əˈfɪliət/','动词 affiliate 表示使建立关联，词尾读 /eɪt/'],
 'monopoly':['复数 monopolies'], 'portfolio':['复数 portfolios'], 'inventory':['复数 inventories'],
 'depot':['本卡美音 /ˈdiːpoʊ/，末尾 t 不发音'],
 'allot':['过去式与过去分词 allotted','现在分词 allotting'],
 'refund':['本卡主读音为名词 /ˈriːfʌnd/','动词 refund 表示退款，常读 /rɪˈfʌnd/'],
 'warranty':['复数 warranties'], 'plateau':['复数 plateaus，也可写作 plateaux','过去式与过去分词 plateaued'],
 'tornado':['复数 tornadoes 或 tornados'],
 'overflow':['本卡主读音为动词 /ˌoʊvərˈfloʊ/','名词 overflow 的主重音常在首音节'],
 'vegetation':['通常为不可数名词'],
})
forms.update({
 'alloy':["本卡主读音为名词 /ˈælɔɪ/","动词 alloy 表示熔合成合金，常重读第二音节"],
 'artery':["复数 arteries"],
 'autobiography':["复数 autobiographies"],
 'clog':["过去式与过去分词 clogged","现在分词 clogging"],
 'compliment':["本卡为名词，表示称赞","形近词 complement 表示补充或补足"],
 'condolence':["表示慰问时常用复数 condolences"],
 'console':["本卡主读音为动词 /kənˈsoʊl/","名词 console 指控制台或游戏机等，读 /ˈkɑːnsoʊl/"],
 'debut':["本卡采用第二音节重读的美式读音","词尾 t 不发音"],
 'dub':["过去式与过去分词 dubbed","现在分词 dubbing"],
 'embed':["过去式与过去分词 embedded","现在分词 embedding"],
 'grease':["本卡用作名词，词尾读 /s/","动词 grease 表示给部件上油，词尾也可读 /z/"],
 'knob':["词首 k 不发音"],
 'lyric':["表示一首歌的歌词时通常用复数 lyrics"],
 'midwife':["复数 midwives"],
 'overhaul':["本卡采用动词读音，主重音在末音节","名词 overhaul 表示全面检修或改革，主重音常在首音节"],
 'plumber':["拼写中的 b 不发音"],
 'plumbing':["拼写中的 b 不发音"],
 'proofread':["本卡主读音为原形 /ˈpruːfriːd/","过去式与过去分词仍写作 proofread，读 /ˈpruːfred/"],
 'recur':["过去式与过去分词 recurred","现在分词 recurring"],
 'scrub':["过去式与过去分词 scrubbed","现在分词 scrubbing"],
 'spectator':["本卡采用第二音节重读的美式读音，也可重读首音节"],
 'trauma':["美式发音也可读 /ˈtrɑːmə/","复数 traumas 或 traumata"],
})
def plain_text(value):
    return isinstance(value, str) and bool(value) and value == value.strip() and value.isprintable()


def audio_overrides_are_valid(overrides):
    if not isinstance(overrides, dict) or overrides.keys() - {'synthesisText', 'audioPhonemes'}:
        return False
    if 'synthesisText' in overrides and not plain_text(overrides['synthesisText']):
        return False
    if 'audioPhonemes' in overrides:
        phones = overrides['audioPhonemes']
        return isinstance(phones, list) and bool(phones) and all(
            isinstance(phone, str) and len(phone) == 1 and phone.isprintable() for phone in phones
        )
    return True


def load_lexical_notes(directory):
    notes = {}
    for file in sorted(directory.glob('*.json')):
        entries = json.loads(file.read_text(encoding='utf-8'))
        if not isinstance(entries, dict):
            raise ValueError(f'{file}: expected an object keyed by lowercase spelling')
        for spelling, entry in entries.items():
            context = f'{file}: {spelling!r}'
            if not plain_text(spelling) or spelling != spelling.lower() or spelling in notes:
                raise ValueError(f'{context}: invalid or duplicate lowercase spelling')
            allowed = {'forms', 'variants', 'additionalSenses', 'usageNote', 'audioPhonemes', 'synthesisText', 'exampleAudio'}
            if not isinstance(entry, dict) or entry.keys() - allowed:
                raise ValueError(f'{context}: invalid annotation fields')
            form_notes = entry.get('forms', [])
            if not isinstance(form_notes, list) or not all(map(plain_text, form_notes)):
                raise ValueError(f'{context}: forms must be a list of nonempty strings')
            for name, required, optional in (
                ('variants', {'form', 'note'}, set()),
                ('additionalSenses', {'pos', 'meaning'}, {'ipa', 'note'}),
            ):
                items = entry.get(name, [])
                if not isinstance(items, list) or any(
                    not isinstance(item, dict) or required - item.keys() or item.keys() - required - optional
                    or not all(map(plain_text, item.values())) for item in items
                ):
                    raise ValueError(f'{context}: invalid {name}')
            if 'usageNote' in entry and not plain_text(entry['usageNote']):
                raise ValueError(f'{context}: usageNote must be a nonempty string')
            if not audio_overrides_are_valid({field: entry[field] for field in ('synthesisText', 'audioPhonemes') if field in entry}):
                raise ValueError(f'{context}: invalid word pronunciation overrides')
            example_audio = entry.get('exampleAudio', {})
            if not isinstance(example_audio, dict) or example_audio.keys() - {'1', '2'} or not all(
                map(audio_overrides_are_valid, example_audio.values())
            ):
                raise ValueError(f'{context}: invalid example pronunciation overrides')
            notes[spelling] = entry
    return notes


words=[]
topics=[]
scenes=[]
concepts=[]
taxonomy=json.loads((ROOT/'content/semantic.json').read_text(encoding='utf-8'))
seen=set()
pack=json.loads((ROOT/'content/pack.json').read_text(encoding='utf-8'))
version_key=lambda path:tuple(int(part) for part in re.findall(r'\d+',path.stem)[:3])
catalogs=[json.loads(p.read_text(encoding='utf-8')) for p in sorted((ROOT/'content/catalogs').glob('*.json'),key=version_key)]
origin_versions={}
audio_formats={}
for catalog in catalogs:
    for word_id in catalog['wordIds']:
        origin_versions.setdefault(word_id,'.'.join(catalog['version'].split('.')[:2]))
for batch_file in sorted((ROOT/'content/batches').glob('*.json'),key=version_key):
    batch=json.loads(batch_file.read_text(encoding='utf-8'))
    audio_format = batch.get('audioFormat', 'wav')
    if audio_format not in ('wav', 'ogg'):
        raise ValueError(f'{batch_file}: invalid audioFormat {audio_format!r}')
    for topic in batch['topics']:
        spellings = topic['words']
        if isinstance(spellings, str):
            spellings = spellings.split()
        if not isinstance(spellings, list) or not all(map(plain_text, spellings)):
            raise ValueError(f'{batch_file}: words must be a whitespace-separated string or a list of exact spellings')
        for word in spellings:
            word_id = 'dl-' + word.lower()
            origin_versions.setdefault(word_id, '.'.join(batch['version'].split('.')[:2]))
            audio_formats.setdefault(word_id, audio_format)
lexical_notes = load_lexical_notes(ROOT / 'content/lexical-notes')
with (ROOT/'content/scope/ecdict-words.tsv').open(encoding='utf-8',newline='') as source:
    candidate_tags={row['word']:set(row['tags'].split()) for row in csv.DictReader(source,delimiter='\t')}
scope=load_scope(ROOT)
for topic in taxonomy:
    topic_id,label,subtitle=topic['id'],topic['label'],topic['subtitle']
    lines=(ROOT/'content/editorial'/f'{topic_id}.tsv').read_text(encoding='utf-8').splitlines()
    topic_words=[]
    parsed={}
    for line in lines:
        if not line.strip(): continue
        parts=line.split('|')
        assert len(parts)==9,(topic_id,line)
        word,ipa,pos,meaning,level,family,phrases,example1,example2=parts
        assert family in roots,(word,family)
        def bilingual(item):
            en,zh=item.split('::',1)
            return {'en':en,'zh':zh}
        stem=word.lower()
        word_id='dl-'+stem
        assert stem not in seen,(word,'duplicate word')
        seen.add(stem)
        assert word_id in origin_versions,(word,'missing editorial batch provenance')
        source_version=origin_versions[word_id]
        level=scope['entries'].get(stem,{}).get('level','扩展')
        audio_format = audio_formats.get(word_id, 'wav')
        annotations = lexical_notes.get(stem, {})
        form_notes = list(forms.get(stem, []))
        for note in annotations.get('forms', []):
            if note not in form_notes:
                form_notes.append(note)
        item={'id':word_id,'word':word,'ipa':ipa,'pos':pos,'meaning':meaning,'level':level,'topic':topic_id,'family':family,
              'phrases':[bilingual(x) for x in phrases.split(';')],
              'examples':[{**bilingual(example), 'audio':asset_path(word, audio_format, number)}
                          for number, example in enumerate((example1, example2), start=1)],
              'forms':form_notes,'audio':asset_path(word, audio_format), 'source':'daily-lexicon-editorial-'+source_version, 'reviewStatus':'editorial-draft'}
        for field in ('variants', 'additionalSenses', 'usageNote', 'synthesisText', 'audioPhonemes'):
            if annotations.get(field):
                item[field] = annotations[field]
        for number, overrides in annotations.get('exampleAudio', {}).items():
            item['examples'][int(number)-1].update(overrides)
        for line in item['examples']:
            targets = matched_forms(item, line['en'])
            if targets and {target.lower() for target in targets} != {stem}:
                line['targets'] = targets
        parsed[word]=item
    assigned=set()
    for scene in topic['scenes']:
        scene_words=[]
        for concept in scene['concepts']:
            ids=[]
            for word in concept['words']:
                assert word in parsed and word not in assigned,(word,'invalid semantic position')
                assigned.add(word)
                item=parsed[word]
                item.update({'scene':scene['id'],'concept':concept['id']})
                words.append(item)
                ids.append(item['id'])
            concepts.append({'id':concept['id'],'label':concept['label'],'topic':topic_id,'scene':scene['id'],'words':ids})
            scene_words.extend(ids)
        scenes.append({'id':scene['id'],'label':scene['label'],'topic':topic_id,'concepts':[c['id'] for c in scene['concepts']],'words':scene_words})
        topic_words.extend(scene_words)
    assert assigned==set(parsed),(topic_id,'unclassified words')
    assert len(topic_words)>0,(topic_id,'empty topic')
    topics.append({'id':topic_id,'label':label,'subtitle':subtitle,'description':subtitle,'column':label,'scenes':[s['id'] for s in topic['scenes']],'words':topic_words})
assert len(words)==pack['expectedWords']
assert len({w['id'] for w in words})==len(words)
if unassigned_notes := lexical_notes.keys() - seen:
    raise ValueError(f'Lexical notes have no card: {", ".join(sorted(unassigned_notes))}')
for catalog in catalogs:
    assert set(catalog['wordIds'])<=set(w['id'] for w in words),'existing word IDs must be preserved'
    if catalog['version']==pack['catalogVersion']:
        assert {w['id'] for w in words}==set(catalog['wordIds']),'changed word set requires a new course range version'
families=[]
for key,(label,meaning,kind,note) in roots.items():
    members=[w['id'] for w in words if w['family']==key]
    if members:
        families.append({'id':key,'label':label,'meaning':meaning,'kind':kind,'note':note,'words':members,'reference':'https://en.wiktionary.org/wiki/'+next(w['word'] for w in words if w['family']==key)})
families.sort(key=lambda r:({'root':0,'family':1,'independent':2}[r['kind']],-len(r['words']),r['id']))
content={**{k:pack[k] for k in ('version','catalogVersion','id','title','license','channel','scopeId')},'words':words,'topics':topics,'scenes':scenes,'concepts':concepts,'families':families,'notice':pack['notice']}
content['hash']=hashlib.sha256(json.dumps(content,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
target=ROOT/'src/data'
target.mkdir(parents=True,exist_ok=True)
(target/'content.json').write_text(json.dumps(content,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
print('Built',len(words),'words,',len(topics),'topics,',len(families),'families.')
