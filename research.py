"""Agent tool. Each question uses an empty working directory."""
import json,sys,re,hashlib,zipfile,datetime,unicodedata
from pathlib import Path as P
from collections import Counter
from review import convert
import resume as recovery
def write(n,v):
 P(n).write_text(json.dumps(v,ensure_ascii=False,indent=1),encoding='utf8')
def read(n):return json.loads(P(n).read_bytes())
def need(ok,msg):
 if not ok:raise ValueError(msg)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(x):return ' '.join(unicodedata.normalize('NFKC',x).casefold().split())
def digits(x):return re.sub(r'(?<=\d),(?=\d{3}(?:[.,]\d|\b))','',norm(x).replace('−','-'))
def numbers(x):return Counter(Decimal(v) for v in re.findall(r'(?<!\d)-?\d+(?:\.\d+)?',digits(x)))
from decimal import Decimal
NUM=r'-?\d+(?:\.\d+)?'
UNIT=r'(?:%|‰|(?:(?:[num]?g|kg)/(?:ml|l|m3|g|kg|mg)|items/(?:100g|kg|g|m3|l)|ppm|ppb|mm|cm|km|um|nm|ms|mg|ug|ng|ml|kg|kpa|mpa|hz|khz|mhz|m/s|ghz|fps|g|m|l|s)(?![a-z0-9/]))'
PAIR=re.compile(rf'(?<![\d.])({NUM})\s*({UNIT})?\s*±\s*({NUM})\s*({UNIT})')
SINGLE=re.compile(rf'(?<![\d.])({NUM})\s*({UNIT})')
def unit_text(x):
 return re.sub(r'\s*/\s*','/',digits(x).replace('μ','u'))
def unit_id(x):
 u=unit_text(x)
 return '%' if re.sub(r'[\s()]','',u) in ('%w/w','w/w%') else u
def measures(x):
 """Return (central, uncertainty or None, unit, explicit w/w)."""
 s=re.sub(r'(?<=g)/(?:尾|袋|只|株|个|头|盆|颗|片)(?![a-z0-9/])', '', unit_text(x))
 def ww(m):
  return bool(re.match(r'\s*[(\[]?\s*w/w(?![a-z])',m.string[m.end():]))
 for m in PAIR.finditer(s):
  v,a,e,b=m.groups()
  need(not a or a==b,'mixed ± units')
  yield Decimal(v),Decimal(e),b,ww(m)
 for m in SINGLE.finditer(PAIR.sub(' ',s)):
  yield Decimal(m[1]),None,m[2],ww(m)
def quantities(x):
 return {(v,u) for n,e,u,_ in measures(x) for v in (n,e) if v is not None}
def check_units(claim,quote,text):
 need(len(claim) in (3,4),'invalid claim fields')
 counters=set(re.findall(r'(?<=g)/(尾|袋|只|株|个|头|盆|颗|片)',unit_text(text)))
 need(len(counters)<=1,'mixed reporting bases')
 if counters and len(claim)==4:
  for _,a,b in claim[3]:
   if a in ('g','kg','mg','ug','ng') and b in ('g','kg','mg','ug','ng'):
    for u in (a,b):
     need(re.search(r'(?<![a-z])'+u+'/'+next(iter(counters)),unit_text(text)),'retain reporting basis')
 for basis in re.findall(r'(?<![a-z])[wv]/[wv](?![a-z])',unit_text(text)):
  need(basis in unit_text(quote),'unsupported fraction basis')
 source=list(measures(quote));dest=list(measures(text))
 valid={(n,e,u) for n,e,u,_ in source}
 converted={}
 for x,a,b in claim[3] if len(claim)==4 else []:
  need(re.fullmatch(NUM,str(x)),'invalid conversion input')
  v=Decimal(str(x));u=unit_id(a);w=unit_id(b)
  matches=[r for r in source if r[2]==u and v in r[:2]]
  need(matches and u!=w,'unit source or target')
  if u=='%':
   conditional=(w=='g/kg' and '若按质量分数' in text and '原段未明确' in text
                and re.search(r'proximate composition',quote,re.I)
                and re.search(r'crude (?:protein|lipid|fat)',quote,re.I)
                and not re.search(r'[wv]/v|v/w|volume|yield|inhibition|reduction|increase|decrease',quote,re.I))
   need(w in ('mg/g','g/kg') and (all(r[3] for r in matches) or conditional),'explicit w/w required')
   a='%w/w'
  need(w!='%','use explicit w/w source only')
  y=Decimal(convert(str(x),a,b))
  need(any(t==w and y in (n,e) for n,e,t,_ in dest),'incorrect or missing converted value')
  converted[v,u,w]=y
 for n,e,u,basis in source:
  for v,a,b in converted:
   if a!=u or v not in (n,e):continue
   need((n,u,b) in converted and (e is None or (e,u,b) in converted),'convert both members of ±')
   result=converted[n,u,b],converted.get((e,u,b)),b
   need(any(r[:3]==result for r in dest),'conversion pairing mismatch')
   valid.add(result)
 for n,e,u,basis in dest:
  need((n,e,u) in valid,'number/unit or uncertainty mismatch')
  if u=='%' and basis:
   need((n,e,u,True) in source,'unsupported w/w')
 return converted
