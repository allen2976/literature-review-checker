"""Generate field-level evidence leads. A missing match never implies contradiction."""
import re,json,hashlib,sys
from pathlib import Path
def facets(s):
 pats={
 '方法':r'\b(?:[A-Z]{2,}(?:[-/][A-Z]+)*|[A-Za-z]*Boost|random forests?|deep learning|machine learning|neural networks?)\b',
 '指标':r'(?i)\b(?:F1(?:[- ]score)?|AUC|AUROC|ROC|accuracy|precision|recall|sensitivity|specificity|R[²2]|RMSE|MAE|HR|OR|CI|SD|correlation)\b',
 '数值':r'(?<!\w)\d+(?:\.\d+)?(?:\s?%|\b)',
 '任务':r'(?i)\b(?:\w+[- ](?:prediction|classification|regression|forecasting|estimation)|(?:predict|classif|forecast)\w*\s+\w+)\b'}
 return {k:list(dict.fromkeys(re.findall(p,s)))[:16] for k,p in pats.items()}
def probe_terms(claim,lines):
 tags=facets(claim);out={}
 for k,terms in tags.items():
  for term in terms:
   rx=re.compile(r'(?<!\w)'+re.escape(term)+r'(?!\w)',re.I)
   hit=[i+1 for i,t in enumerate(lines) if rx.search(t)]
   out.setdefault(k,[]).append(dict(term=term,lines=hit[:6],total=len(hit)))
 score=[]
 for i,t in enumerate(lines,1):
  if len(t)<15:continue
  feats=facets(t)
  if not feats['指标'] or not feats['数值']:continue
  score0=sum(bool(set(v)&set(feats[k])) for k,v in tags.items())
  for term in tags['数值']:
   if term.endswith('%'):
    pct=float(term.rstrip('%').strip())
    if 0<pct<=100 and re.search(r'(?<![\d.])'+re.escape(f'{pct/100:g}')+r'(?!\d)',t):score0+=4
  score.append((score0,i,t[:650]))
 return dict(fields=out,comparisons=sorted(score,key=lambda v:-v[0])[:5])
def trace(p):
 rows=json.loads(p.read_bytes())
 for row in rows:
  f=p.parent.parent/row.get('paper','missing')
  if not f.is_file():continue
  assert hashlib.sha256(f.read_bytes()).hexdigest()==row['paper_sha']
  yield dict(at=row['at'],ref=row['ref'],source=f.name,**probe_terms(row['claim'],f.read_text('utf8').splitlines()))
if __name__=='__main__':
 for p in Path(sys.argv[1]).glob('*/pairs.json'):
  p.with_name('fields.json').write_text(json.dumps(list(trace(p)),ensure_ascii=False,indent=1),'utf8')
