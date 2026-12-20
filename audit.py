"""Trace a published JATS review to post-publication notices and cited records. Stdlib only."""
import argparse, concurrent.futures, datetime, hashlib, json, re, threading
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import urlopen, Request
import xml.etree.ElementTree as ET
def txt(x):
    return ' '.join(''.join(x.itertext()).split()) if x is not None else ''
def cleanid(v):
    return v if re.fullmatch(r'10\.\d{4,9}/\S+|\d{3,10}|PMC\d+',v,re.I) else ''
def ids(el,tag):
    result={e.get('pub-id-type'):cleanid(txt(e)) for e in el.iter(tag) if e.get('pub-id-type') in ('doi','pmid','pmcid','pmc')}
    if tag=='pub-id':
        for e in el.iter('ext-link'):
            key=e.get('ext-link-type')
            if key not in ('pmid','doi','pmcid'):continue
            value=e.get('{http://www.w3.org/1999/xlink}href','').strip()
            if re.fullmatch({'pmid':r'\d{3,10}','doi':r'10\.\d{4,9}/\S+','pmcid':r'PMC\d+'}[key],value):
                if not result.get(key):result[key]=value
    return result
def parse(raw):
    root=ET.fromstring(raw)
    for e in root.iter():e.tag=e.tag.split('}')[-1]
    meta=root.find('.//article-meta')
    if meta is None:raise ValueError('需要文章的 JATS XML')
    article=dict(ids(meta,'article-id'),title=txt(meta.find('.//article-title')))
    refs={r.get('id'):dict(ids(r,'pub-id'),title=txt(r.find('.//article-title')),citation=txt(r)[:500]) for r in root.iter('ref') if r.get('id')}
    order=list(refs)
    spans=[]
    for area in ('abstract','body'):
        for i,p in enumerate(root.findall('.//'+area),1):
            j=0
            for e in p.iter():
                if e.tag not in ('p','tr'):continue
                j+=1
                text=txt(e)
                marks=list(e.iter('xref'))
                rids=[]
                for k,x in enumerate(marks):
                    cur=[v for v in x.get('rid','').split() if v in refs]
                    if k and cur and rids and re.fullmatch(r'\s*[-–—]\s*',marks[k-1].tail or '') and marks[k-1].get('rid')==rids[-1]:
                        a,b=order.index(rids[-1]),order.index(cur[0])
                        if a<b:rids.extend(order[a+1:b])
                    rids.extend(cur)
                risk=[]
                for why,pat in [('数值',r'\d\s*(?:%|mg|kg|mm|years?|months?)|\b(?:RR|HR|CI|OR|SD|SEM|P)\s*[=:<>0-9]'),('外推',r'\b(?:all|never|always|only|caus\w*|significant\w*|effective|recommend\w*|superior|no difference)\b'),('异质性',r'\b(?:heterogen\w*|subgroup|except|however|whereas|adjusted|vs\.?|compared)\b')]:
                    if re.search(pat,text,re.I):risk.append(why)
                if e.tag=='tr':risk.append('表格')
                if len(set(rids))>1:risk.append('多引用')
                if text:spans.append(dict(at=f'{area}{i}.{j}',text=text,refs=list(dict.fromkeys(rids)),risk=risk))
    return article,refs,sorted(spans,key=lambda x:-len(x['risk']))
def dump(p,a):
    p.write_text(json.dumps(a,ensure_ascii=False,indent=1),encoding='utf8')
