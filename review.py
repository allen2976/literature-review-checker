"""Portable evidence ledger, Python >=3.9. No network, no reference answers."""
import sys,re,json,hashlib,zipfile,datetime,unicodedata
from pathlib import Path as P
from decimal import Decimal
VERSION='E4.19'
def read(p):return json.loads(P(p).read_bytes())
def dump(p,x):P(p).write_text(json.dumps(x,ensure_ascii=False,indent=1),encoding='utf8')
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def need(ok,msg):
 if not ok:raise ValueError(msg)
def norm(s):
 return re.sub(r'(?<=\d),(?=\d{3}\b)','',unicodedata.normalize('NFKC',s).replace('−','-').replace('–','-').replace('μ','u').replace('m(3)','m3').replace('⁄','/'))
def nums(s):return set(re.findall(r'\d+(?:\.\d+)?',norm(s)))
def sentences(ab):return re.split(r'(?<=[.!?])\s+(?=[A-Z0-9])',ab)
def convert(x,a,b):
 a,b=norm(a),norm(b)
 def mass(u):
  return '%w/w' if re.sub(r'[\s()]','',u).lower() in ('%w/w','w/w%') else u
 a,b=mass(a),mass(b)
 scale={'ng/m3':-9,'ug/m3':-6,'mg/m3':-3,'g/m3':0,'ng/L':-6,'ug/L':-3,'mg/L':0,'g/L':3,
 '%w/w':1,'mg/g':0,'g/kg':0,
 'ng':-9,'ug':-6,'mg':-3,'g':0,'kg':3,'mL':-3,'L':0,'cm':-2,'km':3,
 'items/m3':0,'items/L':3,'items/kg':0,'items/100g':1,'items/g':3,'mm':-3,'um':-6,'nm':-9,'m':0}
 def family(u):
  if u in ('ng','ug','mg','g','kg'):return 'mass'
  if u in ('mL','L'):return 'volume'
  if u in ('%w/w','mg/g','g/kg'):return 'massfraction'
  if u.startswith('items'):return 'masscount' if u.endswith('g') else 'volcount'
  return 'concentration' if '/' in u else 'length'
 need(a in scale and b in scale and family(a)==family(b),'量纲不匹配')
 return format(Decimal(str(x)).scaleb(scale[a]-scale[b]),'f')
def conversions(q,ab):
 q=norm(q).replace(' ','')
 wanted=re.findall(r'(?:转为|换算成|换算为|折算成|折算为|转成|改写为|统一为|转换为|以|用|换成|转至|折为|转|到)([num]?g/(?:m3|L))',q)
 if not wanted:return []
 target=wanted[-1]
 out=[]
 for m in re.finditer(r'(\d+(?:\.\d+)?(?:\s*(?:±|–|-|to|and)\s*\d+(?:\.\d+)?)?)\s*([num]?g)\s*(?:/|\s*)\s*(m-?3|L-?1|L)\b',norm(ab)):
  if re.search(r'[∙·×x^]\s*$',norm(ab)[:m.start()]):continue
  u=m[2]+('/m3' if m[3].startswith('m') else '/L')
  if u!=target:
   out.append([m[0],re.sub(r'\d+(?:\.\d+)?',lambda v:convert(v[0],u,target),m[1])+' '+target])
 return out
def uncertainty(ab):
 return [s for s in sentences(ab) if re.search(r'±|\+/-|confidence interval|credible interval|standard (error|deviation)|\b[SC]D\b|\bCI\b',s,re.I)]
def evidence(ab,text):
 ss=sentences(ab)
 def score(s):
  return len(nums(s)&nums(text))*4+len(set(re.findall('[a-zA-Z]{3,}',text.lower()))&set(re.findall('[a-zA-Z]{3,}',s.lower())))
 ranked=sorted(range(len(ss)),key=lambda j:-score(ss[j]))
 return [[j+1,ss[j]] for j in ranked[:3] if score(ss[j])]
def target_unit(q):
 q=norm(q).replace(' ','')
 units=re.findall(r'([num]?g/(?:m3|L))',q)
 if not re.search('换算|折算|转换|转为|统一|改写|换成',q) or not units:return None
 return units[-1]
