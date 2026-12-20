import json,re,sys
from pathlib import Path as P
def read(p):return json.loads(p.read_text('utf-8-sig'))
q,d,*args=map(P,sys.argv[1:])
rows=read(q)
out=[]
if len(args)==2:
 refs=read(args[0])
 if set(refs)!={x['id'] for x in rows}:raise ValueError('题号不匹配')
for row in rows:
 docs={}
 for k in row['docs']:
    if not re.fullmatch('[0-9]+',k):raise ValueError(k)
    docs[k]=(d/(k+'.txt')).read_text('utf8').splitlines()
 if len(args)==1:
    terms=set(re.findall(r'[a-zA-Z]{2,}|\d+(?:\.\d+)?',row['claim'].lower()))
    for k,lines in docs.items():
        def score(x):
            s=x[1].lower()
            return len(terms&set(re.findall(r'[a-z]{2,}|\d+(?:\.\d+)?',s)))*3+bool(re.search(r'corrected|misclassif|incorrect|not significant|mis[t]?ake|however|erroneous',s))
        out.append([row['id'],k,[(i,s[:330]) for i,s in sorted(enumerate(lines,1),key=score,reverse=True)[:4]]])
 else:
    links=refs[row['id']]
    if not links:raise ValueError('缺定位')
    for k,i,s in links:
        if type(i)!=int or not 1<=i<=len(docs[k]) or len(s.strip())<5 or s not in docs[k][i-1]:raise ValueError((row['id'],k,i,s))
    out.append(dict(row,source='\n'.join(x[2] for x in links),links=links))
with args[-1].open('x',encoding='utf8') as f:json.dump(out,f,ensure_ascii=False,indent=1)
