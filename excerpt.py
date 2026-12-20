"""Bounded extractive abstract view. Return exact, ordered substrings."""
import re
def preview(text,claim,limit=1400):
 if len(text)<=limit:return text
 if limit<300:return text[:limit]
 markers=r'(?<!\w)(?:ppm|ppb|mg|mmol|[µμu]g|ng|kg|hours?|weeks?|months?|years?|days?)(?!\w)'
 spans=list(re.finditer(r'(?<=[.!?])\s+(?=[A-Z])',text))
 starts=[0]+[m.end() for m in spans]
 ends=[m.start() for m in spans]+[len(text)]
 terms=set(re.findall(r'\b(?:[a-z]{5,}|[a-z]{1,4}\d+)\b',claim.lower()))
 values=set(re.findall(r'(?<!\d)\d+\.\d+',claim))
 unit=re.search(markers,claim,re.I)
 candidates=[]
 for start,end in zip(starts,ends):
  s=text[start:end]
  shared=terms & set(re.findall(r'\b(?:[a-z]{5,}|[a-z]{1,4}\d+)\b',s.lower()))
  common=values & set(re.findall(r'(?<!\d)\d+\.\d+',s))
  score=min(4,len(shared))+5*len(common)
  if unit and re.search(markers,s,re.I) and shared:score+=7
  if re.search(r'(?i)\b(?:CI|pooled|estimate|enrolled|randomized|confidence|results?|between|sensitivity|included)\b',s) and re.search(r'\d',s):score+=2
  candidates.append((score,start,end))
 if not any(sc>=6 and end>limit for sc,start,end in candidates):return text[:limit]
 sep=' […] '
 chosen=[]
 for score,start,end in sorted(candidates,key=lambda x:(-x[0],x[1])):
  if not score:continue
  if end-start>limit-300:continue
  if sum(b-a+len(sep) for a,b in chosen)+end-start+len(sep)<=limit-260:
   chosen.append((start,end))
 if not chosen:return text[:limit]
 chosen.sort()
 first=limit-sum(b-a+len(sep) for a,b in chosen)
 out=''
 for a,b in chosen:
  if not out:out=text[:min(a,first)]
  out+=(sep if out and not (out==text[:a]) else '')+text[a:b]
 return out if len(out)<=limit else text[:limit]
