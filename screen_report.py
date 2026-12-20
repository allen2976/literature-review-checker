"""Build an offline, row-level screening trail from one research workspace."""
import hashlib
import html
import json
import re
from collections import defaultdict
from pathlib import Path


def _cell(value):
    # Keep titles and reasons as data even in a Markdown table.
    s = html.escape(' '.join(str(value).split()), quote=False)
    return re.sub(r'[\\|\[\]_*~\x60]', lambda m: f'&#{ord(m[0])};', s)


def _available(meta):
    return ('missing' not in meta and bool(meta.get('file'))
            and type(meta.get('segments')) is int and meta['segments'] > 0)


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate screening field: ' + key)
        out[key] = value
    return out


def _history(base, ids):
    path = base / 'runs.jsonl'
    if not path.exists():
        return False, '未通过初选核查，缺少命令日志，仅展示当前文件。'
    entries = [json.loads(line, object_pairs_hook=_unique)
               for line in path.read_bytes().splitlines() if line.strip()]
    commands = []
    for item in entries:
        argv = item.get('cmd')
        if not isinstance(argv, list) or len(argv) < 2 or type(item.get('exit')) is not int:
            raise ValueError('invalid screening log')
        if item['exit'] == 0:
            commands.append(argv[1:])
    if entries and all(e['cmd'][1]=='seal' for e in entries):
        return False, '未通过初选核查，仅有终稿命令记录，无法核实历史初选。'
    picks = [c[1:] for c in commands if c[0] == 'pick']
    if picks != [ids]:
        raise ValueError('题名初选记录缺失、重复或与首次成功命令不符，不能核准筛选流程')
    stages = [c[0] for c in commands if c[0] in ('find','pick','open','read','seal')]
    if stages[:2] != ['find','pick'] or stages.count('find') != 1 or stages.count('open') > 1:
        raise ValueError('检索、题名初选或复筛顺序异常')
    if 'open' not in stages:
        # Resuming an interrupted open may finish downloads under a resume command.
        if not any(c[0]=='resume' for c in commands[commands.index(['pick',*ids])+1:]):
            raise ValueError('缺少复筛记录')
    elif stages[2] != 'open':
        raise ValueError('复筛晚于全文阅读')
    return True, '日志中仅一次成功初选，编号与初选文件一致。'


def _totals(study):
    routes = study.get('routes', [])
    queries = study['queries']
    total = added = 0
    verified = bool(routes)
    for i, (query, outcome) in enumerate(queries):
        if type(outcome) is not int:
            if i < len(routes) and ('added' in routes[i] or 'returned' in routes[i]):
                raise ValueError('失败检索不能计入新增')
            continue
        if outcome < 0:
            raise ValueError('invalid search count')
        total += outcome
        if i >= len(routes):
            if routes:
                raise ValueError('成功检索缺少新增记录')
            continue
        route = routes[i]
        count = route.get('added')
        if (route.get('query') != query or route.get('returned', outcome) != outcome
                or type(count) is not int or not 0 <= count <= outcome):
            raise ValueError('检索明细与返回数不符')
        added += count
    size = len(study['records'])
    if total < size or (verified and added != size) or len(routes)>len(queries):
        raise ValueError('检索新增总数与候选数不符')
    if not verified:
        return '缺少逐式新增日志，检索阶段数量无法完整核实。'
    return f'成功检索式返回 {total} 条，合并时未新增 {total-size} 条，形成 {size} 条候选。'


