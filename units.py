"""Conservative cues only. A difference may reflect follow-up, multiple arms, or units."""
import re
from second import link_risk
units={'day':'天','week':'周','month':'月','year':'年','session':'次','visit':'次访视','min':'分钟','minute':'分钟','hour':'小时'}
rx=re.compile(r'(?<![\w.,/–-])(\d+(?:\.\d+)?)\s*[-‐‑]?\s*('+ '|'.join(units)+r')s?\b',re.I)
def quantities(s):
 for m in rx.finditer(s):
  if re.search(r'(per|every)\s+$',s[:m.start()],re.I):continue
  if re.match(r'[- ]old\b',s[m.end():],re.I):continue
  yield float(m[1]),units[m[2].lower()],m[0]
def alerts(row,lines):
 out=[]
 if link_risk(row):
  out.append(dict(kind='署名与所指论文',source=row['reference']['citation'][:240],action='分别核查署名与研究结论。若表中署名及文末作者明确不一致，单列出处问题，原始结果可保留待核。'))
 claims=list(quantities(row['claim']))
 if claims:
  for i,line in enumerate(lines,1):
   for stmt in re.split(r'(?<=[.?!])\s+(?=[A-Z])',line):
    actual=list(quantities(stmt))
    for num,unit,s in claims:
     diffs=[w for v,u,w in actual if unit==u and num!=v]
     same=[w for v,u,w in actual if unit!=u and num==v]
     if not diffs:continue
     out.append(dict(kind='同数异单位' if same else '同单位异数值',target=s,source=diffs,other=same,line=i,text=stmt[:650],action='按该组时程与频次逐项核实，先区分计划、完成、随访和亚组。'))
 return sorted(out,key=lambda x:x['kind']=='同单位异数值')[:6]