def discover(question,*queries,routes=None):
 from search import search,route
 need(not P('study.json').exists(),'use a new directory')
 records={};seen=set();log=[];cache={}
 if routes is None:routes=[]
 # Never use the user's question as network keywords.
 for q in queries or ['']:
  entry=dict(query=q,attempts=[]);routes.append(entry)
  try:
   keywords,source=route(q)
   entry['requested']=source
   items=list(search(keywords,9,source=source,cache=cache,trace=entry['attempts']))
  except Exception as e:
   entry['error']=str(e);log.append([q,str(e)]);continue
  start=len(records)
  log.append([q,len(items)])
  for item in items:
   keys={norm(str(item['id'])),re.sub(r'\W','',norm(item['title']))}
   if keys&seen or not item.get('abstract'):continue
   seen.update(keys);records['R'+str(len(records)+1)]=item
  entry.update(returned=len(items),added=len(records)-start)
 need(records,'No accessible records '+str(log))
 write('study.json',dict(question=question,queries=log,routes=routes,date=now(),records=records))
 present(read('study.json'),'title')
def present(study,field):
 from retrieval import display
 t=study['records']
 topic=study['question']+' '+' '.join(q.split('::')[-1] for q,n in study.get('queries',[]) if isinstance(n,int) and n)
 for k in display(t,topic,field):print(k,t[k][field])
def verify_initial(before=False):
 log=P('runs.jsonl')
 if not log.exists():return
 prior=[json.loads(line) for line in log.read_bytes().splitlines() if line.strip()]
 picks=[r['cmd'][2:] for r in prior if r.get('exit')==0 and r.get('cmd',[])[1:2]==['pick']]
 if before:
  need(not picks,'已完成题名初选，不得重写。复筛结果用 open 登记并说明变动。')
 elif picks or any(r.get('cmd',[])[1:2]==['find'] and r.get('exit')==0 for r in prior):
  need(len(picks)==1 and read('initial.json')['ids']==picks[0],'初选与首次命令不一致，保留现场并报告异常')

def pick(*ids):
 verify_initial(before=True)
 t=read('study.json')['records']
 need(ids and len(ids)==len(set(ids)) and set(ids)<=set(t),'bad picks')
 with P('initial.json').open('x') as f:json.dump(dict(ids=ids,sha=sha(P('study.json').read_bytes())),f)
 present(read('study.json'),'abstract')
