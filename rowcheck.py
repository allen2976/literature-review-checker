"""Screen internal citation consistency before spending the four source lookups."""
import re
from collections import defaultdict
from second import link_risk,norm
def rescore(rows):
 signatures=defaultdict(set)
 repeated=defaultdict(list)
 for row in rows:
  if row['basis']!='xref' or row.get('multi') or '|' not in row['claim']:continue
  q=row['claim']
  hit=re.search(r'\b([A-ZÀ-ÖØ-Þ][\w’-]+)\s+et\s+al\b',q[:100])
  if hit:
   signatures[row['ref']].add(norm(hit[1]))
   if link_risk(row):repeated[row['header']].append(row)
  if re.search(r'(?:\b(?:single|double|triple)[‐-]blind|blinded|masking)',q,re.I):
   row['score']+=3
  if re.search(r'(\d+)\s*[-‐ ]?(week|month|year)s?\b',q,re.I) and re.search('duration|intervention|frequency',row['header'],re.I):
   row['score']+=4
  if re.search(r'(?:males?|females?|[MF]\s*=|[♀♂])',q,re.I) and re.search(r'\d',q):
   row['score']+=3
 for group in repeated.values():
  group.sort(key=lambda r:r['at'])
  prev=-100
  for row in group:
   if len(signatures[row['ref']])>1:
    row['score']+=22
    row['conflict_note']='同号出现多个署名。对照表内其他出现位置和文末条目后再判断。'
   if row['at']-prev>1:
    if any(v['at']==row['at']+1 for v in group):
     row['score']+=22
     row['conflict_note']='连续署名异常。先查起始行，核对相邻条目，不能把整表推定为错误。'
   else:row['score']-=22
   prev=row['at']