def audit(src,d,online=False,top=6):
    raw=src.read_bytes()
    art,refs,spans=parse(raw)
    digest=hashlib.sha256(raw).hexdigest()
    d.mkdir(exist_ok=True,parents=True)
    if (d/'input.sha').exists() and (d/'input.sha').read_text()!=digest:raise ValueError('换空目录，不混用文章')
    (d/'input.sha').write_text(digest)
    picks=list(dict.fromkeys(k for s in spans for k in s['refs'] if refs[k].get('doi') or refs[k].get('pmid') or refs[k]['title']))[:top]
    dump(d/'leads.json',dict(review=art,refs=refs,priority=picks,passages=spans))
    lock=threading.Lock()
    def fetch(url,kind='json'):
        p=d/(hashlib.sha256(url.encode()).hexdigest()[:20]+'.'+kind)
        with lock:
            record={'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),'url':url,'file':p.name}
            try:
                if p.exists():b=p.read_bytes();record['status']='cached'
                else:
                    with urlopen(Request(url,headers={'User-Agent':'LiteratureReviewAudit/1.0'}),timeout=9) as f:
                        b=f.read(12000001)
                        if len(b)>12000000:raise ValueError('response over 12 MB')
                        record['status']=f.status
                data=json.loads(b) if kind=='json' else ET.fromstring(b)
                record['sha256']=hashlib.sha256(b).hexdigest()
                if not p.exists():p.write_bytes(b)
                return data
            except Exception as e:record['error']=str(e);return None
            finally:
                with (d/'fetch.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
    def search(q):
        url='https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+urlencode(dict(query=q,format='json',resultType='core',pageSize=8))
        return (fetch(url) or {}).get('resultList',{}).get('result',[])
    def lookup(k,r):
        doi=r.get('doi');pmid=r.get('pmid')
        title=re.sub(r'[^\w ]',' ',r['title']).strip()[:120]
        term='EXT_ID:'+pmid+' AND SRC:MED' if pmid else ('DOI:"'+doi+'"' if doi else 'TITLE:"'+title+'"')
        hits=search(term) if pmid or doi or title else []
        item={'query':term,'hits':[{a:h[a] for a in ['title','id','doi','pmcid','abstractText','commentCorrectionList','commentsCorrectionsList','pubTypeList'] if a in h} for h in hits]}
        if k=='review':
            if pmid:
                xml=fetch('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id='+pmid+'&retmode=xml','xml')
                if xml is not None:item['notices']=[dict(type=x.get('RefType'),pmid=x.findtext('PMID'),citation=txt(x)) for x in xml.iter('CommentsCorrections')]
            if doi:
                cr=(fetch('https://api.crossref.org/works/'+quote(doi,safe='/')) or {}).get('message',{})
                item['crossref']={a:cr[a] for a in ('relation','update-to','updated-by','update-policy') if a in cr}
            if title:
                q=' '.join(title.split()[:9])
                item['related']=[{a:h[a] for a in ['title','id','doi','pmcid','abstractText'] if a in h} for h in search('TITLE:"'+q+'" AND (TITLE:correction OR TITLE:comment OR TITLE:reply OR TITLE:erratum OR TITLE:retraction OR TITLE:corrigendum)')]
        elif hits:
            h=hits[0];pmc=h.get('pmcid','')
            if re.fullmatch(r'PMC\d+',pmc) and ((doi and doi.lower()==h.get('doi','').lower()) or (pmid and pmid==h.get('id'))):
                xml=fetch('https://www.ebi.ac.uk/europepmc/webservices/rest/'+pmc+'/fullTextXML','xml')
                if xml is not None:
                    path=d/(pmc+'.txt')
                    path.write_text('\n'.join(txt(p) for p in xml.findall('.//body//p')),encoding='utf8')
                    item['body']=path.name
        return item
    out={}
    if online:
        from notice import follow
        try:
            out['archive']=follow(art,fetch,spans)
        except Exception as exc:
            out['archive']={'state':'无法核实，需人工补查','error':str(exc)}
        dump(d/'sources.json',out)
        from ranking import prioritize
        order=prioritize(ET.fromstring(raw),spans,refs,out['archive'])
        ranked=[r['id'] for r in order if any(refs[r['id']].get(t) for t in ('doi','pmid','title'))]
        picks=list(dict.fromkeys(ranked+picks))[:top]
        dump(d/'leads.json',dict(review=art,refs=refs,priority=picks,passages=spans,ranking=order))
        for k in ['review']+picks:
            try:out[k]=lookup(k,art if k=='review' else refs[k])
            except Exception as e:out[k]={'error':str(e)}
            dump(d/'sources.json',out)
    else:dump(d/'offline.json',{'online':False})
    print(len(refs),'references',len(spans),'passages',len(picks),'selected',len(out),'attempted; see fetch.jsonl for failures')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('input',type=Path);parser.add_argument('out',type=Path)
    parser.add_argument('--online',action='store_true');parser.add_argument('--top',type=int,default=6)
    a=parser.parse_args();audit(a.input,a.out,a.online,max(0,a.top))