def enrich(t,inc,report):
 """Use only quantities actually cited in the report and independently present in the named source."""
 target=target_unit(t['question'])
 if not target:return report,[]
 # Insert conversion immediately following its original value, never replace an original with a different denominator.
 number=r'\d+(?:\.\d+)?'
 rx=re.compile(r'(?<![.\d])('+number+r')(?:\s*(±|–|—|-|至|~|～)\s*('+number+r'))?\s*([µμunm]?g)\s*(?:/|·|\s*)\s*(m[−–-]?[³3]|m\(3\)|[Ll](?:−1|⁻¹)?)\b'.replace(r'\b',r'(?![a-zA-Z0-9])'))
 ledger=[]
 def add(m):
  source=norm(m[4])+('/m3' if m[5].startswith('m') else '/L')
  options=list(dict.fromkeys(re.findall(r'([num]?g/(?:m3|L))',norm(t['question']).replace(' ',''))))
  dest=next((u for u in options if u!=source),target) if len(options)==2 and source in options and re.search('两种|同时列|双向|两套',t['question']) else target
  if source==dest or re.search(r'[×∙]\s*$',report[:m.start()]):return m[0]
  ids=re.findall(r'R\d+',report[:m.start()])
  def original(i):
   return set(Decimal(x) for x in nums(t['records'][i][1]))
  vals=[m[1]]+([m[3]] if m[3] else [])
  matches=[i for i in inc if all(Decimal(v) in original(i) for v in vals)]
  if not matches or (ids and ids[-1] in inc and ids[-1] not in matches):return m[0]
  out=[convert(x,source,dest) for x in vals]
  value=(m[2] or '').join(out)+' '+dest.replace('ug','µg').replace('m3','m³')
  ledger.append([matches,m[0],value])
  return m[0]+'（换算'+value+'）'
 return rx.sub(add,report),ledger

def abbreviations(ab):
 """Original context immediately preceding a named abbreviation, not a guessed expansion."""
 return {m[1]:ab[max(0,m.start()-80):m.end()] for m in re.finditer(r'\(([A-Z][A-Za-z0-9-]{1,14})\)',ab)}
def scoped(ab):
 rows=[]
 for m in re.finditer(r'\d+(?:\.\d+)?\s*±\s*\d+(?:\.\d+)?',ab):
  context=re.split(r'[;,]|\band\b',ab[m.end():m.end()+45])[0]
  kind=re.search(r'st\.?\s*dev\.?|standard deviation|\bSD\b|\bSE\b|stat(?:istical)?\b|syst(?:ematic)?\b|internal|\d+%\s*CI',context,re.I)
  rows.append([m[0],kind[0] if kind else '核原句'])
 return rows
def conflict(item):
 label,reason=item
 if label=='F' and re.search(r'未(?:报|给|提|明示|说明)|没有(?:报|给)|不同指标|属于其他|仅总体|只有总体',reason) and not re.search(r'而非|不是|实际为|实为|明确相反|明确否认|明确无|实际仅|原文为|仅有|仅限|只有|仅对',reason):
  return ['U','证据不足，'+reason]
 return item
def counts(ab):
 return [m[0] for m in re.finditer(r'\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|\d+)\s+(?:[a-z-]+\s+){0,2}(?:samples|specimens|participants|sites|stations|subjects|cases|locations)\b',ab,re.I)]
def qualify(text):
 if not re.search('未报|未知|不详|未给|未说明|无法确定|未列|不能确定|未明确',text):return text
 return re.sub(r'((?:时距|间隔|测试时段|采样频率|提前量|规模|时长|分组|评测条件|样本量|数据集|采样|采集时间)(?:、.{1,16}?)?)(?:均|都)?(?:不同|不一致)',r'\1无法确认一致',text)
