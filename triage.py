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
 # Unstructured references may carry a compound surname without a tagged author.
 if z.get('署名需核')==35 and not d.get('first_author') and '|' in s:
  label=re.match(r"([\w’'-]+(?:\s+[\w’'-]+){1,3})\s+et\s+al\b",s,re.I)
  if label and re.match(re.escape(label[1])+r'[\s,]',d.get('citation') or '',re.I):
   z['署名需核']=6
 if not r.get('multi') and '|' in s and re.search(r'\b(?:country|location|population|sample|participants?)\b',h,re.I):
  if re.search(r'\bn\s*=\s*\d{2,}',s,re.I) and sites(s):z['样本与地点同列']=5
 return z
def sites(s):
 s=re.sub('united states(?: of america)?','usa',s.lower()).replace('united kingdom','uk')
 return set(re.findall(r'\b(?:china|india|japan|canada|australia|brazil|germany|uk|usa|iran|sweden|spain|korea|italy|france|taiwan|turkey|pakistan|bangladesh|nigeria|egypt|netherlands|portugal|norway|finland|denmark|switzerland|poland|indonesia|malaysia|mexico|thailand|vietnam)\b',s))
def guarded(z):
 # A specific discrepancy survives generic evidence-density bonuses.
 return sorted(k for k in (
  '相关分析与组内效应','均值写成区间','基线对照与干预分组','近似百分数不同时间','检索晚于发表','表中作者不同','多臂试验归属','多比较共用效应量','处理工艺区别','同一来源多地','两行题名与对象交叉','来源地域','区间范围','设计或对象交叉',
  '同数异指标','同点估计但区间部分不合','数字相同单位不同','研究地点待比对',
  '百分比与标准化效应量','样本相同地点缺口','配对调查样本','多个区间共用方向箭头',
  '书目无题名且补得题名主题不同') if z.get(k,0)>0)
def shortlist(rows,first,n):
 if n<1:return []
 result=list(first[:n]);seen={x['ref'] for x in result}
 byref=defaultdict(list)
 for x in rows:byref[x['ref']].append(x)
 for x in rows:
  import attribution
  x['precheck']=dict(signals(x),**attribution.before(x))
 import contrast
 contrast.pre(rows)
 candidates=sorted(rows,key=lambda x:-(sum(x['precheck'].values())+min(32,x['score'])*.28))
 for x in candidates:
  if len(result)>=2*n:break
  if x['ref'] in seen or any(y['at']==x['at'] for y in result):continue
  if not (x['reference'].get('pmid') or x['reference'].get('pmcid')) and sum(x['precheck'].values())<28:continue
  seen.add(x['ref']);result.append(x)
 result=rearrange(rows,result,n,guarded)
 # If multiple independent attribution conflicts share a table, promote one
 # reserve before abstract review. Never displace a protected initial source.
 urgent=[r for r in result if '表中作者不同' in r['precheck']]
 if len(urgent)>1:
  outer=[r for r in urgent if r in result[n:]]
  weak=[r for r in result[:n] if not guarded(r['precheck'])]
  if outer and weak:
   a=result.index(min(weak,key=lambda r:sum(r['precheck'].values())+r['score']*.22))
   b=result.index(outer[0])
   if result[a].get('header')==result[b].get('header'):
    result[a],result[b]=result[b],result[a]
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
 import attribution
 z.update(attribution.after(r))
 if a and '|' in s and not r.get('multi') and sites(s):
  m=re.search(r'\bn\s*=\s*(\d{2,}(?:,\d{3})*)\b',s,re.I)
  if m and re.search(r'(?<!\d)'+m[1].replace(',','')+r'(?!\d)',re.sub(r'(?<=\d),(?=\d{3}\b)','',a)):
   if sites(a) and sites(s).isdisjoint(sites(a)):z['研究地点待比对']=18
   elif not sites(a) and '可能有全文' in z:z['样本相同地点缺口']=8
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
   return (bool(guarded(z)),sum(z.values())+20*int('物种名待核' in z and '对象未对齐' in z))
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
  x['protect']=guarded(x['review_signals'])
 left=list(pool);out=[]
 while left and len(out)<n:
  def score(x):
   penalty=0
   for p in out:
    if p.get('header')==x.get('header') and link_risk(p) and link_risk(x):penalty+=30
    elif p.get('header') and p['header']==x.get('header'):penalty+=3
   return x['review_score']-penalty
  eligible=[x for x in left if x['initial'] or sum(not y['initial'] for y in out)<max(1,n//2)]
  if not eligible:break
  best=max(eligible,key=lambda x:(bool(x['protect']),x['initial'] if x['protect'] else False,score(x)))
  out.append(best);left.remove(best)
 from replace_guard import refine
 out=refine(pool,out)
 for x in pool:
  x['selected']=x in out
  x['selection_reason']=('保留具体风险' if x['protect'] else '按综合分入选') if x in out else ('受补查名额或更高风险限制' if x['protect'] else '未进深查')
 return out
def lock(pool,chosen,p):
 p=Path(p);keys=[x['ref'] for x in chosen]
 assert len(set(keys))==len(keys) and set(keys)<={x['ref'] for x in pool}
 payload=dict(first=[x['ref'] for x in pool if x['initial']],final=keys,screened=len(pool),chars=sum(len((x.get('record') or {}).get('abstractText') or '') for x in pool))
 if p.exists() and json.loads(p.read_bytes())!=payload:raise ValueError('来源已锁定，禁止看过正文再换题')
 p.write_text(json.dumps(payload,ensure_ascii=False,indent=1),'utf8')
 return payload
