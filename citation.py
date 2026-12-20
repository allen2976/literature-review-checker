"""Check each cited statement with explicit coverage and reason."""
import json,sys,re
from pathlib import Path
def judge(case,item):
    if not case['claim'].strip() or not case['source'].strip():raise ValueError('缺原文')
    status,phrase,why=item
    if not phrase.strip() or not why.strip():raise ValueError('缺理由或核查要点')
    labels={'完整':'T','冲突':'F','数字错配':'F','缺内容':'U','范围变大':'U','不能确定':'U'}
    if status not in labels:raise ValueError(status)
    if status=='冲突' and re.search(r'仅缺|只是没|未报告所以|没有说明因此',why):
        raise ValueError('缺报不能作反证')
    from recheck import check
    return check({'id':case['id'],'label':labels[status],'reason':why,'focus':phrase,'diagnosis':status,'source':case['source'],'reference':case['reference']})
if __name__=='__main__':
    public,raw,out=map(Path,sys.argv[1:])
    cases=json.loads(public.read_bytes());a=json.loads(raw.read_bytes())
    if set(a)!={q['id'] for q in cases}:raise ValueError('题号不一致')
    result=[judge(q,a[q['id']]) for q in cases]
    with out.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=1)
    print(len(result))
