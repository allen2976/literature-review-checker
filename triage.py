"""Reconsider before reading the originals. Scores order checks, never decide faults."""
import re,json,hashlib
from pathlib import Path
from collections import defaultdict
from second import link_risk,priority,norm
from units import quantities
from risk import hints,extra,rearrange
def signals(r):
 s=r['claim'];d=r['reference'];title=d.get('title','')
 h=r.get('header','');z={}
 if link_risk(r):
  from difflib import SequenceMatcher
  m=re.search(r'([\w’-]+)\s+et\s+al',s)
  x=norm(m[1]) if m else ''
  y=norm(d.get("first_author") or '')
  z['署名需核']=6 if x and y and (x in y or y in x or SequenceMatcher(None,x,y).ratio()>=.78) else 35
 if '|' in s and not r.get('multi'):
  def species(t):
   return {w.lower() for w in re.findall(r'\b([A-Z][a-z]{3,}(?:us|um|is|es|ia|a)) [a-z]{4,}\b',t)}
  a,b=species(s),species(title)
  if a and b and not a&b:z['物种名待核']=30
  if a and title and not a&b and not any(w in title.lower() for w in a):z['对象未对齐']=5
  if re.search(r'\b(?:data ?set|database|cohort|subjects?|samples?|patients?|participants?)\b',h,re.I) and re.search(r'\b\d{2,}\b',s):z['数据来源']=4
  if re.search(r'\d\s*(?:mg|µg|μg|g|mmol)\s*/',s):z['量纲']=5
 if '|' in s:
  if len(s.split('|'))>=5:z['多字段表行']=4
  if re.search(r'(?i)\b(?:single|double|triple)[‐ -]blind|\b(?:RCT|randomi[sz]ed)\b',s):z['设计']=6
  if re.search(r'\b(?:MD|SMD|OR|HR|RR|r|CI)\b',s) and re.search(r'\d\.\d',s):z['效应量']=8
  if re.search(r'(?i)age|female|sex|sample|size|population|intervention|duration',h):z['人群与时程']=5
  if re.search(r'(?i)\b(?:participants?|men|women|males?|females?)\b|[MF]\s*=|[♂♀]',s):z['分组']=6
  if list(quantities(s)):z['次数与时长']=5
  if re.search(r'\d\s*[±(]\s*\d',s):z['均值和离散度']=4
  if re.search(r'(?i)review|meta.analysis',title) and re.search(r'(?i)trial|RCT|sample size|controlled',s) and not re.search('review|meta.analysis',s,re.I):z['研究类型']=12
 elif re.search(r'\b(?:only|first|all|never|no evidence|strongest)\b',s,re.I):z['范围']=4
 if r.get('multi'):z['多引文']=-9
 if d.get('pmid') or d.get('pmcid'):z['可检索']=4
 z.update(hints(r))
 return z
def shortlist(rows,first,n):
 if n<1:return []
 result=list(first[:n]);seen={x['ref'] for x in result}
 byref=defaultdict(list)
 for x in rows:byref[x['ref']].append(x)
 for x in rows:
  x['precheck']=signals(x)
 import contrast
 contrast.pre(rows)
 candidates=sorted(rows,key=lambda x:-(sum(x['precheck'].values())+min(32,x['score'])*.28))
 for x in candidates:
  if len(result)>=2*n:break
  if x['ref'] in seen or any(y['at']==x['at'] for y in result):continue
  if not (x['reference'].get('pmid') or x['reference'].get('pmcid')) and sum(x['precheck'].values())<28:continue
  seen.add(x['ref']);result.append(x)
 result=rearrange(rows,result,n)
 for x in result:
  x['other_occurrences']=[dict(at=v['at'],claim=v['claim'],header=v['header'],multi=v.get('multi',False),precheck=dict(v['precheck'])) for v in byref[x['ref']] if v['at']!=x['at']]
 return result
