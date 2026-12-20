"""Field review obligations, not automatic claims of error."""
import re
def checklist(row,lines):
 out=[]
 seen=set()
 for loc in [row,*row.get('other_occurrences',[])]:
  text=loc['claim'];head=loc.get('header','')
  if '|' not in text or loc.get('multi'):continue
  parts=[x.strip() for x in text.split('|')]
  def add(tag,field,pattern):
   key=(tag,field,loc['at'])
   if key in seen:return
   seen.add(key)
   examples=[]
   for n,line in enumerate(lines,1):
    m=re.search(pattern,line,re.I)
    if m:
     examples.append([n,line[max(m.start()-95,0):m.end()+120]])
     if len(examples)>=3:break
   out.append(dict(id=len(out)+1,at=loc['at'],field=field,header=head,question=tag,examples=examples))
  if re.search(r'\bstudies\b|\btrials?\b|no\.? of RCT|number of RCT|\btotal RCTs?\b|\bk\b\s*n\b',head,re.I):
   cells=[x for x in parts if re.fullmatch(r'\d{1,3}(?:\s*\([^|]{1,24}\))?',x)]
   if cells:add('区分总研究数、当前结局研究数与样本人数',' | '.join(cells[:4]),r'\b\d+\s*(?:studies|trials|RCTs|articles)\b|\b\d{1,3}\s*\|\s*\d+\s*\|')
  for item in parts:
   m=re.search(r'\b(?:nonagenarians?|octogenarians?|centenarians?|teenagers?|adolescents?|preterm infants?|healthy (?:volunteers|subjects|adults)|postmenopausal women)\b',item,re.I)
   if m:add('对象限定与分组、年龄范围是否相符',item,r'aged?\b.{0,40}\d|\d+(?:\.\d+)?\s*(?:years|±)|exclusion criteria')
   for pct in re.findall(r'(?<!\d)\d{1,3}\.\d+\s*%',item):
    add('同一个百分数的指标、方向和分母',pct,r'(?<![\d.])'+re.escape(pct.rstrip('% ').strip())+r'\s*%')
 return out
def require(row,lines,decision):
 entries=checklist(row,lines)
 if not entries:return
 checks=decision.get('checks',[])
 if len(entries)!=len(checks) or {e['id'] for e in entries}!={x['id'] for x in checks}:raise ValueError('须逐个填写复判清单')
 for x in checks:
  if x.get('state') not in ('支持','待核','错引') or not str(x.get('basis') or '').strip():raise ValueError('逐字段说明证据或缺口')
  if x['state']!='待核' and (not x.get('quote') or not any(x['quote'] in s for s in lines)):raise ValueError('回填可定位的证据原句')
 if any(x['state']=='错引' for x in checks) and decision['verdict']!='错引':raise ValueError('不能遗漏有明确证据的局部错引')
 if any(x['state']=='待核' for x in checks) and decision['verdict']=='支持':raise ValueError('存在未核字段，请缩小范围并标注待核')
