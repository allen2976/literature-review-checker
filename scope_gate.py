"""Keep optional detail separate from contradictory evidence. No automatic reversal."""
import json,re,sys
from pathlib import Path
def screen(rows):
 out=[]
 for i,x in enumerate(rows):
  if x.get('verdict')!='错引':continue
  if not x.get('fix') or not x.get('reason'):raise ValueError('需填写依据和最小改法')
  add=re.search(r'细化|补全|补充说明|更准确地说|更加具体|更完整地|更具体|specify|more precisely|clarify|add detail',x['fix'],re.I)
  if add:
   out.append(dict(index=i,claim=x['claim'],fix=x['fix'],prompt='指出原表头的范围及原文中排除该说法的句子。若两者可同时为真，把补充信息列为可选修改。不得仅凭缺细节报错。'))
 return out
if __name__=='__main__':
 p=Path(sys.argv[1])
 rows=json.loads(p.read_bytes())
 out=screen(rows)
 print(json.dumps(out,ensure_ascii=False,indent=1))
 if out:sys.exit(2)