def after(r):
 z=dict(r.get('precheck',signals(r)))
 s=r['claim'];a=(r.get('record') or {}).get('abstractText','') or ''
 if a:
  z['摘要可对读']=3
  for value,u,term in quantities(s):
   vals=list(quantities(a))
   if any(unit==u and n!=value for n,unit,_ in vals) and not any(unit==u and n==value for n,unit,_ in vals):
    z['相同时长单位数值不同']=14
    if any(unit!=u and n==value for n,unit,_ in vals):z['数字相同单位不同']=15
  for pat in [r'(\d+)\s+(?:female|male|women|men)\b',r'(?:n\s*=|enrolled|included|recruited|randomi[zs]ed)\s*(\d+)',r'(\d+)\s+(?:participants?|patients?|subjects?|studies|adults?|trials?)\b']:
   vals=re.findall(pat,a,re.I)
   if vals and '|' in s and all(not re.search(r'(?<!\d)'+v+r'(?!\d)',s) for v in vals):z['样本口径待核']=7
  for pair in [('double.blind','single.blind|assessor.blind|unblinded'),('randomi[sz]ed','observational|retrospective'),('accuracy','AUROC|area under|R²'),('significant','not significant|no significant')]:
   if re.search(pair[0],s,re.I) and re.search(pair[1],a,re.I):z['术语差异']=9
  if re.search(r'\b(?:OR|MD|SMD|HR|RR)\b',s):
   for m in re.finditer(r'\b(OR|MD|SMD|HR|RR)\b.{0,12}?(\d\.\d+)',a):
    if m[2] in s and m[1] not in s:z['同数异指标']=18
  if '|' in s:
   if re.search(r'systematic review|meta.analysis',s,re.I) and not re.search(r'review|meta.analysis|pooled|database',a+' '+r['reference']['title'],re.I) and re.search(r'\b(intervention|controlled|participants|patients|group|randomized|trial)\b',a,re.I):z['汇总与单项研究']=34
   if re.search(r'\b(?:sen|spe|acc|auc|accuracy|specificity|sensitivity)\b',s,re.I):
    measured=set(re.findall(r'\d+\.\d+',s))
    overlap=measured&set(re.findall(r'\d+\.\d+',a))
    if overlap and re.search(r'synthetic|simulat|external|validation|test set|datasets|two (?:different )?databases',a,re.I):z['同值多测试集']=19
   if re.search('control|intervention|treatment',s,re.I) and '相同时长单位数值不同' in z:z['干预时间需区分随访']=12
  def years(t):
   return set(re.findall(r'\b[A-Za-z-]{3,}[\s-]*(20[01]\d|202\d)\b',t))
  if '|' in s and years(a) and years(s) and years(s).isdisjoint(years(a)) and re.search('dataset|database|challenge',a,re.I):z['数据版本']=12
  if re.search(r'\d+\s*(?:studies|trials|RCTs)',a,re.I) and re.search('review|meta.analysis',r['reference']['title'],re.I) and '|' in s:
   counts=re.findall(r'\b(\d+)\s*(?:studies|trials|RCTs)',a,re.I)
   if counts and not set(counts)&set(re.findall(r'\b\d+\b',re.sub(r'\[\d+\]','',s))):z['汇总项数']=12
 if r['reference'].get('pmcid') or (r.get('record') or {}).get('pmcid'):z['可能有全文']=4
 z.update(extra(r))
 from resolve import signals as clarity
 z.update(clarity(r))
 import contrast
 z.update(contrast.after(r))
 return z
def decide(pool,n):
 for item in pool:
  if item.get('record'):
   item['record']=dict(item['record'],abstractText=(item['record'].get('abstractText') or '')[:1400])
   item.pop('compare',None)
 for i,x in enumerate(pool):
  x['initial']=i<n
  x['review_signals']=after(x)
  def urgency(z):
   return sum(z.values())+20*int('物种名待核' in z and '对象未对齐' in z)
  best=urgency(x['review_signals'])
  focus=None
  for other in x.get('other_occurrences',[]):
   if '|' not in other['claim'] or other.get('multi'):continue
   item=dict(x,**other)
   item['precheck']=other.get('precheck') or signals(item)
   z=after(item)
   if urgency(z)>best:
    focus=other
    x['review_signals']=z
    best=urgency(z)
  if focus:
   old={k:x.get(k) for k in ['claim','at','header','multi','precheck']}
   x['other_occurrences'].remove(focus)
   x['other_occurrences'].append(old)
   x.update(focus)
  if '物种名待核' in x['review_signals'] and '对象未对齐' in x['review_signals']:x['review_signals']['属名分歧']=20
  x['review_score']=sum(x['review_signals'].values())+min(x['score'],35)*.22+int(i<n)*8
 left=list(pool);out=[]
 while left and len(out)<n:
  def score(x):
   penalty=0
   for p in out:
    if p.get('header')==x.get('header') and link_risk(p) and link_risk(x):penalty+=30
    elif p.get('header') and p['header']==x.get('header'):penalty+=3
   return x['review_score']-penalty
  eligible=[x for x in left if x['initial'] or sum(not y['initial'] for y in out)<max(1,n//2)]
  best=max(eligible,key=score);out.append(best);left.remove(best)
 for x in pool:x['selected']=x in out
 return out
def lock(pool,chosen,p):
 p=Path(p);keys=[x['ref'] for x in chosen]
 assert len(set(keys))==len(keys) and set(keys)<={x['ref'] for x in pool}
 payload=dict(first=[x['ref'] for x in pool if x['initial']],final=keys,screened=len(pool),chars=sum(len((x.get('record') or {}).get('abstractText') or '') for x in pool))
 if p.exists() and json.loads(p.read_bytes())!=payload:raise ValueError('来源已锁定，禁止看过正文再换题')
 p.write_text(json.dumps(payload,ensure_ascii=False,indent=1),'utf8')
 return payload
