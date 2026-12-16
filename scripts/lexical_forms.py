"""Approved surface forms, shared by the audit and the reader's inline marks."""
from functools import lru_cache
from unicodedata import normalize
import re

PUNCT = str.maketrans({"’": "'", "‐": "-", "‑": "-"})
# Only the value of a named inflection may supply a new spelling. Never tokenise
# free-form explanations or phonetic transcriptions as English words.
FORM_FIELD = re.compile(
    r'^(?:过去式(?:[和与及]过去分词)?|过去分词|现在时|现在分词|所有格|第三人称(?:单数)?|复数|比较级|最高级|宾格|(?:形容词性|名词性)物主代词)'
    r'(?:是|为)?[ ：:]*([a-z]+(?:(?:\s*(?:或|、)\s*|\s+/\s+)[a-z]+)*)(?=$|[ /，。、（(])', re.I)


def normalized_spelling(text):
    return normalize("NFC", text).casefold().translate(PUNCT)


def surface_forms(card):
    base = normalized_spelling(card["word"])
    forms = {base}
    pos = set(re.findall(r'[a-z]+\.',card.get('pos','')))
    if re.fullmatch(r"[a-z]+", base) and pos & {'n.', 'v.'}:
        consonant_y = re.search('[^aeiou]y$', base)
        if consonant_y:
            forms.add(base[:-1] + 'ies')
        elif re.search(r'(?:s|x|z|sh|ch)$', base) or base in ('do','go','hero','tomato','potato'):
            forms.add(base + 'es')
        else:
            forms.add(base + 's')
        if 'v.' in pos:
            forms.add(base[:-1]+'ied' if consonant_y else base+('d' if base.endswith('e') else 'ed'))
            if base.endswith('ie'):
                forms.add(base[:-2]+'ying')
            else:
                stem = base[:-1] if base.endswith('e') and not base.endswith(('ee','ye','oe')) else base
                forms.add(stem+'ing')
            if re.search(r"[^aeiou][aeiou][bdgmnprt]$",base):
                forms.update(base+base[-1]+suffix for suffix in ('ed','ing'))
    for note in card.get('forms',[]):
        match=FORM_FIELD.match(note)
        if match:
            forms.update(re.split(r'[^a-z]+', normalized_spelling(match[1])))
    forms.update(normalized_spelling(v['form']) for v in card.get('variants',[]))
    return forms


@lru_cache(maxsize=10000)
def word_pattern(forms):
    return re.compile(r'(?<!\w)(?:'+'|'.join(map(re.escape,forms))+r')(?!\w)',re.I)


def matched_forms(card, text):
    text=normalize("NFC", text)
    pattern=word_pattern(tuple(sorted(surface_forms(card),key=lambda x:(-len(x),x))))
    return list(dict.fromkeys(text[m.start():m.end()] for m in pattern.finditer(text.translate(PUNCT))))


def mentions_card_word(card, text):
    return bool(matched_forms(card,text))


def usage_issues(en, zh):
    issues=[]
    if re.search(r'[、，。；：？！\u4e00-\u9fff]|\bn- t\b|n- t\b|\b[12] \d{3}\b|\b2-20\d\d\b',en):
        issues.append('damaged-english')
    if re.search(r'\d(?:含|及之间|、\d美元)',zh):
        issues.append('damaged-number')
    # Conservative patterns for common article errors. Exclude letter names,
    # initialisms, proper nouns and words with ambiguous initial sounds.
    for article,word in re.findall(r'\b([aA]n?) ([a-z]{2,})\b',en):
        if word in ('and','or','one','once','euro','european','ewe','herb','union','unit','unique','university','uniform','united','usual','user','useful','used','use'):
            continue
        if (article.lower()=='a' and word.startswith(('a','e','i','o','ugly','umbrella','hour','honest','honor'))) or (
                article.lower()=='an' and word[0] in 'bcdfgjklpqrtvwzy'):
            issues.append('article')
    return sorted(set(issues))
