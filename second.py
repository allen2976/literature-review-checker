from resolve import routes,verify
from checks import checklist,require
"""Build a field-specific second reading from verified text. No automatic verdicts."""
from pathlib import Path
import re,json,hashlib,unicodedata
from fields import probe_terms
def norm(s):
 return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',s).lower())
def link_risk(row):
 c=row['claim'];a=row['reference']['citation']
 name=re.search(r'\b([A-ZÀ-ÖØ-Þ][\w’-]{2,})\s+et\s+al\b',c[:150])
 if not name or not a or '|' not in c or row.get('multi') or len(re.findall(r'et\s+al\b',c,re.I))>1:return 0
 surname=row['reference'].get('first_author')
 if surname:return 27 if norm(name[1])!=norm(surname) else 0
 return 16 if not norm(a).lstrip('0123456789').startswith(norm(name[1])) else 0
def priority(r):
 s=r['claim'];ref=r['reference']
 w=link_risk(r)
 if not (ref.get('pmcid') or ref.get('pmid')):w-=9
 if '|' in s:
  if re.search(r'\d.{0,10}(?:±|%|\bCI\b|[\d.]+\s*[,–-]\s*\d)',s):w+=4
  if re.search('age|female|sample|sex|participants|follow.up|outcome|performance',r['header'],re.I):w+=5
 if re.search(r'\b(?:OR|HR|RR|AUROC|F1|sensitivity|accuracy|precision)\b',s) and re.search(r'\d\.\d+|\d%',s):w+=4
 return w
def stems(s):
 return set(re.findall(r'[a-z]{4,}',s.lower()))-set('from were after than their with during also under into study that have this between reported'.split())
def values(s):
 return set(re.findall(r'(?<![\w.])(?:\d+\.\d+|\d{2,})(?![\w.])',re.sub(r'(?<=\d),(?=\d{3}\b)','',s)))
def focus(row,lines):
 claim=row['claim'];head=row.get('header','')
 fields=[part.strip() for part in claim.split('|') if part.strip()]
 if len(fields)==1:fields=re.split(r';\s+|,\s+(?=whereas|but|while)',claim)
 terms=stems(head+' '+claim)
 records=[]
 for n,s in enumerate(lines,1):
  for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])',s):
   words=stems(sentence);nums=values(sentence)
   records.append((n,sentence,words,nums,len(terms&words)))
 def locate(field):
  kw=stems(field);ns=values(field)
  def weight(x):
   return (min(x[4],5)+3*len(kw&x[2])+sum(9 if '.' in u else 4 for u in ns&x[3])+int('|' in x[1]))/(1+len(x[1])/1800)
  top=sorted(records,key=weight,reverse=True)
  result=[];used=set()
  for x in top:
   if x[0] in used or weight(x)<=0:continue
   used.add(x[0]);result.append([x[0],x[1][:450]])
   if len(result)==2:break
  return dict(target=field,read=result)
 sliced=[locate(f) for f in fields if len(f)>1]
 from units import alerts
 return dict(routes=routes(row,lines),checks=checklist(row,lines),signals=alerts(row,lines),ref=row['ref'],at=row['at'],claim=claim,header=head,fields=sliced,quantitative=probe_terms(claim,lines)['comparisons'],link_warning=bool(link_risk(row)),retrieval=row.get('retrieval'),paper=row.get('paper'))
def build(rows,base):
 cards=[]
 for r in rows:
  if r.get('paper'):
   p=base/r['paper']
   if p.parent!=base or hashlib.sha256(p.read_bytes()).hexdigest()!=r['paper_sha']:raise ValueError('正文校验失败')
   lines=p.read_text('utf8').splitlines()
  elif r.get('retrieval') in ('标识冲突','题名冲突'):lines=[]
  else:lines=[r.get('record',{}).get('abstractText') or '']
  from field_locator import table_index
  card=focus(r,lines)
  card['table_index']=table_index(r,base,lines)
  cards.append(card)
 return cards
def check_statistic(row,decision):
 """Prevent changing a matching median vector to means or vice versa."""
 if decision.get('verdict')!='错引':return
 abstract=(row.get('record') or {}).get('abstractText') or ''
 field=decision.get('checked') or decision.get('target') or ''
 if '|' not in field or not abstract:return
 from decimal import Decimal
 from collections import Counter
 def fractions(s):
  for number,percent in re.findall(r'(?<![\w.])(\d+(?:\.\d+)?)\s*(%?)',s):
   value=Decimal(number)/(100 if percent else 1)
   if 0<value<1:yield value
 values=Counter(fractions(field))
 if len(values)<2:return
 edit=decision.get('fix','')+' '+decision.get('actual','')
 types=(r'\bmedian\b|中位数',r'\bmean\b|平均|均值')
 for source,other in (types,types[::-1]):
  if not re.search(other,edit,re.I):continue
  if re.search(other,row.get('header',''),re.I) and not re.search(source,row.get('header',''),re.I):continue
  clean=re.sub(r'\bvs\.', 'vs', abstract, flags=re.I)
  for text in re.split(r'(?<=[.!?])\s+|[。；;]',clean):
   if re.search(source,text,re.I) and not re.search(other,text,re.I) and not values-Counter(fractions(text)):
    raise ValueError(str(row['ref'])+' 原数列与摘要另一统计口径相符。核实表头、对象和均值/中位数，不能直接替换。未能区分时保留原数并标待核。')

def guard(rows,decisions,base):
 byref={r['ref']:r for r in rows}
 if len(rows)!=len(decisions) or set(byref)!={x['ref'] for x in decisions}:raise ValueError('逐项填写，不能遗漏或重复')
 for x in decisions:
  r=byref[x['ref']]
  check_statistic(r,x)
  if not r.get('paper'):
   verify(r,x,[] if r.get('retrieval') in ('标识冲突','题名冲突') else [r.get('record',{}).get('abstractText') or ''])
   require(r,[] if r.get('retrieval') in ('标识冲突','题名冲突') else [r.get('record',{}).get('abstractText') or ''],x)
   continue
  lines=(base/r['paper']).read_text('utf8').splitlines()
  verify(r,x,lines)
  require(r,lines,x)
  if not x.get('checked') or x['checked'] not in x['claim']:raise ValueError('指出核查原句中的具体字段')
  if not x.get('actual') or not x.get('lines') or not all(type(i)==int and 1<=i<=len(lines) for i in x['lines']):raise ValueError('记录原文实际对象与有效行号')
  if x['verdict']=='待核' and not (x.get('gap') and x.get('retry')):raise ValueError('写明缺的字段和第二次查找的位置')
  if x['verdict']=='错引' and not x.get('fix'):raise ValueError('缺最小修订')
if __name__=='__main__':
 import sys
 p=Path(sys.argv[1])
 guard(json.loads(p.read_bytes()),json.loads(Path(sys.argv[2]).read_bytes()),p.parent.parent)
 print('OK')
