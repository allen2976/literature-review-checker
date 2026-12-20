"""Narrow overclaim checks. Evidence location is not semantic confirmation."""
import re
from evidence_map import _cell,_source,_row
from verdict import _MISSING

def guard(text,source):
    for clause in re.split('[，,。；;]',text):
        if re.search('不能|不可|无法|并非|不代表|不等于|不足以|尚不|不支持|未能|不能排除|有待|未证明|是否|仍需|不意味着',clause):
            continue
        if re.search('必然导致|证明.{0,10}导致|证实.{0,12}因果|存在因果关系',clause) and re.search(r'correlat|associat|observational|cross.sectional|相关性|相关关系|观察性',source,re.I):
            raise ValueError('相关性不能直接写成因果，请给出因果识别依据或缩小结论')
        if re.search('完全相同|毫无差异|完全等效|证明.{0,6}无效|没有任何效果',clause) and re.search(r'not significant|no significant|non.significant|p\s*>\s*0?\.05|未达显著|不显著|无显著',source,re.I):
            raise ValueError('未达显著不能证明完全相同或无效')
        if re.search('一定有效|所有场景均|适用所有|任何条件下都|在所有人群中均',clause):
            raise ValueError('请限定到原文实际测试的对象和条件')
    if _MISSING.search(text) and re.search('(?:因此|所以|故|证明|说明)(?:该|其)?.{0,10}(?:无效|没有效果|一定不存在|从未发生)',text):
        raise ValueError('缺报不能推导无效或不存在')

def panel(records,rows,evidence,synthesis,checks):
    out=['## 哪些结论还需要核实','段号对应附件中的论文解析文件。已定位只表示能查到引句，仍需核对原意。']
    for i,e in enumerate(evidence,1):
        guard(e['text'],e['quote'])
    for i,(text,ids) in enumerate(synthesis,1):
        facts=[evidence[j-1] for j in dict.fromkeys(ids)]
        guard(text,' '.join(e['quote']+' '+e['text'] for e in facts))
        refs=list(dict.fromkeys(e['ref'] for e in facts))
        label='证据有边界' if _MISSING.search(text) or re.search('不可比|不能直接|无法|尚需|不宜|有待|不足以',text) else ('跨论文推断' if len(set(e['source'] for e in facts))>1 else '单篇解读')
        out.append(f"- **{label}**　{_cell(text)}　见 {'、'.join(refs)}")
    for i,(label,reason) in enumerate(checks,1):
        refs=re.findall(r'\bR[1-9]\d*\.[1-9]\d*(?!\d)',reason,re.ASCII)
        for ref in refs:_row(rows,ref)
        if label=='U' or not refs:
            out.append(f"- **{'证据不足' if label=='U' else '缺正文段号，暂不采信'}**　第{i}项，详见下方逐条判断。")
    out.extend(['','|事实|原文位置|需要留意|','|---|---|---|'])
    for i,e in enumerate(evidence,1):
        key,_,r=_row(rows,e['ref'])
        _source(records[key])
        place=_cell(r.get('section') or '正文')
        if r.get('page'):place+=' 第'+_cell(str(r['page']))+'页'
        warn='核对表头、单位和脚注' if e.get('headers') or re.search('table|表',place,re.I) else '已定位，核对适用条件'
        if _MISSING.search(e['text']):warn='缺报，不据此排除'
        out.append(f"|{i}　{_cell(e['text'])}|[{e['ref']}]({records[key]['url']}) {place}|{warn}|")
    return '\n'.join(out)
