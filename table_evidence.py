"""Conservative column-unit recovery for pipe-delimited rows from reader.py.

Only restore explicitly labelled mass per bag and percentage columns. The
caller keeps the original row as evidence and records the header references.
No number is synthesized for an empty or merged data cell.
"""
import re
import unicodedata

_LEFT, _UP = '〈同左格〉', '〈同上格〉'
_EMPTY = {'', '〈空格〉', '〈缺列〉', _LEFT, _UP}
_NUM = r'[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
_VALUE = re.compile(rf'({_NUM})\s*(?:[a-hA-H]{{1,3}})?\s*'
                    rf'(?:±\s*({_NUM})\s*(?:[a-hA-H]{{1,3}})?)?')
_TABLE = re.compile(r'(?:^|/\s*)(?:table\s*[\w.-]+|表\s*[\w.-]+)\s*$', re.I)
_MASS = re.compile(r'(kg|mg|g)\s*(?:/\s*bag|[·⋅ ]\s*bag\s*\^?\s*-\s*1)', re.I)


def _norm(s):
    return unicodedata.normalize('NFKC', s).replace('−', '-').strip()


def _unit(cell):
    # A unit must occupy an entire label or its final bracketed suffix.
    s = _norm(cell)
    suffix = re.fullmatch(r'[^()\[\]%]*\(([^()]*)\)', s) or re.fullmatch(
        r'[^()\[\]%]*\[([^\[\]]*)\]', s)
    unit = suffix[1].strip() if suffix else s
    if unit == '%':
        return '%'
    match = _MASS.fullmatch(unit)
    if match:
        return match[1].lower()
    return None


def _fields(row):
    return [x.strip() for x in row['text'].split('|')]


def _datum(cell):
    # Normalize typographic signs after recognizing letter superscripts.
    # Never treat a trailing unit (e.g. g) as a significance code.
    s = cell.replace('−', '-')
    if re.search(r'[gG]\s*$', s):
        return None
    return _VALUE.fullmatch(s)


def _is_data(cells):
    return any(_datum(c) for c in cells[1:] if c not in _EMPTY)


def _expand_header(cells):
    expanded = []
    for cell in cells:
        if cell == _LEFT:
            if not expanded or expanded[-1] in _EMPTY:
                return None
            cell = expanded[-1]
        expanded.append(cell)
    return expanded


def table_facts(rows, ref):
    """Return (additional unit-bearing strings, source header locators)."""
    paper, index = ref.split('.')
    records = rows[paper]
    pos = int(index) - 1
    if not 0 <= pos < len(records):
        return '', []
    row = records[pos]
    section = row.get('section') or ''
    values = _fields(row)
    if not _TABLE.search(section) or len(values) < 2 or not _is_data(values):
        return '', []

    # Search the adjacent same-width block only. A newly encountered title,
    # caption, subsection or ambiguous header breaks inheritance.
    headers = []
    for j in range(pos - 1, -1, -1):
        above = records[j]
        if above.get('section') != section or above.get('page') != row.get('page'):
            break
        cells = _fields(above)
        if len(cells) != len(values):
            break
        if _is_data(cells):
            if headers:
                break
            continue
        if not any(_unit(c) for c in cells):
            # Child labels must refer back to a parent or be part of a
            # directly adjacent spanning group, not an unrelated category.
            if _UP not in cells:
                break
        expanded = _expand_header(cells)
        if not expanded:
            return '', []
        headers.append((f'{paper}.{j+1}', expanded))
        if _UP not in cells:
            break
    if not headers or _UP in headers[-1][1]:
        return '', []

    facts = []
    for col, raw in enumerate(values[1:], 1):
        match = _datum(raw)
        if not match:
            continue
        units = set()
        for _, header in headers:
            cell = header[col]
            if cell in {'', '〈缺列〉', '〈空格〉'}:
                break
            unit = _unit(cell)
            if unit:
                units.add(unit)
            elif re.search(r'[%()/\[\]]', cell):
                break
        else:
            if len(units) == 1:
                pair = ' ± '.join(v.replace(',', '') for v in match.groups() if v)
                facts.append(pair + ' ' + units.pop())
    return ' '.join(facts), [r for r, _ in reversed(headers)] if facts else []
