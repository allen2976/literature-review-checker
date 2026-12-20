"""Prioritize and trace unflagged claims. Never infer error from missing overlap."""
import json,re,sys,hashlib,time,argparse,datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import xml.etree.ElementTree as ET
from audit import parse,txt,dump
def words(s):return set(re.findall(r'[a-z]{4,}',s.lower()))-set('from these this that were with have between results study compared found studies'.split())
def numbers(s):return set(re.findall(r'(?<![\w.])\d+(?:\.\d+)?',re.sub(r'\[[\d, –-]+\]','',s)))
def content(p):
    if p.tag=='thead':return ' '.join(' '.join(p.itertext()).split())
    if p.tag=='tr':return ' | '.join(' '.join(''.join(e.itertext()).split()) for e in p)
    return ' '.join(''.join(p.itertext()).split())
def areas_for_review(root):
    # Detached JATS tables have the same evidential value as inline rows.
    areas=root.findall('.//body')
    known={id(t) for a in areas for t in a.iter('table')}
    extra=ET.Element('detached')
    for group in root.iter():
        if group.tag not in ('floats-group','floats-wrap','app'):continue
        for table in group.iter('table'):
            if id(table) not in known:
                extra.append(table)
                known.add(id(table))
    return areas+[extra]

def ordered_nodes(root):
    seen=set()
    for area in areas_for_review(root):
        nodes=[]
        for e in area.iter():
            if e.tag=='tr' or (area.tag!='detached' and e.tag=='p'):
                if id(e) not in seen:
                    nodes.append(e)
                    seen.add(id(e))
        yield area,nodes

def select(raw,limit,expand=False):
    art,refs,_=parse(raw)
    root=ET.fromstring(raw)
    for e in root.iter():e.tag=e.tag.split('}')[-1]
    aliases={}
    for e in root.iter('ref'):
        k=e.get('id')
        a=txt(e.find('.//surname')).lower()
        if k in refs:refs[k]['first_author']=a
        y=txt(e.find('.//year'))
        if len(a)>2 and y and k in refs:aliases.setdefault((a,y),[]).append(k)
    rows=[]
    offset=0
    for area,nodes in ordered_nodes(root):
        tables={id(r):content(t.find('thead')) if t.find('thead') is not None else '' for t in area.iter('table') for r in t.iter('tr')}
        for i,p in enumerate(nodes,offset):
            if p.tag=='p' and p.find('.//table') is not None:continue
            s=content(p)
            if not s:continue
            table=p.tag=='tr'
            marks=[e for e in p.iter('xref') if e.get('ref-type')=='bibr' or e.get('rid') in refs]
            direct=list(dict.fromkeys(k for x in marks for k in x.get('rid','').split() if k in refs))
            candidates=direct[:]
            if table and not direct:
                for (a,y),ids in aliases.items():
                    if len(ids)==1 and a in s[:100].lower() and y in s[:100]:candidates+=ids
            for k in candidates:
                r=refs[k]
                if not (r.get('pmid','').isdigit() or r.get('pmcid') or r.get('doi','').startswith('10.')):continue
                segment=s
                if not table:
                    parts=[]
                    for m in marks:
                        if k not in m.get('rid','').split() or not txt(m):continue
                        # Mark exact anchor instead of matching e.g. "2" in 2020.
                        saved=m.text;m.text='@CITE@'+(saved or '')
                        buf=content(p);m.text=saved
                        parts+=[u.replace('@CITE@','') for u in re.split(r'(?<=[.!?])\s+(?=[A-Z])',buf) if '@CITE@' in u]
                    if parts:segment=max(parts,key=len)
                cue=[]
                for label,pat,wt in [
                    ('数值或分母',r'\d+(?:\.\d+)?\s*(?:%|p[pm]m|kg|mg|cm|mm|years?|cases|participants?|samples?|students?|adults?|patients?|fold)|\b(?:RR|HR|OR|CI|SD|SEM|n|p)\s*[=:<>≤≥]|half|twice|majority',7),
                    ('结论强度',r'\b(?:all|never|always|caus\w*|proven|significant\w*|effective|recommend\w*|superior|no difference|reduce[sd]?|increas\w+|decreas\w+|demonstrat\w+)',5),
                    ('对象范围',r'\b(?:men|women|children|elderly|healthy|adults?|patients?|mice|animals?|global|worldwide|young|subgroup|adjusted|unadjusted|randomi[zs]\w+|prospective|retrospective)\b',4)]:
                    if re.search(pat,segment,re.I):cue.append((label,wt))
                if table:cue.append(('表格行列',5))
                if len(direct)>1:cue.append(('多文献归属',1))
                score=sum(v for _,v in cue)+(3 if len(direct)==1 else 0)+min(3,len(words(segment)&words(r['title'])))
                if re.search(r'\breview|meta.analysis|guidelines',r['title'],re.I):score-=5
                from deep import rank
                score=rank(segment,table,direct,r,score)
                rows.append(dict(at=i+1,ref=k,multi=len(direct)>1,claim=segment,header=tables.get(id(p),''),basis='xref' if direct else '候选姓氏年份',risk=[x for x,_ in cue],score=score,reference=r))
        offset+=len(nodes)
    chosen=[];seen=set()
    def attribution(v):
        q=v['claim'];title=v['reference']['title']
        if not title or v['basis']!='xref' or len(q)>800:return 0
        named=re.findall(r'\b(?:[A-Z][A-Za-z-]+ ){1,5}(?:Framework|Index|Checklist|Questionnaire|Protocol|Inventory|Instrument|Scale|Criteria|Model)\b',q)
        risk=0
        for name in named:
            if not words(name)&words(title):risk=max(risk,10)
        if re.search(r'\b(?:only|first|shortest|longest|minimum|maximum|unprecedented|universal|necessarily)\b',q,re.I) and not re.search(r'\b(?:only|first|shortest|longest|minimum|maximum)\b',title,re.I):risk=max(risk,5)
        if v['header'] and '|' in q and re.search(r'\bet al\.?',q[:85],re.I):
            name=q.split('et al')[0].strip(' |–-[]0123456789.()')
            if name and len(name.split())<=2 and name.lower() not in v['reference']['citation'].lower():risk=max(risk,8)
        return risk
    from second import priority
    from rowcheck import rescore
    rescore(rows)
    ranked=sorted(rows,key=lambda x:-x['score']-priority(x))
    # Keep the first distinct full-text-priority picks unchanged.
    def uid(v):
        return v['reference'].get('pmid') or v['reference'].get('doi') or v['ref']
    def eligible(v):
        return uid(v) not in seen and all(x['at']!=v['at'] for x in chosen)
    while len(chosen)<limit:
        available=[x for x in ranked if eligible(x)]
        if not available:break
        row=available[0]
        if limit>=3 and len(chosen)==limit-1 and priority(row)<20 and not any(attribution(x)>=8 for x in chosen):
            for special in sorted(available,key=attribution,reverse=True):
                risk=attribution(special)
                if not risk:break
                if risk>=8 or (special['reference'].get('pmcid') and special['score']>=row['score']-5):
                    row=special
                    break
        if attribution(row):
            row['selection_note']='核对作者、方法名称与断言范围。题名差异本身不能判错。'
        row['other_occurrences']=[dict(at=v['at'],claim=v['claim'],header=v['header'],attribution_risk=attribution(v)) for v in rows if v['ref']==row['ref'] and v['at']!=row['at']]
        seen.add(uid(row));chosen.append(row)
        if len(chosen)>=limit:break
    from triage import shortlist
    return art,shortlist(rows,chosen,limit) if expand else chosen