def acquire(*,state=None,continuing=False):
 verify_initial()
 from search import fetch
 from reader import parse
 from source_guard import verify
 t=read('study.json')['records'];choices=read('screen.json') if continuing else json.load(sys.stdin)
 need(sha(P('study.json').read_bytes())==read('initial.json')['sha'],'inputs changed')
 need(set(choices)==set(t) and all(isinstance(x,list) and len(x)==2 and x[0] in ['I','E','U'] and x[1].strip() for x in choices.values()),'one decision and reason per record')
 if not continuing:
  write('screen.json',choices)
  if state is not None:recovery.record(state,'opening','screen.json')
 out={}
 pending=[k for k,(lab,_) in choices.items() if lab=='I' and not (continuing and k in state['saved'])]
 futures={}
 if len(pending)==2 and all(re.fullmatch(r'PMC\d+',t[k]['id']) for k in pending):
  from concurrent.futures import ThreadPoolExecutor
  with ThreadPoolExecutor(max_workers=2) as pool:
   futures={k:pool.submit(fetch,t[k]) for k in pending}
 for k,(label,_) in choices.items():
  if label!='I':continue
  if continuing and k in state['saved']:
   out[k]=state['saved'][k]
   continue
  try:
   data,kind=futures[k].result() if k in futures else fetch(t[k])
   rows=parse(data,kind)
   need(kind in ['pdf','xml'] and rows,'no full text')
   need(sum(len(r['text']) for r in rows)>1200,'short text')
   identity=verify(t[k],data,kind,rows)
   p=k+'.'+kind;P(p).write_bytes(data);write(k+'.json',rows)
   out[k]=dict(file=p,digest=sha(data),segments=len(rows),textsha=sha(P(k+'.json').read_bytes()),identity=identity)
  except Exception as e:out[k]={'missing':str(e)}
  recovery.checkpoint_file(state,k,out[k])
 write('full.json',out)
 if state is not None:recovery.record(state,'ready','full.json')
 from stage_help import guidance,task_context
 for key,meta in out.items():
  if 'missing' in meta:print(key,'全文缺失',meta['missing'])
  else:print(key,'共',len(pages(key,meta)),'批。首批命令 python3 research.py read',key,'1 compact')
 print(guidance(task_context(read('study.json')['question'])))
def reopen(state,log):
 recovery.restart(state)
 stage=state['stage']
 log['recovery']=dict(stage=stage,epoch=state['epoch'],reused=list(state['saved']),read_credit=0)
 if stage in ('find','pick'):
  field='title' if stage=='find' else 'abstract'
  print('Next:', 'pick' if stage=='find' else 'open')
  present(read('study.json'),field)
 else:
  if stage=='opening' or any('missing' in m for m in read('full.json').values()):
   acquire(state=state,continuing=True)
  print('Read all parts again from part 1:',list(read('full.json')))
def pages(k,meta):
 need(meta['digest']==sha(P(meta['file']).read_bytes()) and meta['textsha']==sha(P(k+'.json').read_bytes()),'source changed')
 rows=read(k+'.json');batches=[];buf=''
 for i,r in enumerate(rows,1):
  line=f"{k}.{i} {r['page'] or '-'} {r['section']} | {r['text']}\n"
  if buf and len(buf)+len(line)>11000:batches.append(buf);buf=''
  buf+=line
 return batches+[buf]
def show(k,start='1',mode=None,limit=None,*,log=None):
 seq=pages(k,read('full.json')[k]);i=int(start)
 need(1<=i<=len(seq),'bad part')
 need(mode in (None,'batch','compact'),'use read R1 1 compact [character_limit]')
 if mode=='compact':from compact_read import render
 cap=int(limit) if limit is not None else 22080
 need(1<=cap<=24000,'batch limit must be 1..24000 characters')
 # Size the actual display, retaining original per-part receipts below.
 frames=[];size=0
 for n in range(i,len(seq)+1):
  frame=render(seq,[n]) if mode=='compact' else seq[n-1]+f' Part {n}/{len(seq)}\n'
  if mode and size+len(frame)>cap:break
  frames.append(frame);size+=len(frame)
  if not mode:break
 need(frames,f'Part {i} exceeds budget; use a larger verified output window or single read with visible footer')
 output=''.join(frames)
 need(sys.stdout.write(output)==size,'incomplete stdout; reread')
 sys.stdout.flush()
 indices=list(range(i,i+len(frames)))
 with P('shown.txt').open('a') as f:
  for n in indices:f.write(f'{k}.{n} {sha(seq[n-1].encode())}\n')
 if log is not None:log.update(parts=indices,characters=size,output_sha=sha(output.encode()))
