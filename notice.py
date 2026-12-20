"""Follow authenticated article identifiers to public notices; no hard-coded paper IDs."""
import re,xml.etree.ElementTree as ET
def follow(art,fetch,spans,limit=3):
    pmc=art.get('pmcid') or art.get('pmc','')
    def archive(p):
        if not re.fullmatch(r'PMC\d+',p):return None
        return fetch('https://pmc-oa-opendata.s3.amazonaws.com/'+p+'.1/'+p+'.1.xml','xml')
    def meta(t):
        return {x.get('pub-id-type'):x.text or '' for x in t.findall('./front/article-meta/article-id')}
    def href(e):
        return e.get('{http://www.w3.org/1999/xlink}href','').strip()
    def compact(t):return ' '.join(' '.join(t.itertext()).split())
    def norm(s):return re.sub(r'[^a-z0-9]+','',s.casefold())
    def tokens(s):return set(re.findall(r'[a-zA-Z]{4,}|\d+(?:\.\d+)?',s.lower()))-set('study table this that correction article from with have original results were corrected review'.split())
    def score(s,r):
        common=tokens(s)&tokens(r['text'])
        return sum(3 if w[0].isdigit() or len(w)>8 else 1 for w in common)/(1+len(r['text'])/700)
    if not re.fullmatch('PMC[0-9]+',pmc):return {'state':'无PMC号'}
    t=archive(pmc)
    if t is None:return {'state':'未取回，需补查'}
    a=meta(t)
    if a.get('pmcid',a.get('pmc'))!=pmc or (art.get('doi') and a.get('doi','').lower()!=art['doi'].lower()) or norm(art['title'])!=norm(compact(t.find('./front/article-meta/title-group/article-title'))):
        return {'state':'题名或标识冲突，拒绝拼接'}
    out=[]
    for link in t.findall('./front/article-meta/related-article'):
        u=href(link)
        if not re.fullmatch(r'PMC\d+',u) or u==pmc or u in [v['id'] for v in out]:continue
        if len(out)>=limit:break
        entry={'id':u,'type':link.get('related-article-type'),'url':'https://pmc.ncbi.nlm.nih.gov/articles/'+u+'/'}
        out.append(entry)
        note=archive(u)
        if note is None:entry['state']='未取回';continue
        v=meta(note)
        if v.get('pmcid',v.get('pmc'))!=u or not any(href(e)==pmc for e in note.findall('./front/article-meta/related-article')):
            entry['state']='未核实反向链接';continue
        entry['state']='双向标识吻合'
        entry['doi']=v.get('doi')
        entry['evidence']=[]
        for p in note.findall('./body//p'):
            s=compact(p)
            if not s:continue
            top=sorted(spans,key=lambda r:-score(s,r))[:3]
            entry['evidence'].append({'text':s,'check':[x['at'] for x in top if score(s,x)>0]})
    return {'state':'已查询，仍需核查后续版本','notices':out}