def hints(t):
 for r,(_,ab) in t['records'].items():
  print(r,ab)
  if len(counts(ab))>1:print("注意总计与分组",counts(ab)[:6])
  if len(scoped(ab))>1:print('±后邻近标记，须核对适用对象',scoped(ab))
 if target_unit(t['question']):print('只写每组原值和范围，格式 数字±数字 单位、数字–数字 单位。脚本自动将均值、±及范围按题意换算（含反向）写入正文，不要重复。')
 print('地点、方法、适用条件也查原题名。未写显著性不等于不显著；没写组间条件不能说不同。')
 print('待核',json.dumps(t['claims'],ensure_ascii=False))
 print('仅再运行以下命令。每行标签后用约十字写具体理由，省编号。原顺序。若题面要求摘要明确列出，未列必须E排除，不用P。I自动送审。先对齐主体、子组、指标、时间、汇总层次，再判。总体或通常趋势不能否定单站单组，另一个指标恰好同值也判U。仅明确排他(only)的完整清单可排除其他项。每条F写同一条件相反证据。与正文互查一次。')
 print("cd work && python3 review.py seal <<'END'" if P('stage.py').exists() else "python3 review.py seal <<'END'")
 print('前%d行每篇一个I/E/P字母加简短具体理由；接%d行每条命题一个T/F/U字母加证据理由；余下直接写带R编号中文两答，题名与摘要一起核对，列齐所有区域分组、配置、时点、方法、原值单位和缺报；区分平均与最大、相对与绝对、泛称与具体技术，保留修饰词。每个±单独写类型与区间水平，没定义明说未知。浓度的标准差不能移给比值，内部误差不能猜构成。保留上下限及约数。总数含对照，勿用子组代替，查英文数字。逐篇列结果再比较；未报不等于未做，条件未知只写不能确认相同，不推定不同或补常识。缩写紧跟对应原词，不能扩展到并列方法。不同对象、子组或时间可共存就不是反证。'%(len(t['records']),len(t['claims'])))
 print('END')
def parse(line,idx,labels):
 line=re.sub(r'^'+idx+r'\s*[.、|:：\-\s]*','',line.strip())
 need(line and line[0] in labels,'缺标签 '+idx)
 reason=line[1:].lstrip(' \t|:：,，.-')
 need(reason,'缺理由 '+idx)
 return [line[0],reason]
def build(t,picks,raw):
 lines=[s.strip() for s in raw.splitlines() if s.strip()]
 refs=t['records'];cc=t['claims'];n=len(refs);m=len(cc)
 need(len(lines)>n+m,'缺行')
 screen={r:parse(lines[j],r,'IPE') for j,r in enumerate(refs)}
 decisions={}
 if re.search(r'(仅纳入|只纳入|摘要须|要求摘要|摘要需|必须|仅限|入选条件)',t['question']) and not re.search('留待核|保留待核|转待核|允许待核',t['question']):
  for r,(label,reason) in screen.items():
   if label=='P' and re.search('缺|未|没有|不含|不满足|不符|无|仅',reason):
    decisions[r]=[label,reason]
    screen[r]=['E',reason+'（按摘要硬条件排除）']
 claims={q:parse(lines[n+j],q,'TFU') for j,q in enumerate(cc)}
 before={q:v for q,v in claims.items() if conflict(v)!=v}
 claims={q:conflict(v) for q,v in claims.items()}
 report='\n'.join(lines[n+m:])
 queue=sorted(refs,key=lambda r:('IPE'.index(screen[r][0]),r not in picks))[:t['k']]
 inc=[r for r in refs if screen[r][0]=='I']
 need(len(''.join(report.split()))<=900,'超过预算')
 raw_report=report
 report=qualify(report)
 for ref in inc:
  src=refs[ref][1]
  if 'internal' in src.lower() and 'systematic' not in src.lower():
   report=''.join(re.sub(r'(内部误差|internal[）)]?)[，、 ]*(?:不含|未含|不包括|不包含)系统(?:误差|项)',r'\1，系统项是否计入未明',p) if re.match(ref+r'(?!\d)',p) else p for p in re.split(r'(?=R\d+)',report))
 report,cvlog=enrich(t,inc,report)
 checks={'claim_review':before,'scope_edit':raw_report if raw_report!=report else None,'converted':cvlog,'screen_before_rule':decisions};audit={}
 for r in refs:
  ab=refs[r][1]
  chunks=[s for s in re.split(r'(?=R\d+)|\n',report) if re.search(r'(?<![A-Za-z0-9])'+r+r'(?!\d)',s)]
  if r in inc:need(r in report,'未引用 '+r)
  linesrc=' '.join(chunks)
  cv=conversions(t['question'],ab)
  audit[r]=dict(counts=counts(ab),scope=scoped(ab),terms=abbreviations(ab),title=refs[r][0],decision=screen[r],report=chunks,candidates=evidence(ab,linesrc+' '+screen[r][1]),stat=uncertainty(ab),units=cv,
   numeric={x:[j+1 for j,s in enumerate(sentences(ab)) if x in nums(s)] for x in sorted(nums(linesrc))})
  checks[r]=dict(in_queue=r in queue,unmatched=sorted(nums(linesrc)-nums(ab)-nums(refs[r][0])-nums(str(cv))-nums(r)),reason=screen[r][1])
 for q,(r,claim) in cc.items():
  audit[q]=dict(source=r,claim=claim,decision=claims[q],candidates=evidence(refs[r][1],claim+' '+claims[q][1]))
  checks[q]=claims[q]
 notes=[]
 fixed=re.sub(r'(单位|基准|丰度|浓度)([^。；\n]{0,18}?)(?:不可|不能|无法)(?:直接)?换算',r'\1\2同介质同量纲同基准可按比例换单位，分组不同未必可比',report)
 checks['unit_revised']=report!=fixed
 report=fixed
 for r in inc:
  ab=refs[r][1]
  statement=' '.join(audit[r]['report'])
  defined=re.search(r'confidence|credible|standard (error|deviation)|\bSD\b|\bCI\b|statistical|systematic|[σΣ]|s\.d\.|rms|uncertainty of',ab,re.I)
  if '±' in ab and '±' in statement and not defined and not re.search(r'(?:未|无).{0,14}(?:统计|标准差|类型|置信|误差|含义)|(?:类型|误差|含义|置信水平|性质).{0,6}(?:未|不明)',statement):
   notes.append(r+'：摘要未明确±的统计类型与区间水平，不能推作标准差。')
 if notes:report+='\n'+' '.join(notes)
 need(len(''.join(report.split()))<=900,'加限定后超过预算')
 checks['limits']=dict(chars=len(''.join(report.split())),notes=notes)
 return dict(answer=dict(picks=picks,queue=queue,screen=screen,claims=claims,report=report),evidence=audit,checks=checks)