def fetch(url,d,kind):
    p=d/(hashlib.sha256(url.encode()).hexdigest()[:24]+'.'+kind)
    rec=dict(url=url,ts=datetime.datetime.now(datetime.timezone.utc).isoformat(),file=p.name)
    try:
        if p.exists():data=p.read_bytes();rec['status']='cached'
        else:
            with urlopen(Request(url,headers={'User-Agent':'ReviewAssistant/1.0'}),timeout=10) as f:data=f.read(12000001);rec['status']=f.status
        if len(data)>12000000:raise ValueError('oversize')
        obj=json.loads(data) if kind=='json' else ET.fromstring(data)
        if not p.exists():p.write_bytes(data)
        rec['sha256']=hashlib.sha256(data).hexdigest()
        return obj
    except Exception as e:rec['error']=str(e)
    finally:
        with (d/'fetch.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
def match(r,h):
    a=str(r.get('pmid') or '');b=str(h.get('id') or '')
    x=(r.get('doi') or '').lower();y=(h.get('doi') or '').lower()
    if (a and b and a!=b) or (x and y and x!=y):return False
    return bool((a and a==b) or (x and x==y) or (r.get('pmcid') and r.get('pmcid')==h.get('pmcid')))
def evidence(row,h):
    claim=row['claim']
    def overlap(s):return 3*len(numbers(s)&numbers(claim))+len(words(s)&words(claim))
    row['record']={k:h.get(k) for k in ['id','pmcid','doi','title','abstractText','mode']}
    row['compare']=sorted(re.split(r'(?<=[.!?])\s+',h.get('abstractText') or ''),key=lambda s:-overlap(s))[:3]
    row['title_overlap']=sorted(words(row['reference']['title'])&words(h.get('title') or ''))
def online(batch,d,screen=False):
    def query(r):
        if r.get('pmid','').isdigit():return '(EXT_ID:'+r['pmid']+' AND SRC:MED)'
        if re.fullmatch(r'10\.\d+/[-.\w;/():]+',r.get('doi','') or ''):return 'DOI:"'+r['doi']+'"'
        return 'PMCID:'+r['pmcid'] if re.fullmatch('PMC[0-9]+',r.get('pmcid','')) else ''
    if screen:batch.sort(key=lambda x:bool(x["reference"].get("pmid")))
    terms=list(dict.fromkeys(filter(None,(query(x['reference']) for x in batch))))
    hits=[]
    if screen:terms=list(dict.fromkeys(query(x["reference"]) for x in batch if not x["reference"].get("pmid") and query(x["reference"])))
    for i in range(0,len(terms),10):
        u='https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+urlencode(dict(query=' OR '.join(terms[i:i+10]),format='json',resultType='core',pageSize=30))
        hits.extend((fetch(u,d,'json') or {}).get('resultList',{}).get('result',[]))
    for row in batch:
        for h in hits:
            if match(row['reference'],h) and h.get('abstractText'):evidence(row,dict(h,mode='EuropePMC'));break
    ids=list(dict.fromkeys(x['reference']['pmid'] for x in batch if 'record' not in x and x['reference'].get('pmid','').isdigit()))
    for i in range(0,len(ids),30):
        if i:time.sleep(.4)
        t=fetch('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id='+','.join(ids[i:i+30])+'&retmode=xml',d,'xml')
        if t is None:continue
        for e in t.iter('PubmedArticle'):
            h=dict(id=e.findtext('MedlineCitation/PMID'),pmcid=e.findtext('./PubmedData/ArticleIdList/ArticleId[@IdType="pmc"]'),doi=e.findtext('./PubmedData/ArticleIdList/ArticleId[@IdType="doi"]'),title=txt(e.find('.//ArticleTitle')),abstractText=txt(e.find('.//Abstract')),mode='PubMed')
            for row in batch:
                if 'record' not in row and h['abstractText'] and match(row['reference'],h):evidence(row,h)
    if screen:return
    for row in batch:
        if 'record' in row:continue
        r=row['reference'];k=r.get('pmcid') or r.get('pmc') or ''
        if re.fullmatch('PMC[0-9]+',k):
            t=fetch('https://pmc-oa-opendata.s3.amazonaws.com/'+k+'.1/'+k+'.1.xml',d,'xml')
            if t is not None:
                m={e.get('pub-id-type'):e.text for e in t.findall('./front/article-meta/article-id')}
                h=dict(id=m.get('pmid'),pmcid=m.get('pmcid') or m.get('pmc'),doi=m.get('doi'),title=txt(t.find('.//article-title')),abstractText=txt(t.find('.//abstract')),mode='PMC')
                if h['pmcid']==k and h['abstractText'] and match(dict(r,pmcid=k),h):evidence(row,h)
        if 'record' not in row:row['status']='无可核对摘要，独立查全文，勿推断对错'
def main():
    p=argparse.ArgumentParser()
    p.add_argument('src',type=Path);p.add_argument('out',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--top',type=int,choices=range(1,5),default=4)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    jobs={}
    for f in sorted(a.src.glob('*.xml')) if a.src.is_dir() else [a.src]:
        raw=f.read_bytes();h=hashlib.sha256(raw).hexdigest();d=a.out/f.stem;d.mkdir(exist_ok=True)
        if (d/'input.sha').exists() and (d/'input.sha').read_text()!=h:raise ValueError('输入变更，请用新目录')
        art,rows=select(raw,a.top,True)
        (d/'input.sha').write_text(h)
        jobs[d]=rows
    from triage import decide,lock
    if a.online:online([x for rows in jobs.values() for x in rows],a.out,screen=True)
    for d,pool in jobs.items():
        for x in pool:
            if x.get('record'):
                from excerpt import preview
                x['record']['abstractText']=preview(x['record'].get('abstractText') or '',x['claim'])
                x.pop('compare',None)
        jobs[d]=decide(pool,a.top)
        lock(pool,jobs[d],d/'阅读锁.json')
        dump(d/'候选.json',pool)
        dump(d/'pairs.json',jobs[d])
    if a.online:
        from deep import trace
        from concurrent.futures import ThreadPoolExecutor
        from second import build
        units={}
        for rows in jobs.values():
            for row in rows:
                k=row['reference'].get('pmcid') or row.get('record',{}).get('pmcid') or row['ref']
                units.setdefault(k,[]).append(row)
        def trace_unit(group):
            for row in group:trace(row,a.out)
        with ThreadPoolExecutor(5) as pool:list(pool.map(trace_unit,units.values()))
        for d,rows in jobs.items():dump(d/'复判.json',build(rows,a.out))
    for d,rows in jobs.items():
        dump(d/'pairs.json',rows)
        print(d.name,len(rows),sum('record' in r for r in rows))
if __name__=='__main__':main()