def write_screen_report(directory='.'):
    """Read study/initial/screen/full.json and return the path to 筛选.md."""
    base = Path(directory)
    raw = (base / 'study.json').read_bytes()
    study = json.loads(raw, object_pairs_hook=_unique)
    initial, screen, full = [json.loads((base / (n + '.json')).read_bytes(),object_pairs_hook=_unique)
                             for n in ('initial', 'screen', 'full')]
    if initial['sha'] != hashlib.sha256(raw).hexdigest():
        raise ValueError('study changed after initial screening')
    records = study['records']
    if not all(re.fullmatch(r'R[1-9]\d*', key) for key in records):
        raise ValueError('invalid screening identifiers')
    picks = set(initial['ids'])
    if not picks or len(picks) != len(initial['ids']) or not picks <= records.keys():
        raise ValueError('invalid initial selection')
    if not records or set(records) != set(screen) or not all(
        isinstance(v, list) and len(v) == 2 and v[0] in ('I', 'E', 'U')
        and isinstance(v[1], str) and v[1].strip() for v in screen.values()
    ):
        raise ValueError('incomplete decisions or reasons')
    inc, exc, unsure = [{k for k, v in screen.items() if v[0] == label}
                        for label in ('I', 'E', 'U')]
    if not full.keys() <= inc:
        raise ValueError('full text outside inclusion list')
    verified, history = _history(base, initial['ids'])
    total = _totals(study)
    if verified and set(full)!=inc:
        raise ValueError('正式纳入篇目缺少全文获取或失败记录')
    for key, meta in full.items():
        if 'missing' in meta:
            if (not isinstance(meta['missing'],str) or not meta['missing'].strip()
                    or any(i in meta for i in ('file','segments','textsha'))):
                raise ValueError('全文缺失原因不明或记录冲突 ' + key)
        elif not _available(meta) or meta.get('file') not in (key+'.xml',key+'.pdf'):
            raise ValueError('全文解析记录不完整 ' + key)
        elif verified and not meta.get('textsha'):
            raise ValueError('全文缺少解析文本摘要 ' + key)
        elif meta.get('textsha'):
            path = base / (key + '.json')
            if not path.exists() and (base/'runs.jsonl').exists():
                raise ValueError('全文文件缺失 ' + key)
            if path.exists():
                blob = path.read_bytes()
                if hashlib.sha256(blob).hexdigest()!=meta['textsha'] or len(json.loads(blob))!=meta['segments']:
                    raise ValueError('全文段数或内容不符 ' + key)

    def names(group):
        return '、'.join(_cell(k) for k in records if k in group) or '无'

    available = {k for k in inc if _available(full.get(k, {}))}
    missing = inc - available
    all_ids = set(records)
    if (len(inc)+len(exc)+len(unsure)!=len(records) or
            len(picks & inc)+len(inc-picks)!=len(inc) or
            len(available)+len(missing)!=len(inc)):
        raise ValueError('筛选流转计数不符')
    lines = ['# 文献筛选记录', '', '研究问题为' + _cell(study['question']), '',
             f'去重并过滤缺摘要记录后，候选 {len(records)} 篇，题名初选 {len(picks)} 篇。'
             f'摘要复筛纳入 {len(inc)} 篇，排除 {len(exc)} 篇，待定 {len(unsure)} 篇。',
             f'纳入文献中，已获取并解析全文 {len(available)} 篇，缺少全文 {len(inc - available)} 篇。',
             '', '## 从检索到全文', '', total, history, '',
             '|阶段|进入|去向及数量|', '|---|---:|---|',
             f'|题名初选|{len(records)}|入选 {len(picks)}，未选 {len(all_ids-picks)}，全部进入摘要复筛|',
             f'|摘要复筛|{len(records)}|纳入 {len(inc)}，排除 {len(exc)}，待定 {len(unsure)}|',
             f'|纳入来源|{len(inc)}|初选保留 {len(picks & inc)}，复筛补回 {len(inc-picks)}|',
             f'|全文获取|{len(inc)}|已解析 {len(available)}，缺少全文 {len(missing)}|',
             '', '统计从检索程序返回的记录开始。未新增可能包括重复记录或无摘要记录，'
             '不能推算数据库总命中数。初选未选不算排除。缺少全文单列，不转作摘要排除。',
             '', '## 复筛后名单的变化', '',
             '|变化|篇数|记录编号|', '|---|---:|---|']
    for label, group in [('初选保留', picks & inc), ('初选漏选后补回', inc - picks),
                         ('初选后被排除（挤出）', picks & exc),
                         ('初选后待定', picks & unsure), ('全部待定', unsure),
                         ('纳入后缺少全文', inc - available)]:
        lines.append(f'|{label}|{len(group)}|{names(group)}|')
    lines += ['', '补回和挤出仅表示两次名单的差异。判断是否漏掉合格文献仍需独立复核。'
              '待定单列，未计入排除。全文获取情况来自下载和解析记录，不能证明已逐段阅读。',
              '', '## 排除、待定与全文缺失的原因', '',
              '|去向|原始理由|篇数|编号|','|---|---|---:|---|']
    for label, group in [('摘要排除',exc),('待定',unsure),('缺少全文',missing)]:
        reasons = defaultdict(set)
        for key in records:
            if key in group:
                reason = (full.get(key,{}).get('missing','未见有效获取记录')
                          if label=='缺少全文' else screen[key][1])
                reasons[reason.strip()].add(key)
        if sum(map(len,reasons.values())) != len(group):
            raise ValueError('筛选理由数不符')
        for reason, ids in reasons.items():
            lines.append(f'|{label}|{_cell(reason)}|{len(ids)}|{names(ids)}|')
        lines.append(f'|{label}合计|同一记录只计一次|{len(group)}|{names(group)}|')
    lines += ['', '## 检索明细', '', '|检索式|返回篇数或失败信息|新增候选|',
              '|---|---|---:|']
    routes = study.get('routes', [])
    for i, (query, outcome) in enumerate(study['queries']):
        route = routes[i] if i < len(routes) else {}
        added = route.get('added', '未记录') if route.get('query') == query else '未记录'
        status = str(outcome) if type(outcome) is int else '失败，' + _cell(outcome)
        lines.append(f'|{_cell(query)}|{status}|{_cell(added)}|')
    lines += ['', '## 每篇文献的去向', '',
              '|编号|题名与标识|题名初选|摘要复筛|理由|全文获取情况|',
              '|---|---|---|---|---|---|']
    labels = {'I': '纳入', 'E': '排除', 'U': '待定'}
    for k, record in records.items():
        decision, reason = screen[k]
        meta = full.get(k, {})
        if k not in inc:
            status = '未申请'
        elif k in available:
            status = f"已解析 {meta['file']}，{meta['segments']} 段"
        else:
            status = '缺少全文，' + (meta.get('missing') or '未见有效获取记录')
        row = (k, record['title'] + ' · ' + record['id'], '入选' if k in picks else '未选',
               labels[decision], reason, status)
        lines.append('|' + '|'.join(map(_cell, row)) + '|')
    lines += ['', '本表借鉴 slr-prisma 的逐条筛选记录方式，仅描述本次检索范围与去向，不作 PRISMA 合规声明。']
    output = base / '筛选.md'
    output.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return output
