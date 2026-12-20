"""Check public article identity locally, before admitting a full text.

No DOI resolution, PDF execution or calls to other services. XML authority is
the article's own JATS metadata. A PDF claim requires first-page evidence;
a watermark need not appear in the extracted text.
"""
import re
import xml.etree.ElementTree as ET
from reader import title_key

_ARX = r'(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v\d+)?'
_STAMP = re.compile(
    rf'arxiv\s*:\s*({_ARX})(?:\s+\[[\w.-]+\])?'
    r'(?:\s+\d{1,2}\s+[a-zA-Z]{3,9}\s+\d{4})?', re.I)
_STOP = re.compile(r'^(?:(?:\d+|[IVX]+)[.)]?\s*)?'
                   r'(?:references|bibliography|literature cited|参考文献|引用文献|appendix|附录)\b', re.I)
_BODY = re.compile(r'^(?:(?:\d+|[IVX]+)[.)]?\s*)?'
                   r'(?:abstract|summary|introduction|background|results|methods|摘要|引言)\b', re.I)


def _check(ok, why):
    if not ok:
        raise ValueError(why)


def _doi(s):
    if not s:
        return None
    _check(isinstance(s,str),'invalid DOI')
    ident=re.sub(r'^(?:doi\s*:\s*|https?://(?:dx\.)?doi\.org/)', '', s.strip(),flags=re.I)
    _check(re.fullmatch(r'10\.\d{4,9}/[^\s<>"]+',ident),'invalid DOI')
    return ident.casefold()


def _pmc(s):
    m=re.fullmatch(r'(?:PMC)?([0-9]+)',s.strip(),re.I)
    _check(m,'invalid PMCID')
    return 'PMC'+m[1]


def _one(values,field):
    s=set(values)
    _check(len(s)<=1,'conflicting '+field)
    return next(iter(s),None)


def _xml(data,record,matched,missing):
    # Ignore cited articles, corrections, sub-articles and linked translations.
    _check(b'<!ENTITY' not in data.upper(), 'XML entity declaration')
    try:
        root=ET.fromstring(data)
    except (ET.ParseError,LookupError,UnicodeError) as err:
        raise ValueError('invalid article XML') from err
    metas=root.findall('./{*}front/{*}article-meta')
    _check(root.tag.split('}')[-1]=='article' and len(metas)==1 and
           root.find('./{*}body') is not None,'missing or ambiguous primary article')
    meta=metas[0]
    ids={}
    for e in meta.findall('./{*}article-id'):
        k=e.get('pub-id-type','').strip().lower()
        value=''.join(e.itertext()).strip()
        if value:
            ids.setdefault(k,[]).append(value)
    versions=ids.get('pmcid-ver',[])
    for s in versions:
        _check(re.fullmatch(r'PMC[0-9]+\.\d+',s,re.I),'invalid PMCID version')
    _one([x.casefold() for x in versions],'PMCID versions')
    pmcid=_one([_pmc(s) for s in ids.get('pmc',[])+ids.get('pmcid',[])]
               +[_pmc(s.split('.')[0]) for s in versions],'PMCID')
    if pmcid:
        _check(pmcid==record['id'],'PMCID mismatch')
        matched.append('pmcid')
    else:
        missing.append('xml.pmcid')
    pmid=_one(ids.get('pmid',[]),'PMID')
    if record.get('pmid'):
        if pmid:
            _check(str(record['pmid']).strip()==pmid,'PMID mismatch')
            matched.append('pmid')
        else:
            missing.append('xml.pmid')
    titles=meta.findall('./{*}title-group/{*}article-title')
    _check(len(titles)==1 and title_key(''.join(titles[0].itertext()))==title_key(record['title']),
           'missing or mismatched XML title')
    matched.append('title')
    return _one([_doi(s) for s in ids.get('doi',[])],'DOI')


