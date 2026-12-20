"""Audit table arithmetic from named columns, raw text and explicit precision.
Never use column order alone to infer comparability. No answer keys."""
import re,json,sys,unicodedata
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
def parse(x):
    s=unicodedata.normalize('NFKC',str(x)).strip().replace('−','-').replace('–','-')
    s=re.sub(r'(?<=\d),(?=\d{3}(?:\D|$))','',s)
    m=re.fullmatch(r'([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(%)?(?:\s*±\s*(\d+(?:\.\d+)?)\s*(%)?)?',s)
    if not m:raise ValueError('非单一数值，需人工复核 '+x)
    return D(m[1]),'%' if m[2] or m[4] else '',m[3]
def bounds(num):
    half=D(5).scaleb(num.as_tuple().exponent-1)
    return num-half,num+half
def cell(t,row,col):
    if not 1<=row<=len(t['rows']) or not 1<=col<=len(t['headers']):raise ValueError('位置越界')
    r=t['rows'][row-1];raw=r[col-1]
    n,u,e=parse(raw)
    return dict(row=row,field=t['headers'][col-1],object=r[0],raw=raw,n=n,unit=u,uncertainty=e)
def pair(t,i,j,k,mode,baseline_col=None,*,same_basis=False):
    column=k if baseline_col is None else baseline_col
    if column!=k and not same_basis:raise ValueError('跨列比较须先核实指标、单位和分母')
    a,b=cell(t,i,k),cell(t,j,column)
    if a['unit']!=b['unit']:raise ValueError('单位不一致')
    x,y=a['n'],b['n']
    if mode=='diff':return x-y
    if mode=='ratio' and y!=0:return x/y
    if mode=='relative' and y>0:return (x-y)*100/y
    if mode=='exact_diff':
        l,h=bounds(x);L,H=bounds(y)
        return l-H,h-L
    raise ValueError('分母或比较类型不合法')
def audit(t):
    lines=[]
    for col,header in enumerate(t['headers'],1):
        if col==1:continue
        values=[]
        for i,r in enumerate(t['rows'],1):
            try:values.append(cell(t,i,col))
            except ValueError:pass
        if len(values)<2:continue
        for unit in sorted({v['unit'] for v in values}):
            group=[a for a in values if a['unit']==unit]
            if len(group)<2:continue
            ranks=sorted(group,key=lambda v:-v['n'])
            top,second=ranks[:2]
            summary=dict(column=col,name=header,rows=len(group),omitted=len(t['rows'])-len(group),
                descending=[(x['row'],x['object'],x['raw']) for x in ranks],
                maximum_rows=[v['row'] for v in ranks if v['n']==top['n']],
                top_gap=top['n']-second['n'],unit=unit)
            lines.append(summary)
    return dict(id=t['id'],source=t['url'],caption=t['caption'],notes=t['notes'],columns=lines)
if __name__=='__main__':
    doc=json.loads(Path(sys.argv[1]).read_bytes())
    for t in doc:
        print(json.dumps(audit(t),ensure_ascii=False,default=str))
