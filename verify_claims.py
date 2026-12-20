"""Local evidence audit for retrieved passages. No network, answer keys or external models."""
import json, re, sys, unicodedata
from decimal import Decimal
from pathlib import Path
from claim_review import guard
from verdict import _MISSING
from evidence_map import _cell

def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().replace('−','-').split())

def bound(s):
    return re.findall(r'(?<![a-z])p\s*([<>≤≥=])\s*(0?\.\d+)',norm(s))

def impossible(claim,quote):
    # Only compare the same named statistical test after review of its context.
    a,b=bound(claim),bound(quote)
    if len(a)!=1 or len(b)!=1 or a[0][0]!='=':return None
    x=Decimal(a[0][1]);y=Decimal(b[0][1]);op=b[0][0]
    if op=='=':return 'T' if x==y else 'F'
    return 'U' if {'<':x<y,'>':x>y,'≤':x<=y,'≥':x>=y}[op] else 'F'

def review(case,pred):
    pool={}
    for p in case['papers']:
        for k,v in p['sections'].items():
            if k in pool or not v.strip():raise ValueError('重复或空段号 '+k)
            pool[k]=(v,p)
    if not case['claims'] or len(case['claims'])!=len(pred):raise ValueError('待核句数不符')
    out=[]
    for i,(text,a) in enumerate(zip(case['claims'],pred),1):
        if not isinstance(a,list) or len(a)!=4:raise ValueError('每条填写判断、段号、关系、理由')
        label,ids,relation,why=a
        if label not in ('T','F','U') or relation not in ('同条件','条件不同','未报告','过度推断','证据冲突','未取到'):
            raise ValueError('未知判断或关系')
        refs=ids.split(',') if ids else []
        if any(x not in pool for x in refs) or not why.strip():raise ValueError('原段不存在或缺理由，第%d条'%i)
        if not refs and relation!='未取到':raise ValueError('缺检索范围或原段')
        quote=' '.join(pool[x][0] for x in refs)
        flags=[]
        if relation=='未取到':flags.append('原文未获取，不能推断缺报')
        if label!='U':
            if relation!='同条件':flags.append('没有同条件直接依据')
            if _MISSING.search(why):flags.append('理由涉及缺报，须明确其他直接依据')
            if label=='T':
                try:guard(text,quote)
                except ValueError as e:flags.append(str(e))
            result=impossible(text,quote)
            if result and label!=result:flags.append('精确概率和原文的区间或数值不符，请核对检验对象')
        if label=='U' and relation=='同条件':flags.append('说明缺口或冲突')
        out.append(dict(claim=text,proposed=label,label='?' if flags else label,
                        refs=refs,reason=why,issues=flags,relation=relation,
                        evidence=[dict(ref=x,url=pool[x][1]['url'],original=pool[x][0]) for x in refs]))
    from origin import attach
    return attach(case,out)

def render(data):
    lines=['# 文献综述助手｜逐句核查','判断范围仅限所列原文。段落匹配不保证语义正确。']
    for item in data:
        lines+=['','## '+_cell(item['id'])]
        for a in item['answers']:
            lines+=['','**'+{'T':'支持','F':'有直接反证','U':'证据不足','?':'未完成核查'}[a['label']]+'**　'+_cell(a['claim']),'',_cell(a['reason'])]
            if a['issues']:lines+=['待复查　'+'、'.join(a['issues'])]
            for e in a['evidence']:
                url=e['url']
                if not re.fullmatch(r'https://[a-zA-Z0-9./_?&=:%+-]+',url):url=''
                lines+=['',e['scope']+'　['+_cell(e['ref'])+']('+url+')　'+_cell(e['quote'])]
                if not e['matched']:lines+=['摘录按段落开头显示，语义须回查完整原段。']
    return '\n'.join(lines)
def run(cases,answers):
    if len(cases)!=len(answers) or {c['id'] for c in cases}!=set(answers):raise ValueError('题号不符')
    return [dict(id=c['id'],answers=review(c,answers[c['id']])) for c in cases]
if __name__=='__main__':
    cases,raw,out=map(Path,sys.argv[1:])
    data=run(json.loads(cases.read_bytes()),json.loads(raw.read_bytes()))
    out.mkdir(exist_ok=False)
    (out/'audit.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
    (out/'核查报告.md').write_text(render(data),encoding='utf8')
    flags=[(c['id'],i,a['issues']) for c in data for i,a in enumerate(c['answers'],1) if a['issues']]
    print(json.dumps(flags,ensure_ascii=False))
    sys.exit(2 if flags else 0)
