"""Recover missing scope from a single cited source; never pool different articles."""
from pathlib import Path
from collections import Counter
import re,math,unicodedata,sys,json
STOP=set("using also also were that these this from between upon have with been their which they both such other study than found where there cases into associated these after subjects disease marker context based however patients reported".split())
def tokens(t):
 t=unicodedata.normalize('NFKC',t).lower()
 return {s.removesuffix('s') if len(s)>4 else s for s in re.findall(r'[a-zα-ω][a-zα-ω0-9]{2,}|\d+(?:\.\d+)?',t) if s not in STOP and s!='cit'}
def retrieve(row,body,k=3):
 body=re.split(r'(?im)^#+\s*(?:references|bibliography)\s*$',body)[0]
 parts=[a.strip() for a in re.split(r'(?<=[.?!])\s+(?=[A-Z0-9])|\n+',body) if len(a.strip())>30 and not a.startswith('[Google Scholar]')]
 query=tokens(re.sub(r'<\|.*?\|>','',row['claim']))
 focus=tokens(row['source'])
 fields=list(map(tokens,parts));df=Counter(w for f in fields for w in f)
 def score(f):
    val=sum(math.log((len(parts)+1)/df[w])*(2 if w not in focus else 1) for w in sorted(query&f))
    return val/(1+len(f)/70)
 ranked=sorted(range(len(parts)),key=lambda i:-score(fields[i]))
 chosen=[];seen=set()
 for i in ranked:
    if score(fields[i])<=0:break
    if parts[i] in row['source'] or parts[i] in seen:continue
    seen.add(parts[i]);chosen.append(dict(line=i+1,text=parts[i]))
    if len(chosen)==k:break
 return chosen
def find(rows,folder):
 for row in rows:
    key=row['reference'].rstrip('/').split('/')[-1]
    if not re.fullmatch('PMC[0-9]+',key):raise ValueError('invalid article')
    yield dict(id=row['id'],paper=key,extra=retrieve(row,(folder/(key+'.txt')).read_text(encoding='utf8')))
if __name__=='__main__':
 rows,folder,out=map(Path,sys.argv[1:])
 data=list(find(json.loads(rows.read_bytes()),folder))
 with out.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=1)
 print(len(data),sum(len(c['extra']) for c in data))