def mass_table(rows,k,i):
 section=rows[k][i-1]['section'] or ''
 if not re.fullmatch(r'(?:Table|表)\s*\d+[a-z]?',section,re.I):return '',[]
 cells=rows[k][i-1]['text'].split('|')
 if len(cells)<2:return '',[]
 # Only a table-wide mass basis with a labelled final mean column.
 prior=[]
 for j in range(i-2,max(-1,i-42),-1):
  r=rows[k][j]
  if r['section']!=section:break
  s=r['text']
  if re.search(r'v/v|w/v|v/w|(?:mg|g|kg|ug|mol|ml)\s*/|mg\s|mmol|ppm',s,re.I):return '',[]
  if '|' in s:
   if len(s.split('|'))!=len(cells):return '',[]
   if re.fullmatch(r'(?:average|mean|平均值?)',s.split('|')[-1].strip(),re.I):prior.append(f'{k}.{j+1}')
   continue
  if len(prior)!=1 or not re.search(r'%\s*[,;(]?\s*w/w\b',s,re.I):return '',[]
  avg=cells[-1].strip()
  if not re.fullmatch(r'\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?',avg):return '',[]
  return avg+' % w/w',[f'{k}.{j+1}',prior[0]]
 return '',[]

def validate(claim,rows):
 if len(claim)==2:claim=[claim[0],'',claim[1]]
 ref,quote,text=claim[:3];k,num=ref.split('.');i=int(num)
 need(k in rows and 1<=i<=len(rows[k]),'unknown locator '+ref)
 r=rows[k][i-1]
 auto=quote==''
 if auto:quote=r['text']
 need(len(norm(quote))>=12 and norm(quote) in norm(r['text']),'quote mismatch '+ref)
 need(not re.search(r'abstract|摘要|references|bibliography',r['section'] or '',re.I),'use body '+ref)
 need(text.strip() and not re.search(r'[\r\n]|\[[^\]]*\]',text),'one plain assertion')
 allowed=numbers(quote)
 context,headers='',[]
 if '±' in quote and 'bag' in quote and '|' not in quote:
  from series_evidence import aligned_context
  context=aligned_context(quote,text)
 if auto and '|' in quote:
  from table_evidence import table_facts
  context,headers=table_facts(rows,ref)
  if not context:context,headers=mass_table(rows,k,i)
  labels=unit_text(' '.join(rows[k][int(h.split('.')[1])-1]['text'] for h in headers))
  if re.search(r'\bbag\b|/bag|每袋',labels):
   need(not re.search(r'(?:每|/)(尾|只|株|个|头|盆|颗|片)',text),'per bag basis changed')
 converted=check_units(claim,quote+' '+context,text)
 for v in converted.values():allowed.update(numbers(format(v,'f')))
 need(not (numbers(text)-allowed),'unsupported number '+ref)
 result=dict(ref=ref,source=k,page=r['page'],section=r['section'],quote=quote,text=text)
 if headers:result['headers']=headers
 return result
EXCEPTION=re.compile(r'\b(?:no significant|not (?:statistically )?significant|non[- ]?significant|unaffected|unchanged|no effect|did not (?:change|differ)|except for)\b|不显著|无显著|未受影响',re.I)
LIMIT=re.compile(r'不显著|未达显著|无显著|没有显著|未见显著|未受影响|无影响|未改变|不变|无变化|例外|除外|未显著|不受影响|未发现显著')
TREND=re.compile(r'下降|上升|降低|减少|增加|提高|抑制|增强|升高|改善|显著|减弱')
ABSOLUTE=re.compile(r'(?:均|一律|始终|全都|无一例外|全部)(?:会|有|呈|发生|受到|表现为|显著|明显|持续|了|出){0,4}(?:显著|下降|上升|降低|减少|增加|提高|抑制|增强|升高|改善|减弱)')
CODE=re.compile(r'(?<![A-Za-z0-9])[A-Z]{1,2}\d{1,2}(?![A-Za-z0-9])')
def reporting_limit(text,where):
 # A missing breakdown in the retrieved text says nothing about unseen supplements.
 for part in re.split(r'[。；\n]',text):
  if not re.search(r'(?:未|没有)(?:单独|分别|分组|另行|明确|具体|分开)?(?:报告|提供|列出|给出|披露|呈现|展示|说明|见)',part):continue
  need(re.search('正文|所查|所读|所引|已查|已读|可见部分|该段|此段|该表|本表|所获|所示|现有材料|当前材料|可获取',part) and not re.search('全篇|全文均|整篇|从未',part),where+' 缺报限于所查正文或表格，补充材料待核')
  need(not re.search('(?:故|表明|因此|说明|证明|所以|可见|即|意味着).{0,10}(?:不存在|无效|无差异|相同|没有差异|没有效果)',part),where+' 未报告不能作为否定证据')
