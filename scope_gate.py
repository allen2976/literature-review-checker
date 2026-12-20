"""Keep optional detail separate from contradictory evidence. No automatic reversal."""
import json,re,sys
from pathlib import Path
def screen(rows):
 out=[]
 for i,x in enumerate(rows):
  if x.get('verdict')!='错引':continue
  if not x.get('fix') or not x.get('reason'):raise ValueError('需填写依据和最小改法')
  add=re.search(r'细化|补全|补充说明|更准确地说|更加具体|更完整地|更具体|specify|more precisely|clarify|add detail',x['fix'],re.I)
  mixed=re.search(r'子集|亚组|分层|subgroup|subset',x['reason'],re.I) and re.search(r'整体|总数|全综述|总体|全样本|全部研究|overall|entire review',x['reason']+' '+x['fix'],re.I)
  if mixed and not x.get('same_scope_basis'):
   out.append(dict(index=i,claim=x['claim'],fix=x['fix'],prompt='区分研究总量和结局子集。写明表头为何只对应这一子集，并核实对象、随访、统计量均可比；若无法排除总体数，则保留原数。'))
  if add:
   out.append(dict(index=i,claim=x['claim'],fix=x['fix'],prompt='指出原表头的范围及原文中排除该说法的句子。若两者可同时为真，把补充信息列为可选修改。不得仅凭缺细节报错。'))
 return out
if __name__=='__main__':
 p=Path(sys.argv[1])
 rows=json.loads(p.read_bytes())
 out=screen(rows)
 print(json.dumps(out,ensure_ascii=False,indent=1))
 if out:sys.exit(2)