def main(args):
 t=read('task.json');cmd=args[0]
 if cmd=='titles':
  print(t['question'],'选',t['k'])
  for r,(title,_) in t['records'].items():print(r,title)
 elif cmd=='pick':
  p=args[1:];need(len(set(p))==len(p)==t['k'] and set(p)<=set(t['records']),'初选编号错误')
  with P('pick.json').open('x') as f:json.dump(dict(picks=p,task=sha('task.json')),f)
  hints(t)
 elif cmd=='seal':
  p=read('pick.json');need(sha('task.json')==p['task'],'材料变化')
  log['input']=sys.stdin.read();out=build(t,p['picks'],log['input'])
  for name,data in [('audit',out),('checks',out['checks']),('answer',out['answer'])]:dump(name+'.json',data)
  P('report.md').write_text(out['answer']['report'],encoding='utf8')
 else:raise ValueError(cmd)
if __name__=='__main__':
 a=sys.argv[1:];log=dict(version=VERSION,command=sys.argv,args=a,start=now(),exit=1,script=sha(__file__))
 folder=P('history');folder.mkdir(exist_ok=True)
 try:main(a);log['exit']=0
 except Exception as e:log['error']=str(e);print(e)
 finally:
  log['end']=now();dump(folder/('%05d.json'%(len(list(folder.glob('*.json')))+1)),log)
 if a==['seal'] and not log['exit']:
  with zipfile.ZipFile('result.zip','w',8) as z:
   for p in ['SKILL.md','review.py','task.json','pick.json','report.md','audit.json','checks.json','answer.json','stage.py','stage.jsonl','initial.lock','titles.json',*folder.glob('*.json')]:
    if P(p).is_file():z.write(p)
  with zipfile.ZipFile('result.zip') as z:need(z.testzip() is None and json.loads(z.read('answer.json'))==read('answer.json'),'封包错误')
  print('封包及完整性校验成功，直接交付 '+str(P('result.zip').resolve())+'，不要再调工具。')
 sys.exit(log['exit'])
