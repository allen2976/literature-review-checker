"""Offline Markdown index. Matching text verifies provenance, not entailment."""
import html
import re


def _need(condition, why):
    if not condition:
        raise ValueError(why)


def _plain(text):
    _need(isinstance(text, str) and text.strip(), 'empty index text')
    return ' '.join(text.split())


def _cell(text):
    # No Markdown or HTML supplied by an article may become active.
    return re.sub(r'[\\|\[\]_*~\x60]', lambda m: f'&#{ord(m[0])};',
                  html.escape(_plain(text), quote=False))


def _source(record):
    ident = _plain(record.get('id'))
    if re.fullmatch(r'PMC[0-9]+', ident):
        url = 'https://europepmc.org/articles/' + ident
    elif re.fullmatch(r'arXiv:(?:\d{4}\.\d{4,5}|[A-Za-z.-]+/\d{7})(?:v\d+)?', ident):
        url = 'https://arxiv.org/abs/' + ident[6:]
    else:
        raise ValueError('unsupported paper identifier')
    _need(record.get('url') == url, 'paper link and identifier disagree')
    return f"[{_cell(ident)}]({url}) · {_cell(record.get('title'))}"


def _row(rows, ref):
    _need(isinstance(ref, str) and re.fullmatch(r'R[1-9]\d*\.[1-9]\d*', ref),
          'invalid paragraph locator')
    key, n = ref.split('.')
    i = int(n) - 1
    _need(key in rows and 0 <= i < len(rows[key]), 'unknown paragraph '+ref)
    r = rows[key][i]
    _need(isinstance(r, dict) and isinstance(r.get('text'), str) and r['text'].strip(),
          'empty paragraph '+ref)
    _need(not re.search('abstract|摘要|references|bibliography|参考文献',
                        r.get('section') or '', re.I), 'non-body locator '+ref)
    return key, i, r


def _table(records, i, key):
    """Collect context, never infer measurement units from neighbouring data."""
    row = records[i]
    name = row.get('section') or ''
    if not re.search(r'(?:^|/)\s*(?:Table|表)\s*[\w.-]+\s*$', name, re.I):
        return [], []
    def fields(j):
        return [s.strip() for s in records[j]['text'].split('|')]
    def same(j):
        r = records[j]
        return r.get('section') == name and r.get('page') == row.get('page')
    def ref(j):
        return f'{key}.{j+1}'
    cols = fields(i)
    if len(cols) < 2:
        return [], []
    start = i
    while start and same(start-1) and len(fields(start-1)) == len(cols):
        start -= 1
    if start == i:
        return [], []
    header, aux = [], []
    if start and same(start-1) and '|' not in records[start-1]['text']:
        aux.append(('表题', ref(start-1)))
    for j in range(start, i):
        cells = fields(j)
        if all(c in {'〈缺列〉','〈空格〉','〈同左格〉',''} for c in cells[1:]):
            break
        if any(re.match(r'^[<>≤≥+−-]?\s*\d', c) for c in cells[1:]):
            break
        if j > start and '〈同左格〉' not in fields(j-1) and '〈同上格〉' not in cells:
            break
        header.append(ref(j))
    for c, value in enumerate(cols):
        if value != '〈同上格〉':
            continue
        for j in range(i-1, start-1, -1):
            above = fields(j)[c]
            if above == '〈同上格〉':
                continue
            if above not in {'〈缺列〉','〈空格〉','〈同左格〉',''} and ref(j) not in header:
                aux.append(('合并单元格来源', ref(j)))
            break
    return header, aux


_TOKEN = re.compile(r'[a-zA-Z]{3,}[A-Za-z0-9-]*|\d+(?:\.\d+)?')


