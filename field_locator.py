"""Link matching values to table headers inside the same verified paper."""
import hashlib,re
import xml.etree.ElementTree as ET
from decimal import Decimal
def numbers(s):
    s=re.sub(r'(?<=\d),(?=\d{3}(?:[^\d]|$))','',s)
    return {Decimal(x) for x in re.findall(r'(?<![\w.])[-+]?(?:\d+\.\d+|\d+)(?!\w|\.\d)',s.replace('−','-'))}
def table_index(row,base,lines):
    if not row.get('paper') or not row.get('paper_url') or row.get('retrieval')!='正文':return []
    src=base/(hashlib.sha256(row['paper_url'].encode()).hexdigest()[:24]+'.xml')
    if not src.exists():return []
    from probe import content
    try:root=ET.parse(src)
    except ET.ParseError:return []
    for el in root.iter():el.tag=el.tag.split('}')[-1]
    ids=[e.text for e in root.findall('./front/article-meta/article-id') if e.get('pub-id-type') in ('pmcid','pmc')]
    if not any(k and k+'.txt'==row['paper'] for k in ids):return []
    body=root.find('body')
    if body is None:return []
    elements=[e for e in body.iter() if e.tag in ('tr','p','title') and e.find('.//table') is None and content(e)]
    if [content(e) for e in elements]!=lines:return []
    index={e:i for i,e in enumerate(elements,1)}
    target=numbers(re.sub(r'\[\d+\]','',row['claim']))
    keys=lambda s:set(re.findall('[a-z]{4,}',s.lower()))-{'from','with','were','study','group','mean','total','that'}
    wanted=keys(row['claim']+' '+(row.get('header') or ''))
    hits=[]
    for tab in body.iter('table'):
        head=tab.find('thead')
        if head is None:continue
        headings=[index[e] for e in head.iter('tr') if e in index]
        if not headings:continue
        shared=wanted&keys(content(head))
        for r in tab.iter('tr'):
            if r not in index or index[r] in headings:continue
            s=lines[index[r]-1]
            vals=target&numbers(s)
            words=wanted&keys(s)
            if not vals and not words:continue
            score=sum(4 if n%1 else 1 for n in vals)+len(words)*2+len(shared)
            hits.append((score,dict(header_lines=headings,row_line=index[r],numbers=[str(x) for x in sorted(vals)])))
    return [v for _,v in sorted(hits,key=lambda x:-x[0])[:4]]