def scope_checks(rows,evidence,synthesis):
 """Cross-check local exceptions and treatment definitions before publishing."""
 errors=[];exceptions={}
 for i,x in enumerate(evidence,1):
  ref=x['ref'];k=x['source'];text=x['text'];quote=x['quote']
  body=rows[k][int(ref.split('.')[1])-1]['text']
  same=[e for e in evidence if e['source']==k]
  try:reporting_limit(text,ref)
  except ValueError as err:errors.append(str(err))
  if EXCEPTION.search(quote) and '显著' in text and not LIMIT.search(text) and not re.search(r'\bsignificant(?:ly)?\b',EXCEPTION.sub('',quote),re.I):
   errors.append(ref+' 引句有不显著或未受影响表述，请核对方向、拆分引用')
  broad=ABSOLUTE.search(text) or re.search('总体|整体|随.{1,16}(?:升高|增强|增加|降低|加大)',text)
  if broad and TREND.search(text) and EXCEPTION.search(body):
   linked={j for j,e in enumerate(evidence,1) if e['ref']==ref and EXCEPTION.search(e['quote']) and LIMIT.search(e['text'])}
   exceptions[i]=linked
   if (ABSOLUTE.search(text) and not LIMIT.search(text)) or not linked:
    errors.append(ref+' 同段有例外，请限定总体趋势并另引同段不显著或未受影响的条件')
  for code in set(CODE.findall(text)):
   if not re.search('处理|浓度|剂量|盐度|温度|湿度|水平|施用|条件|干预|对照|暴露|梯度',text):continue
   # Only trigger for codes defined alongside a measured level in the same paper.
   def levels(s):
    vals=set()
    for match in re.finditer(rf'(?<![A-Za-z0-9]){code}(?![A-Za-z0-9])',s):
     left=s[:match.start()];right=s[match.end():]
     before=re.search(rf'({NUM})\s*({UNIT})(?:\s*\([^()]*\))?\s*[(（]\s*$',left,re.I)
     after=re.match(rf'\s*(?:对应|为|代表|即|=|:|：|\(|（|at|was|is)\s*({NUM})\s*({UNIT})',right,re.I)
     if before or after:
      m=before or after;vals.add((Decimal(m[1]),unit_id(m[2])))
    return vals
   defs=[(n,levels(r['text'])) for n,r in enumerate(rows[k],1) if code in r['text'] and not re.search(r'abstract|摘要|references',r['section'] or '',re.I)]
   defs=[(n,v) for n,v in defs if v]
   if defs and not any(levels(e['text']) & levels(e['quote']) for e in same):
    errors.append(f'{ref} 补引处理定义，如 {k}.{defs[0][0]} 中的 {code} 对应数值与原单位，单列“{code} 对应 …”')
 for text,indices in synthesis:
  try:reporting_limit(text,'综合判断')
  except ValueError as err:errors.append(str(err))
  for i in indices:
   if i in exceptions and TREND.search(text) and (ABSOLUTE.search(text) or re.search('总体|整体|一概|所有|普遍',text)):
    if not (exceptions[i].intersection(indices) and LIMIT.search(text)) or ABSOLUTE.search(text):
     errors.append(f'综合判断第{i}条涉及例外，须明确限定并同时引用例外条目')
 need(not errors,'\n'.join(dict.fromkeys(errors)))
def change(evidence,a,b,x,y,u):
 need(type(a)==type(b)==int and 0<a<=len(evidence) and 0<b<=len(evidence) and a!=b,'two distinct facts required')
 left,right=evidence[a-1],evidence[b-1]
 need(left['source']==right['source'],'same paper only')
 need(re.fullmatch(r'[a-zA-Zμµ]+(?:/[a-zA-Z尾袋只株个头盆颗片]+)?',u),'explicit unit required')
 for row,n in ((left,x),(right,y)):
  need(re.fullmatch(NUM,str(n)) and Decimal(str(n))>0,'positive means only')
  need(re.search(r'(?<![\d.±-])'+re.escape(str(n))+r'(?:±'+NUM+r')?'+re.escape(u)+r'(?![a-zA-Z/])',re.sub(r'\s+','',row['text'])),'original mean and unit required')
 rate=(Decimal(str(y))/Decimal(str(x))-1)*100
 return f"按第{a}条为基准，第{b}条的相对变化为{rate:+.2f}%（{x}→{y} {u}）。"