def _excerpt(quote, claim, size=220):
    """Select a contiguous extract, prioritizing matching numbers and names."""
    if len(quote) <= size:
        return quote
    terms = {s.casefold() for s in _TOKEN.findall(claim)}
    hits = [(m.start(),m.end(),m[0].casefold()) for m in _TOKEN.finditer(quote)
            if m[0].casefold() in terms]
    best = (0, 0)
    counts = {}
    left = score = start = 0
    for right, (_, end, term) in enumerate(hits):
        counts[term] = counts.get(term, 0) + 1
        if counts[term] == 1:
            score += 3 if term[0].isdigit() else 1
        while left < right and end - hits[left][0] > size-24:
            old = hits[left][2]
            counts[old] -= 1
            if not counts[old]:
                score -= 3 if old[0].isdigit() else 1
            left += 1
        rank = (score, hits[left][0]-end)
        if rank > best:
            best = rank
            start = max(0, min((hits[left][0]+end-size)//2, len(quote)-size))
    stop = start + size
    if start and not quote[start-1].isspace():
        space = quote.find(' ',start,start+12)
        if space != -1:
            start = space+1
    if stop < len(quote) and not quote[stop].isspace():
        space = quote.rfind(' ',stop-12,stop)
        if space != -1:
            stop = space
    return ('…' if start else '') + quote[start:stop].strip() + ('…' if stop<len(quote) else '')


def build(records, rows, evidence, synthesis):
    """Return an index for research.validate output and 1-based synthesis links."""
    _need(isinstance(records,dict) and isinstance(rows,dict),'missing records')
    _need(isinstance(evidence,(list,tuple)) and evidence,'missing claims')
    _need(isinstance(synthesis,(list,tuple)) and synthesis,'missing synthesis')
    papers, locators, contexts, excerpts = {}, {}, {}, {}
    facts, decisions = [], []
    for n, item in enumerate(evidence,1):
        _need(isinstance(item,dict),'invalid evidence')
        ref = item.get('ref')
        k, pos, r = _row(rows,ref)
        _need(item.get('source') == k and k in records,'source mismatch '+ref)
        _need(item.get('page') == r.get('page') and item.get('section') == r.get('section'),
              'location mismatch '+ref)
        quote, text = _plain(item.get('quote')), _plain(item.get('text'))
        _need(len(quote) >= 12 and quote in _plain(r['text']),'quote mismatch '+ref)
        if k not in papers:
            papers[k] = _source(records[k])
        if ref not in locators:
            header, aux = _table(rows[k],pos,k)
            contexts[ref] = [header]
            caption=[loc for role,loc in aux if role=='表题']
            if caption and header and re.search(r'%\s*[,;(]?\s*w/w\b',_row(rows,caption[0])[2]['text'],re.I):
                contexts[ref].append(caption+header)
            links = []
            for role, locator in [('表头',h) for h in header] + aux:
                _, _, original = _row(rows,locator)
                if locator not in excerpts:
                    excerpts[locator] = (role, _plain(original['text']))
                if locator not in links:
                    links.append(locator)
            locators[ref] = (r.get('section') or '正文', r.get('page'), links, {})
        supplied = item.get('headers',[])
        _need(isinstance(supplied,list) and (not supplied or supplied in contexts[ref]),
              'table header mismatch '+ref)
        short = _excerpt(quote,text)
        snippets = locators[ref][3]
        snippets.setdefault(short,[]).append(n)
        facts.append(f'|{n}|{_cell(text)}|{ref}|')
    for i, pair in enumerate(synthesis,1):
        _need(isinstance(pair,(tuple,list)) and len(pair)==2,'invalid synthesis')
        text, ids = pair
        _need(isinstance(ids,(tuple,list)) and ids and
              all(type(n) is int and 1<=n<=len(facts) for n in ids),
              'invalid evidence number in synthesis '+str(i))
        numbers = '、'.join(map(str,dict.fromkeys(ids)))
        decisions.append(f'|{i}|{_cell(text)}|{numbers}|')
    out = ['# 证据索引','',
           f'共 {len(papers)} 篇文献、{len(locators)} 个原文段落、{len(facts)} 条事实和 {len(decisions)} 条综合判断。',
           '按判断后的编号查阅事实，再按段号查找原文。短引中的省略号只表示截取，完整引句保存在 evidence.json。'
           '段号对应各篇解析文件中的顺序，从 1 开始。核对原句位置不能替代对结论的审阅。',
           '', '## 综合判断', '', '|序号|判断|事实编号|','|---|---|---|', *decisions,
           '', '## 逐条事实', '', '|编号|正文结论|原文段号|','|---|---|---|', *facts,
           '', '## 原文与出处']
    for key, paper in papers.items():
        out += ['',f'### {key} · {paper}','']
        for ref, (section, page, links, snippets) in locators.items():
            if ref.split('.')[0] != key:
                continue
            page_info = '' if page is None else f' · 第 {_cell(str(page))} 页'
            out += [f'**{ref}** · {_cell(section)}{page_info}']
            if links:
                out.append('关联表格位置为'+'、'.join(links)+'。')
            for short, ids in snippets.items():
                out += ['', '> 事实 '+'、'.join(map(str,ids))+'　'+_cell(short)]
            out.append('')
    if excerpts:
        out += ['## 表格上下文','','|段号|类型|原文|','|---|---|---|']
        for locator, (role,raw) in excerpts.items():
            out.append(f'|{locator}|{role}|{_cell(raw)}|')
    return '\n'.join(out).rstrip()+'\n'
