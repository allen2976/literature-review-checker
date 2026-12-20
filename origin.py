"""Produce small, location-preserving evidence cards from unmodified source text."""
import re,hashlib,unicodedata
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def tokens(s):
    s=unicodedata.normalize('NFKC',s).casefold().replace('−','-')
    return set(re.findall(r'\d+(?:\.\d+)?|[a-z][a-z0-9-]{2,}',s))
def locate(original,claim,why):
    candidates=list(re.finditer(r'.+?(?:[.?!。](?=\s|$)|$)',original,re.S))
    if not candidates:raise ValueError('无可引用文字')
    expected=tokens(claim);support=tokens(why)
    def score(m):
        distinct=tokens(m[0])
        return sum(3 if w[0].isdigit() else 1 for w in distinct&expected)+sum(4 if w[0].isdigit() else 1 for w in distinct&support)
    m=max(candidates,key=score)
    # Expand to cover every source number used by the explanation, without
    # guessing which number belongs to which experimental group.
    numeric={w for w in support & tokens(original) if w[0].isdigit()}
    chosen=[m]
    for w in numeric-tokens(m[0]):
        possible=[v for v in candidates if w in tokens(v[0])]
        if possible:chosen.append(min(possible,key=lambda v:abs(v.start()-m.start())))
    start=min(v.start() for v in chosen)
    end=max(v.end() for v in chosen)
    if score(m)==0 or not numeric<=tokens(original[start:end]):
        start,end=0,len(original)
    return dict(quote=original[start:end],start=start,end=end,sha256=digest(original),matched=score(m)>0)
def attach(case,answers):
    for answer in answers:
        for e in answer['evidence']:
            e.update(locate(e['original'],answer['claim'],answer['reason']))
            e['scope']='核查范围' if answer['label']=='U' else '原段摘录'
    validate(case,answers)
    return answers
def validate(case,answers):
    if len(case['claims'])!=len(answers):raise ValueError('缺少结论')
    src={k:(p['url'],t) for p in case['papers'] for k,t in p['sections'].items()}
    for text,a in zip(case['claims'],answers):
        if a['claim']!=text or a['refs']!=[e['ref'] for e in a['evidence']]:raise ValueError('待核句或证据链已改变')
        if a['label'] in ('T','F') and not a['refs']:raise ValueError('确定判断缺证')
        for e in a['evidence']:
            url,t=src[e['ref']]
            if e['url']!=url or e['original']!=t or digest(t)!=e['sha256']:raise ValueError('论文或原段不符')
            if not 0<=e['start']<e['end']<=len(t) or t[e['start']:e['end']]!=e['quote']:raise ValueError('引句与原段不符')
