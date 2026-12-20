"""Locate nearby qualifications and negative controls in one paper. Hints, not verdicts."""
from context_check import tokens
from pathlib import Path
import re,sys,json,math
from collections import Counter
CUE=re.compile(r'\b(?:not|no|neither|whereas|except|failed|although|however|only|unlike|limited|lack|further|unknown|unclear|remains?|but|without|limitation|despite|caution)\b',re.I)
def contrast(row,root):
    ident=row['reference'].split('/')[-1]
    if not re.fullmatch('PMC[0-9]+',ident):raise ValueError('bad ID')
    raw=(root/(ident+'.txt')).read_text(encoding='utf8')
    raw=re.split(r'(?im)^#+\s*(?:references|bibliography)\s*$',raw)[0]
    seq=[v.strip() for v in re.split(r'(?<=[.?!])\s+(?=[A-Z])|\n+',raw) if len(v.strip())>32]
    claim=tokens(row['claim']);context=tokens(row.get('source',''))
    fields=list(map(tokens,seq));freq=Counter(x for f in fields for x in f)
    def score(i):
        return sum(math.log(1+len(seq)/freq[w])*(2 if w in claim else 1) for w in sorted(fields[i]&(claim|context)))/(1+len(fields[i])/65)
    result=[]
    for i in sorted(range(len(seq)),key=lambda i:-score(i)):
        if score(i)>0 and CUE.search(seq[i]) and seq[i] not in row.get('source','') and seq[i] not in result:
            result.append(seq[i])
            if len(result)==3:break
    return result
if __name__=='__main__':
    source,root,out=map(Path,sys.argv[1:])
    cases=json.loads(source.read_bytes())
    with out.open('x',encoding='utf8') as f:json.dump({v['id']:contrast(v,root) for v in cases},f,ensure_ascii=False)
    print(len(cases))