def _pdf(data,record,rows,matched,missing):
    _check(data.startswith(b'%PDF-') and b'%%EOF' in data[-4096:],'invalid PDF envelope')
    # reader.parse has already produced page-local paragraphs. Never scrape
    # raw bytes for IDs: they may come from links, metadata or embedded files.
    front=[]; stamps=[]; dois=[]; body=False
    for row in rows:
        if row.get('page')!=1:
            break
        section=(row.get('section') or '').strip()
        text=' '.join(row['text'].split())
        if _STOP.match(section) or _STOP.match(text):
            break
        body=body or bool(_BODY.match(section) or _BODY.match(text))
        stamp=_STAMP.fullmatch(text)
        if stamp:
            # A dated, categorized watermark may follow the abstract. Bare
            # arXiv mentions in the body cannot establish a paper's identity.
            if not body or re.search(r'\[[\w.-]+\]\s+\d{1,2}\s+\w+\s+\d{4}$',text):
                stamps.append(stamp[1].casefold())
            continue
        if body:
            continue
        if re.fullmatch(r'(?:doi\s*:\s*|https?://(?:dx\.)?doi\.org/)10\.\S+',text,re.I):
            dois.append(_doi(text))
        elif len(front)<5:
            front.append(re.split(r'\b(?:Abstract|References|Bibliography)\b',text,1,re.I)[0])
    title=title_key(record['title'])
    head=title_key(' '.join(front)[:2500])
    # A title mentioned later in running prose or references is not a match.
    _check(head==title or any(head.startswith(title+sep) for sep in (' ','. ',': ')),
           'first-page title mismatch or unavailable')
    matched.append('title')
    target=record['id'][6:].casefold()
    for actual in stamps:
        _check(re.sub(r'v\d+$','',actual)==re.sub(r'v\d+$','',target),'arXiv ID mismatch')
        if re.search(r'v\d+$',target) and re.search(r'v\d+$',actual):
            _check(actual==target,'arXiv version mismatch')
    _one([s for s in stamps if re.search(r'v\d+$',s)],'arXiv versions')
    if stamps:
        matched.append('arxiv')
        if re.search(r'v\d+$',target) and target not in stamps:
            missing.append('pdf.version')
    else:
        missing.append('pdf.arxiv')
    return _one(dois,'DOI')


def verify(record,data,kind,rows):
    """Return local comparison evidence. Missing fields never count as matches."""
    _check(isinstance(record,dict) and isinstance(record.get('id'),str)
           and isinstance(record.get('title'),str) and title_key(record['title']),
           'missing bibliographic identity')
    _check(isinstance(data,bytes) and data and isinstance(rows,(list,tuple)) and rows
           and all(isinstance(r,dict) and isinstance(r.get('text'),str) and
                   isinstance(r.get('section') or '',str) for r in rows)
           and any(r['text'].strip() for r in rows),'missing full text')
    ident=record['id']
    matched=[];missing=[]
    if kind=='xml':
        _check(re.fullmatch(r'PMC[0-9]+',ident),'expected PMCID')
        if record.get('pmcid'):
            _check(_pmc(str(record['pmcid']))==ident,'record PMCID mismatch')
        url='https://europepmc.org/articles/'+ident
        found=_xml(data,record,matched,missing)
    elif kind=='pdf':
        _check(re.fullmatch('arXiv:'+_ARX,ident),'expected arXiv identifier')
        url='https://arxiv.org/abs/'+ident[6:]
        found=_pdf(data,record,rows,matched,missing)
    else:
        raise ValueError('unsupported source type')
    if record.get('url'):
        _check(record['url']==url,'record URL mismatch')
    else:
        missing.append('record.url')
    expected=_one([_doi(record[k]) for k in ('doi','DOI') if record.get(k)],'record DOI')
    if not expected:
        missing.append('record.doi')
    if not found:
        missing.append(kind+'.doi')
    if expected and found:
        _check(found==expected,'DOI mismatch')
        matched.append('doi')
    return dict(id=ident,status='partial' if missing else 'matched',matched=matched,
                missing=missing,doi=found)
