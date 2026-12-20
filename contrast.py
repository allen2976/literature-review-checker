"""Detect crossed labels and numerical discrepancies, never adjudicate."""
import re
from collections import defaultdict
from decimal import Decimal
def words(s):
 return {w.lower().removesuffix('s') for w in re.findall(r'[A-Za-z]{3,}',s)}-set('the and with from among study population systematic review analysis effect association meta mortality death morbidity outcome respiratory disease association risk factor maternal adult determinant health global other patient prevalence'.split())
def pre(rows):
 tables=defaultdict(list)
 for x in rows:
  c=x['claim'];h=x['header'];p=x['precheck']
  if '|' not in c or x.get('multi'):continue
  if re.search(r'(?i)\b(?:ppm|ppb|[µμu]g/m[³3]|mg/m[³3])\b',c) and re.search(r'\d',c):p['暴露剂量与递增单位']=21
  if re.search(r'(?i)factor|exposure|intervention|condition|outcome|pollutant',h):
   cells=[s.strip() for s in c.split('|') if s.strip()]
   labels=set()
   for cell in cells[:2]:
    if re.search(r'et al|\[\s*\d|\b(?:19|20)\d{2}\b',cell,re.I):break
    if not re.search(r'\d{4}|\[|et al',cell) and len(cell)<65:labels.update(words(cell))
   title=words(x['reference'].get('title') or '')
   if labels and title and len(labels)<6:tables[h].append((x,labels,title))
  if re.search(r'\b\d+\s*/\s*\d+\b',c) and len(re.findall(r'\b\d+\s*/\s*\d+\b',c))>=2 and re.search('relevant|total|studies|participants|included',h,re.I):
   p['子集和总量并列']=13
   pairs=re.findall(r'\b(\d+)\s*/\s*(\d+)\b',c)
   if len(pairs)==2 and int(pairs[1][1])>100 and int(pairs[0][1])<100:
    p['两层分母']=6
  if re.search(r'\b\d+ studies including\b',c,re.I):p['研究设计分项']=12
  if re.search(r'\b(?:auc|icc|dice|precision|sensitivity|accuracy|algorithm|validation|specificity|performance|prediction|classifier|scores?)\b',c+' '+h,re.I) and re.search(r'(?:\b[01]\.\d{2,}\s*[±(]|\b(?:dice|accuracy|auc|precision|sensitivity)\b.{0,42}0\.\d{2,})',c,re.I):
   p['小数与口径']=12
   if re.search(r'\b(?:randomly|selected|automatic|manual|month|validation)\w*\b',c,re.I):p['多种测试条件']=10
  if not re.search(r'(?i)\b(?:HR|RR|OR|risk|ratios?|mortality|association|effects?|confidence|CI)\b',h+' '+c):continue
  for a,b,d in re.findall(r'(\d+\.\d+)\s*\(\s*(\d+\.\d+)\s*[-–,]\s*(\d+\.\d+)',c):
   a,b,d=map(float,(a,b,d))
   if not b<=a<=d:p['区间范围']=28
   elif a and b and d and abs(b*d/a**2-1)>.045 and not re.search(r'(?i)\b(?:mean|age|SMD)\b',c):p['比值区间非对称']=11
 for items in tables.values():
  index=defaultdict(list)
  for x,l,t in items:
   for w in t:index[w].append((x,l,t))
  for x,l,t in items:
   if l&t:continue
   for w in l-t:
    if len(index[w])>4:continue
    for y,m,u in index[w]:
     if y['ref']!=x['ref'] and not m&u and (m-u)&t:
      x['precheck']['两行题名与对象交叉']=65
      y['precheck']['两行题名与对象交叉']=65
def after(row):
 c=row['claim'];a=row.get('record',{}).get('abstractText') or ''
 if '|' not in c or not a:return {}
 flags={}
 def decimals(t):
  return {Decimal(x) for x in re.findall(r'\b\d+\.\d+',t)}
 src=decimals(a)
 for center,lo,hi in re.findall(r'(\d+\.\d+)\s*\(\s*(\d+\.\d+)\s*[-–,]\s*(\d+\.\d+)',c):
  if Decimal(center) in src and (int(Decimal(lo) in src)+int(Decimal(hi) in src)==1):
   flags['同点估计但区间部分不合']=27
  if 'SMD' in c and re.search(re.escape(center)+r'\s*%',a):flags['百分比与标准化效应量']=33
 for value,spread in re.findall(r'(\d+\.\d+)\s*±\s*(\d+\.\d+)',c):
  if '小数与口径' in row.get('precheck',{}) and Decimal(value) in src and Decimal(spread) not in src and re.search(r'±|SD|standard deviation',a,re.I):flags['同均值离散度不同']=23
 if '子集和总量并列' in row.get('precheck',{}) and re.search(r'\b(?:studies|participants|subjects|trials|patients)\b',a,re.I):
  for num in re.findall(r'\b\d+\s*/\s*(\d{2,})\b',c):
   if num not in a.replace(',',''):flags['总量须单列']=12
 return flags
