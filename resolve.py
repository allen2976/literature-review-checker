"""Local evidence routing. No lookup, answer or change of reading quota."""
import re
from decimal import Decimal
def nums(text):
 return {Decimal(x) for x in re.findall(r'(?<![\w.])(\d+(?:\.\d+)?)(?!\w)',re.sub(r'\[\d+\]|\b(?:19|20)\d\d\b','',re.sub(r'(?<=\d),(?=\d{3}\b)','',text))) if Decimal(x)>1}
def domain(s):
 return set(re.findall(r'\b[a-z]{5,}\b',s.lower()))-set('study participants studies using group groups clinical analysis results after trial among effects model patients'.split())
def signals(r):
 c=r['claim'];a=(r.get('record') or {}).get('abstractText') or ''
 h=r.get('header','')
 full=r['reference'].get('pmcid') or r.get('record',{}).get('pmcid')
 z={}

 if not a and not full and not any(v>=15 for v in r.get('precheck',{}).values()):z['无可核实材料']=-15
 if not a:return z
 cn,an=nums(c),nums(a)
 if re.search(r'\b(?:cohort|sample|participants|population|subjects?|group|studies|size|number)\b',h,re.I):
  counts=set(re.findall(r'\b(\d{2,6})\s+(?:\w+\s+){0,2}(?:studies|patients|trials|subjects|participants|adults|students|children|samples)\b',a.replace(',',''),re.I))
  pure={s.strip().replace(',','') for s in c.split('|') if re.fullmatch(r'\s*[\d,]{2,7}\s*',s) and not re.fullmatch(r'\s*(?:19|20)\d\d\s*',s)}
  if counts and pure and not counts&pure:z['独立样本列不一致']=14
 if re.search(r'country|region|location|site',h,re.I):
  regions=r'\b(?:china|india|japan|canada|australia|brazil|germany|uk|usa|iran|sweden|spain|korea|italy|france|taiwan|turkey|england)\b'
  reg=lambda s:set(re.findall(regions,s.lower().replace('united states','usa').replace('united kingdom','uk')))
  if reg(c) and reg(a) and reg(c).isdisjoint(reg(a)):z['研究地点待比对']=18
 if re.search(r'\b(?:overall|combined|total|all|significant)\b',c,re.I) and re.search(r'sensitivity analysis|subgroup|only in|not significant',a,re.I) and cn&an:z['主分析和子集可能混用']=13
 return z
def routes(row,lines):
 result=[]
 for part in row['claim'].split('|'):
  part=part.strip()
  if not part:continue
  terms=domain(part);vs=nums(part)
  if not (terms or vs):continue
  ranked=[]
  for i,line in enumerate(lines,1):
   sn=nums(line);over=domain(line)&terms
   weight=len(vs&sn)*4+len(over)
   if weight:ranked.append((weight,i))
  result.append(dict(field=part,locations=[i for w,i in sorted(ranked,key=lambda p:(-p[0],p[1]))[:3]]))
 return result
def verify(row,x,lines):
 if x.get('verdict')=='支持' and '|' in row['claim']:
  if x.get('gap'):raise ValueError('未决字段不得归为全行支持')
  if not lines or not any(y.strip() for y in lines):raise ValueError('没有可核查的来源')
  for q in x.get('quotes',[]):
   if not q.strip() or not any(q in y for y in lines):raise ValueError('摘录须来自选定研究')
 if x.get('verdict')=='待核' and not x.get('gap'):
  raise ValueError('列出仍无法确定的字段')
