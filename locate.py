"""Find claim-specific passages within a previously retrieved source article."""
import math,re,json,sys,hashlib
from collections import Counter
from pathlib import Path
from context_check import tokens
def scan(row,base):
    paper=row['reference'].rsplit('/',1)[-1]
    if not re.fullmatch('PMC[0-9]+',paper):raise ValueError('只允许公开PMC标识')
    f=base/(paper+'.txt');raw=f.read_bytes()
    text=re.split(r'(?im)^#+\s*(?:references|bibliography)\s*$',raw.decode('utf8'))[0]
    chunks=[]
    for line in text.splitlines():
        for s in re.split(r'(?<=[.?!]) +(?=[A-Z0-9])',line):
            if len(s)>28:chunks.append(s.strip())
    claim=re.sub(r'<\|[^>]*?\|>',' ',row['claim']);words=tokens(claim)
    fields=[tokens(c) for c in chunks]
    df=Counter(w for g in fields for w in g)
    def weight(w):
        return 1+math.log((len(fields)+1)/(df[w]+1))
    # Diversify hits to avoid showing the same result five times.
    hits=[];remaining=set(words);used=set()
    for _ in range(5):
        def score(i):
            a=fields[i]&words
            return sum(weight(w)*(2 if w in remaining else 1) for w in sorted(a))/(1+len(fields[i])*.012) if i not in used else -1
        if not fields:break
        i=max(range(len(fields)),key=score)
        if score(i)<=0:break
        hits.append(dict(index=i+1,text=chunks[i]))
        used.add(i);remaining-=fields[i]
    return dict(id=row['id'],article=paper,sha=hashlib.sha256(raw).hexdigest(),hits=hits,
                check_terms=sorted(w for w in words if not df[w] and (len(w)>=6 or w.isnumeric())))
if __name__=='__main__':
    args=list(map(Path,sys.argv[1:]));q=json.loads(args[0].read_bytes())
    if len(args)==3:
        results=[scan(i,args[1]) for i in q]
        with args[2].open('x',encoding='utf8') as out:json.dump(results,out,ensure_ascii=False)
        print(len(results),'papers checked')
    elif len(args)==4:
        from citation import judge
        a=json.loads(args[2].read_bytes());results=[]
        for item in q:
            k=item['id'];status,focus,why,quote=a[k]
            source=(args[1]/(item['reference'].rsplit('/',1)[-1]+'.txt')).read_text(encoding='utf8')
            if quote and ' '.join(quote.split()) not in ' '.join(source.split()):raise ValueError(k+' 引句不在原文')
            if not quote and status in ('完整','冲突','数字错配'):raise ValueError(k+' 缺直接引句')
            rec=judge(dict(item,source=quote or '未找到直接证据'),[status,focus,why])
            rec['quote']=quote;results.append(rec)
        with args[3].open('x',encoding='utf8') as out:json.dump(results,out,ensure_ascii=False)
        print(len(results),'citations checked')
    else:raise ValueError('题面.json 原文目录 [判定.json] 输出.json')
