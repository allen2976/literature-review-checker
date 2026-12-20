from pathlib import Path
import re,hashlib,json,xml.etree.ElementTree as ET
from probe import fetch,content,match,words,numbers
def rank(segment,table,direct,r,score):
    # Preserve uncommon references, including methods/terminology cited to the wrong paper.
    if len(direct)==1:
        score+=4
        if re.search(r'\b(?:scale|inventory|instrument|framework|shortest|minimum|only|classified|validated)\b',segment,re.I):score+=7
        if not words(segment)&words(r['title']) and len(words(segment))>6:score+=2
    if table:
        score+=min(6,len(set(re.findall(r'\d+\.\d+',segment))))
        if re.search(r'±|SD\b|mean\b',segment,re.I):score+=4
        if re.search(r'\b(?:case.control|cross.sectional|longitudinal|retrospective|cohort)\b',segment,re.I):score+=4
    if r.get('pmcid') or r.get('pmc'):score+=4
    return score
def trace(row,d):
    r=row['reference']
    k=r.get('pmcid') or r.get('pmc') or row.get('record',{}).get('pmcid') or ''
    row['retrieval']='仅摘要' if 'record' in row else '未取到'
    if not re.fullmatch(r'PMC[0-9]+',k):return
    for url in ['https://pmc-oa-opendata.s3.amazonaws.com/'+k+'.1/'+k+'.1.xml','https://www.ebi.ac.uk/europepmc/webservices/rest/'+k+'/fullTextXML']:
        t=fetch(url,d,'xml')
        if t is not None:break
    if t is None:return
    for el in t.iter():el.tag=el.tag.split('}')[-1]
    ids={e.get('pub-id-type'):e.text for e in t.findall('./front/article-meta/article-id')}
    h=dict(id=ids.get('pmid'),doi=ids.get('doi'),pmcid=ids.get('pmcid') or ids.get('pmc'))
    if h['pmcid']!=k or not match(dict(r,pmcid=k),h):row['retrieval']='标识冲突';return
    title=t.find('./front/article-meta/title-group/article-title')
    if title is None or t.find('body') is None:return
    if len(words(r['title']))>2 and len(words(content(title))&words(r['title']))/len(words(r['title']))<.45:
        row['retrieval']='题名冲突';return
    lines=[]
    for e in t.find('body').iter():
        if e.tag not in ('tr','p','title') or e.find('.//table') is not None:continue
        s=content(e)
        if s:lines.append(s)
    if not lines:return
    path=d/(k+'.txt')
    path.write_text('\n'.join(lines),encoding='utf8')
    row.update(retrieval='正文',paper=path.name,paper_url=url,paper_sha=hashlib.sha256(path.read_bytes()).hexdigest())
    row.pop('status',None)
    claim=row['claim'];num=numbers(claim);kw=words(claim)
    seen=set()
    def value(x):
        ns=numbers(x[1])&num
        return (sum((6 if '.' in a else 2) for a in ns)+len(words(x[1])&kw))/(1+len(x[1])/750)
    rows=sorted(enumerate(lines,1),key=lambda x:-value(x))
    row['locators']=[dict(line=i,text=s[:850]) for i,s in rows[:6] if value((i,s))>0]
    row['unmatched']=sorted(n for n in num-numbers('\n'.join(lines)) if '.' in n)
    row['check']='数字未直接匹配不能判错。按组重排、舍入、换算、基线与随访分别回查。'
