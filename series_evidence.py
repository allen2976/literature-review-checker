"""Recover a trailing per-bag unit in explicitly aligned treatment lists."""
from decimal import Decimal
import re
import unicodedata

_CODE = r'[A-Z]{1,2}\d{1,2}'
_N = r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
_RAW = rf'{_N}\s*±\s*{_N}'
_SEP = r'(?:\s*,\s*|\s*,?\s+and\s+)'
_BAG = r'(?:g|kg|mg)\s*(?:/\s*bag|[·⋅ ]\s*bag\s*\^?\s*-\s*1)'
_START = re.compile(rf'\bfor\s+({_CODE}(?:{_SEP}{_CODE}){{1,19}})\s+(?:were|are)\s+')
_SERIES = re.compile(rf'({_RAW}(?:{_SEP}{_RAW}){{1,19}})\s*({_BAG})'
                     r'\s*,?\s+respectively(?=[.,;:]|$)')
_CONTROL = re.compile(rf'\bcontrol\s*\(\s*({_RAW})\s*({_BAG})\s*\)')
_ROLE = re.compile(rf'(?<![A-Za-z0-9])(?:{_CODE}|CK|control|对照)(?![A-Za-z0-9])')
_QUANTITY = re.compile(rf'({_RAW})\s*(kg|mg|g)\s*/\s*(袋|bag)(?![A-Za-z0-9/])')
_FLUSH = {'first':'一','second':'二','third':'三','fourth':'四'}


def _norm(s):
    return ' '.join(unicodedata.normalize('NFKC', s).replace('−','-').split())


def _values(pair):
    return tuple(Decimal(n.strip().replace(',', '')) for n in pair.split('±'))


def _unit(bag):
    return re.match(r'[km]?g', bag)[0]


def aligned_context(quote, text):
    """Supply original pairs for the named groups only, never arbitrary neighbors.

    Unknown syntax contributes nothing. In recognized series require a direct
    group label for each original observation; check_units handles conversions.
    """
    if '±' not in quote or 'bag' not in quote or '|' in quote:
        return ''
    q = _norm(quote)
    starts = list(_START.finditer(q))
    if not starts:
        return ''
    start = starts[0]
    seq = _SERIES.match(q, start.end())
    if not seq:
        return ''
    groups = re.findall(_CODE, start[1])
    pairs = re.findall(_RAW, seq[1])
    if len(starts)!=1 or len(set(groups))!=len(groups) or len(groups)!=len(pairs):
        raise ValueError('ambiguous treatment list')
    unit = _unit(seq[2])
    binding = {g:(_values(p),unit) for g,p in zip(groups,pairs)}
    control = list(_CONTROL.finditer(q))
    if len(control)==1:
        binding['对照'] = (_values(control[0][1]), _unit(control[0][2]))
    claim = _norm(text)
    if '±' not in claim:
        return ''
    if re.search(r'fresh weights?',q,re.I) and re.search(
            r'干重|干质量|总量|总产量|累计|干物质|生物学效率|dry weight|total yield',claim,re.I):
        raise ValueError('fresh-weight endpoint changed')
    if re.search(r'(?:每|/)(?:尾|只|株|个|头|盆|颗|片)',claim):
        raise ValueError('per bag basis changed')
    measures = list(_QUANTITY.finditer(claim))
    if len(measures)!=claim.count('±'):
        raise ValueError('preserve each pair and its per-bag unit')
    labels = re.findall(r'\b(first|second|third|fourth) flush\b', q)
    for label in re.findall(r'第?([一二三四五六七八九十\d]+)潮', claim):
        if len(labels)!=1 or label not in (_FLUSH[labels[0]],str(list(_FLUSH).index(labels[0])+1)):
            raise ValueError('flush mismatch')
    previous = 0
    allowed = []
    for m in measures:
        before = claim[previous:m.start()]
        previous = m.end()
        roles = _ROLE.findall(before)
        if re.search(r'[。;；!?！？]',before[before.rfind(roles[-1]):] if roles else before):
            raise ValueError('group and observation separated by sentence boundary')
        if not roles and allowed and re.fullmatch(r'[\s,，(（=]*(?:即|折合|换算为|相当于|等于|为)?\s*',before):
            # The regular conversion guard will check both values and units.
            if m[2] == allowed[-1][1]:
                raise ValueError('repeated unlabelled observation')
            continue
        if len(roles)!=1:
            raise ValueError('one named group per observation required')
        role = '对照' if roles[0] in ('control','CK') else roles[0]
        observed = _values(m[1]),m[2]
        if binding.get(role)!=observed:
            raise ValueError('treatment, value or uncertainty mismatch')
        allowed.append(observed)
    return ' '.join(f'{n} ± {e} {u}' for (n,e),u in allowed)