def seal():
 import revise
 raw=revise.prepare(sys.stdin.read())
 try:
  result=validate_draft(raw)
 except (ValueError,TypeError,KeyError,IndexError,AssertionError,SystemExit):
  revise.remember(raw)
  raise
 revise.CACHE.unlink(missing_ok=True)
 return result

def body_budget(question,claims,derived,summary):
 counts=[sum(len(''.join(s.split())) for s in group) for group in (claims,derived,summary)]
 sources=[question]
 if P('TASK.md').is_file() and not P('TASK.md').is_symlink():
  sources.append(P('TASK.md').read_text(encoding='utf8')[:4096])
 limits=[int(m) for source in sources for m in re.findall(r'(?:不超过|上限为?|至多)\s*([1-9]\d{0,5})\s*非空白字符',source)]
 n=sum(counts)
 if limits:
  limit=min(limits)
  need(n<=limit,f'正文{n}/{limit}，事实{counts[0]}、推导{counts[1]}、综合{counts[2]}。至少压缩{n-limit}字符，先删综合里的重复方法，保留数值、统计限定和比较方向。')
 return n

def validate_draft(raw):
 verify_initial()
 from entry import parse
 t=read('study.json');src=read('full.json');rows={}
 single=t['question'].startswith('核查说法：')
 data=parse(raw,1 if single else 6)
 if single:need('checks' in data,'请对原说法给一条判断')
 need(P('shown.txt').exists(),'unread full texts')
 shown=set(P('shown.txt').read_text().splitlines())
 need(read('initial.json')['sha']==sha(P('study.json').read_bytes()),'study changed')
 batches={}
 for k,m in src.items():
  if 'missing' in m:continue
  batches[k]=pages(k,m)
  for i,b in enumerate(batches[k],1):need(f'{k}.{i} {sha(b.encode())}' in shown,'unread part '+k+'.'+str(i))
  rows[k]=read(k+'.json')
 need(len(rows)>=2,'insufficient full texts')
 import transition
 trace=transition.check(batches)
 evidence=[];errors=[]
 for j,c in enumerate(data['claims'],1):
  try:evidence.append(validate(c,rows))
  except (TypeError,ValueError,KeyError,IndexError) as exc:errors.append(f'事实{j} {exc}')
 if 'checks' in data:
  checks=data['checks']
  need(len(checks)==(1 if single else 6) and all(len(x)==2 and x[0] in ('T','F','U') and x[1] for x in checks),'判断数量或理由有误')
  if single and checks[0][0]!='U':
   refs=set(re.findall(r'R[1-9]\d*\.[1-9]\d*',checks[0][1]))
   need(refs and refs<={e['ref'] for e in evidence},'请引用已核对的正文事实段号')
   from verdict import _MISSING
   need(not _MISSING.search(checks[0][1]),'将缺报与直接证据分开，缺报本身不能作肯定或否定依据')
  from verdict import check_verdicts
  try:check_verdicts(checks)
  except ValueError as exc:errors.append(str(exc))
 need(not errors,'\n'.join(errors))
 need({x['source'] for x in evidence}==set(rows),'missing paper')
 lines=['# '+t['question'],'','## 正文依据']
 for j,e in enumerate(evidence,1):lines.append(f"{j}. {e['text']} [{e['ref']}]")
 lines+=['','## 综合判断']
 start_derived=len(lines)
 if data.get('intersections'):
  from derived import derive
  for spec in data['intersections']:
   lines.append(derive(spec,evidence))
 for a,b,x,y,u in data.get('changes',[]):
  lines.append(change(evidence,a,b,x,y,u))
 body_budget(t['question'],[e['text'] for e in evidence],lines[start_derived:],[s for s,_ in data['synthesis']])
 for text,indices in data['synthesis']:
  need(indices and all(type(i)==int and 1<=i<=len(evidence) for i in indices),'bad reference')
  from synthesis_check import check
  check(text,indices,evidence)
  cited=' '.join(evidence[i-1]['text'] for i in indices)
  def known(m):return '' if m.group() in cited else m.group()
  extra=numbers(re.sub(r'[A-Za-z]+\d+[\w-]*',known,text,flags=re.ASCII))
  need(not extra,'compare without adding new numbers: 综合判断中请移除 '+','.join(map(str,extra))+'，引用序号只放在数组里。原始数值放 claims，交集与宽度用 intersections，相对变化用 changes。')
  lines.append(text+'（依据第'+ '、'.join(map(str,indices))+'条）')
 need(data['synthesis'],'missing synthesis')
 scope_checks(rows,evidence,data['synthesis'])
 if 'checks' in data:
  write('judgments.json',checks)
  lines+=['','## 逐条判断与依据']
  labels={'T':'支持','F':'有直接反证','U':'证据不足'}
  for i,(label,reason) in enumerate(checks,1):
   lines.append(f'{i}. **{labels[label]}**　{reason}')
 lines+=['','## 文献与限制']
 for k,m in src.items():
  v=t['records'][k];lines.append(f"- {k} {v['title']} ({v['year']}) {v['url']} "+('未获取全文，未用作依据' if 'missing' in m else ''))
 lines.append('仅涵盖本次检索和可解析的正文。引句匹配与数值核对不保证语义正确，图像、公式与缺报项需回查。')
 from evidence_map import build
 index=build(t['records'],rows,evidence,data['synthesis'])
 from claim_review import panel
 lines.insert(1,panel(t['records'],rows,evidence,data['synthesis'],data.get('checks',[])))
 if single:lines.insert(1,'**核查结果　'+labels[checks[0][0]]+'**　详见逐条判断与依据。')
 P('证据索引.md').write_text(index,encoding='utf8')
 write('阅读核查.json',trace)
 write('evidence.json',evidence);P('review.md').write_text('\n\n'.join(lines),encoding='utf8')
 return 'checks' in data
