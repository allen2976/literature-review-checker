from collections import defaultdict
"""Compare review statements with their own bibliography before retrieval."""
import re
from second import norm
def hints(r):
 c=r['claim'];h=r.get('header','');ref=r['reference'];t=ref.get('title','') or ''
 if '|' not in c or r.get('multi'):return {}
 d={}
 def has(p,s):return bool(re.search(p,s,re.I))
 pairs=[(r'\b(?:female|women|girls)\b',r'\b(?:male|men|boys)\b'),(r'\b(?:pediatric|paediatric|children|adolescents?)\b',r'\b(?:elderly|older adults?)\b'),(r'\b(?:healthy|asymptomatic)\b',r'\b(?:patients with|diseased)\b'),(r'\b(?:cohort|observational|cross.sectional|retrospective)\b',r'\b(?:RCT|randomi[sz]ed controlled)\b'),(r'\b(?:mice|murine|rats)\b',r'\b(?:patients?|volunteers?)\b')]
 for a,b in pairs:
  if has(a,c)!=has(b,c) and has(a,t)!=has(b,t) and has(a,c)!=has(a,t):d['设计或对象交叉']=25
 if has(r'systematic review|meta.analysis',c) and not has(r'review|meta.analysis|synthesis|pooled',t) and t:d['单项与合并研究']=11
 def geo(s):return set(re.findall(r'\b(?:Australia|Canada|Spain|Italy|USA|China|Japan|India|UK|Iran|Brazil|Germany|Sweden|Denmark|Turkey|Korea|France|Taiwan)\b',s,re.I))
 if geo(c) and geo(t) and {i.lower() for i in geo(c)}.isdisjoint(i.lower() for i in geo(t)):d['来源地域']=28
 if has('country|region|location',h) and geo(c):d['地区与样本']=3
 a=ref.get('first_author') or ''
 if a and has(r'et al\b',c[:95]):
  label=c[:95].split('et al')[0]
  if norm(a) in norm(label):d['署名已对齐']=-2
 y=set(re.findall(r'\b(?:19|20)\d{2}\b',c[:85]))
 years=set(re.findall(r'\b(?:19|20)\d{2}\b',ref.get('citation','')))
 if len(y)==len(years)==1 and y!=years:d['年份差异']=12 if abs(int(next(iter(y)))-int(next(iter(years))))>1 else 2
 if has('sample|size|subjects|group|participants|control|population',h):
  nums=[int(v.strip()) for v in c.split('|') if re.fullmatch(r'\s*\d{1,4}\s*',v) and not 1900<int(v)<2100]
  if len(nums)==3 and max(nums)>=20 and 0<abs(2*max(nums)-sum(nums))<=max(3,.1*max(nums)):d['分组合计待核']=18
  if has(r'\b(?:control|intervention|RCT|wait.?list|placebo)\b',c) and len(nums)>=2:d['双臂归属']=6
 if has(r'(?:sensitiv|specific|accuracy|performance|dataset|database)',h) and has(r'\d+\.\d+',c):
  d['多指标归属']=5+min(len(re.findall(r'\d+\.\d+',c)),4)
 if has('maximum|capacity|removal|efficiency|uptake',h) and '%' in c and has(r'mg|mmol',c):d['百分数与量纲混列']=13
 if has(r'\b(?:uptake|adsorption|removal)\b',h) and has(r'\b(?:root|shoot|desorption|regeneration|release)\w*',c):d['部位或过程']=7
 return d
def rearrange(rows,backup,n,guarded=lambda z:False):
 if n<2:return backup[:n]
 # Compare repeated table cells locally before spending an abstract slot.
 groups=defaultdict(list)
 for x in rows:
  if x.get('multi') or '|' not in x['claim']:continue
  cells=[v.strip() for v in x['claim'].split('|')]
  if x.get('header') and not re.search(r'et al|\d{4}',cells[0],re.I):groups[('object',x['header'],x['ref'])].append((x,cells[0]))
  for cell in cells[1:]:
   if len(cell)>22 and cell.count('/')>=3 and re.search(r'[A-Za-z]',cell):
    groups[('cell',x['header'],cell)].append((x,cell))
 for key,group in groups.items():
  if len(group)<2:continue
  if key[0]=='object':
   def overlap(x,c):
    return set(re.findall('[a-z]{4,}',c.lower())) & set(re.findall('[a-z]{4,}',(x['reference'].get('title') or '').lower()))
   if any(overlap(x,c) for x,c in group):
    for x,c in group:
     if not overlap(x,c) and len(c)>6:x['precheck']['同表同源但对象不同']=24
  else:
   for x,_ in group[1:]:x['precheck']['方法列重复']=31
 unique={}
 for x in rows:
  r=x['reference']
  if x.get('multi') or not (r.get('pmid') or r.get('pmcid')):continue
  key=x['ref']
  score=sum(x['precheck'].values())+.32*min(32,x['score'])
  if not key in unique or unique[key][0]<score:unique[key]=(score,x)
 out=list(backup[:n-1])
 pool=list(unique.values())
 def add(x):
  if any(p['ref']==x['ref'] or p['at']==x['at'] or any(p['reference'].get(k) and p['reference'][k]==x['reference'].get(k) for k in ('pmid','pmcid','doi')) for p in out):return False
  out.append(x);return True
 while pool and len(out)<2*n:
  def val(item):
   score,x=item
   for y in out:
    if y['header']==x['header'] and x['header']:
     score-=2
     if set(y['precheck'])==set(x['precheck']):score-=3
   return score
  item=max(pool,key=lambda v:(bool(guarded(v[1]['precheck'])),val(v)));pool.remove(item)
  if len(out)==n-1 and val(item)<26 and not guarded(item[1]['precheck']):
   if len(backup)>=n:add(backup[n-1])
  if len(out)<2*n:add(item[1])
 for x in backup:
  if len(out)<2*n:add(x)
 return out
def extra(r):
 a=(r.get('record') or {}).get('abstractText','') or ''
 c=r['claim']
 if not a or '|' not in c:return {}
 z={}
 for pattern in (r'(\d+)\s*(?:\w+\s+)?(?:subjects|individuals|patients|participants|students|volunteers|respondents)\b',r'\b(?:n\s*=\s*|enrolled\s+|recruited\s+)(\d+)\b'):
  ns=set(re.findall(pattern,a,re.I))
  if ns and all(int(k)>4 for k in ns) and ns.isdisjoint(set(re.findall(r'\b\d+\b',re.sub(r'\[\d+\]','',c)))) and re.search(r'sample|size|group|population|subjects|participants',r['header'],re.I):z['总数与亚组']=10
 if re.search(r'\d+\.\d+%',c) and re.search('desorption|regeneration|recovery|external validation|simulated|synthetic',a,re.I) and set(re.findall(r'\d+\.\d+',a))&set(re.findall(r'\d+\.\d+',c)):z['同值不同场景']=14
 if re.search('control|group|sample|participants|intervention',r['header'],re.I):
  for l,b in re.findall(r'(?:^|\|)\s*(\d{1,4})\s*/\s*(\d{1,4})\s*(?=\||$)',c):
   totals=re.findall(r'\b(\d{2,5})\s+(?:\w+\s+){0,2}(?:students|patients|participants|adults|subjects|individuals)\b',a,re.I)
   if totals and str(int(l)+int(b)) not in totals:z['分组合计与摘要不同']=22
 return z