def main():
 cmd,*args=sys.argv[1:];log=dict(start=now(),cmd=sys.argv,exit=1,version='question-2',code=sha(P(__file__).read_bytes()))
 offset=len(getattr(sys.modules.get('search'),'LOG',[]))
 try:
  if cmd=='find':
   need(not recovery.STATE.exists(),'checkpoint exists; use a new directory')
   log['routes']=[]
   judgments=discover(*args,routes=log['routes'])
   state=recovery.begin(args)
  else:
   state=recovery.load(cmd,args)
   if cmd=='resume':judgments=reopen(state,log)
   elif cmd=='open':judgments=acquire(*args,state=state)
   elif cmd=='read':judgments=show(*args,log=log)
   else:judgments=dict(pick=pick,seal=seal)[cmd](*args)
   if cmd=='seal':
    from screen_report import write_screen_report
    write_screen_report()
   if state is not None and cmd=='pick':recovery.record(state,'pick','initial.json')
   if state is not None and cmd=='read':
    state['shown']=recovery.shown_hash();recovery.save(state)
  log['recovery_enabled']=state is not None
  if state is not None:log.update(task=state['task'],epoch=state['epoch'])
  log['exit']=0
 finally:
  log['end']=now()
  log['requests']=getattr(sys.modules.get('search'),'LOG',[])[offset:]
  if log['exit']:log['error']=str(sys.exc_info()[1])
  log['scripts']={p.name:sha(p.read_bytes()) for p in P(__file__).parent.glob('*.py')}
  with P('runs.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(log,ensure_ascii=False)+'\n')
 if cmd=='seal':
  with zipfile.ZipFile('result.zip','w',8) as z:
   if judgments:z.write('judgments.json')
   z.write('筛选.md')
   z.write('证据索引.md')
   z.write('阅读核查.json')
   for k,m in read('full.json').items():
    if 'missing' not in m:z.write(k+'.json')
   for n in 'study.json initial.json screen.json full.json shown.txt evidence.json review.md runs.jsonl'.split():z.write(n)
  print('result.zip')
if __name__=='__main__':main()
