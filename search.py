"""Read public arXiv and open Europe PMC only. Queries are English keywords."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead
import hashlib
import html
import json
import re
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
import xml.etree.ElementTree as ET

LOG = []
EPMC = 'https://www.ebi.ac.uk/europepmc/webservices/rest/'
ARXIV = 'https://export.arxiv.org/api/query?'
_arxiv_last = 0.
_ar = re.compile(r'(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v\d+)?')
_pm = re.compile(r'PMC\d+')

def _trusted(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.netloc not in {"arxiv.org","export.arxiv.org","www.ebi.ac.uk","pmc-oa-opendata.s3.amazonaws.com"}:
        raise ValueError("untrusted URL")
    return url

class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, _trusted(newurl))

def _get(url, ceiling=8_000_000, timeout=30):
    """Retry this public GET only. Keep one audit entry per actual request."""
    for attempt in range(1, 4):
        entry = dict(url=url, timeout=timeout, attempt=attempt)
        try:
            return _request(url, ceiling, timeout, entry)
        except (OSError, IncompleteRead) as exc:
            if isinstance(exc, HTTPError):
                entry['status'] = exc.code
                exc.close()
            wait = _backoff(exc, attempt, timeout, entry)
            if wait is None:
                if isinstance(exc, IncompleteRead):
                    raise OSError("incomplete response") from exc
                raise
            entry['retry_after_seconds'] = wait
            time.sleep(wait)


def _backoff(exc, attempt, timeout, entry):
    if attempt >= 3:
        return None
    delay = 2 ** (attempt - 1)
    if isinstance(exc, HTTPError):
        if exc.code not in (408, 429, 500, 502, 503, 504):
            return None
        hint = (exc.headers or {}).get('Retry-After')
        if hint is not None:
            entry['server_retry_after'] = hint
            try:
                requested = (int(hint) if hint.strip().isdigit() else
                             (parsedate_to_datetime(hint) - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                return None
            if requested > 10:
                entry['retry_skipped'] = 'server wait exceeds local budget'
                return None
            delay = max(delay, requested)
    else:
        reason = exc.reason if isinstance(exc, URLError) else exc
        if not isinstance(reason, (TimeoutError, ConnectionResetError, ConnectionAbortedError, IncompleteRead)):
            return None
        # An automatic arXiv probe already has a fallback. Avoid tripling socket timeouts.
        if isinstance(reason, TimeoutError) and (timeout <= 8 or attempt > 1):
            return None
    return delay


def _request(url, ceiling, timeout, entry):
    global _arxiv_last
    if url.startswith(ARXIV):
        time.sleep(max(0.,3.1 - (time.monotonic()-_arxiv_last)))
        _arxiv_last = time.monotonic()
    entry['utc'] = datetime.now(timezone.utc).isoformat()
    LOG.append(entry)
    start = time.monotonic()
    try:
        req = Request(_trusted(url),headers={'User-Agent':'LiteratureReviewChecker/1.0'})
        with build_opener(Redirect).open(req,timeout=timeout) as response:
            entry.update(status=response.status,final=_trusted(response.url))
            data = response.read(ceiling+1)
            if not data or len(data)>ceiling:
                raise ValueError("empty or oversized response")
            entry.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
            return data
    except Exception as exc:
        entry['error']=str(exc)
        raise
    finally:
        entry['seconds']=round(time.monotonic()-start,3)

def _clean(s):
    return ' '.join(html.unescape(re.sub('<[^>]+>', ' ', s or '')).split())

def _records(words, n, source, *, auto=False):
    if source == 'arxiv':
        params = {'search_query':'all:'+' '.join(words),'max_results':n}
        # Bound the initial socket wait when another index is available.
        root=ET.fromstring(_get(ARXIV+urlencode(params), timeout=8 if auto else 30))
        for e in root.findall('{*}entry'):
            val=lambda field: ' '.join((e.findtext('{*}'+field) or '').split())
            id_=val('id').split('/abs/')[-1]
            if _ar.fullmatch(id_):
                yield dict(id='arXiv:'+id_,title=val('title'),abstract=val('summary'),
                           url='https://arxiv.org/abs/'+id_,year=int(val('published')[:4]))
    else:
        q=' AND '.join('TITLE_ABS:"'+w+'"' for w in words)+' AND OPEN_ACCESS:Y AND IN_EPMC:Y'
        params={'query':q,'format':'json','resultType':'core','pageSize':n}
        data=json.loads(_get(EPMC+'search?'+urlencode(params)))
        for e in data['resultList']['result']:
            id_=e.get('pmcid') or ''
            if _pm.fullmatch(id_) and e.get('isOpenAccess')=='Y':
                yield dict(id=id_,title=_clean(e.get('title')),abstract=_clean(e.get('abstractText')),
                           url='https://europepmc.org/articles/'+id_,year=int(e.get('pubYear') or 0),
                           **({'doi':e['doi']} if e.get('doi') else {}))

def route(query, source='auto'):
    """Parse a source directive before tokenization. Never silently widen it."""
    query=query.strip()
    if '::' in query:
        prefix,query=query.split('::',1)
        chosen={'arxiv':'arxiv','pmc':'epmc'}.get(prefix.strip().casefold())
        if not chosen or source not in ('auto',chosen) or '::' in query:
            raise ValueError('unknown or conflicting source; use arxiv:: or pmc::')
        source=chosen
    return query.strip(),source

def search(query,limit=9,source='auto',*,cache=None,trace=None):
    """Use short keywords. Explicit source chooses arxiv or epmc. Invalid or unavailable sources raise."""
    query,source=route(query,source)
    if not 1 <= limit <= 50 or source not in ('auto','arxiv','epmc'):
        raise ValueError("limit 1..50, source auto/arxiv/epmc")
    words = list(dict.fromkeys(w for w in re.findall(r'[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*',query)
                               if w.lower() not in ('and','or','not','of','the','in','on','for','with','a')))
    if not 1<=len(words)<=15:
        raise ValueError('use 1..15 English keywords, not an entire question')
    seen=set()
    rows=[]
    errors=[]
    for src in (('arxiv','epmc') if source=='auto' else (source,)):
        size=limit if src=='arxiv' else min(limit+5,55)
        # Local to one find command. Keep distinct phrases and repositories separate.
        key=(src,tuple(w.casefold() for w in words),size)
        reuse=cache is not None and key in cache
        attempt=dict(source=src,reused=reuse)
        if trace is not None:trace.append(attempt)
        try:
            batch=cache[key] if reuse else list(_records(words,size,src,auto=source=='auto'))
            if cache is not None:cache[key]=batch
            attempt['received']=len(batch)
        except (OSError,ValueError,ET.ParseError,KeyError) as exc:
            attempt['error']=str(exc)
            errors.append(src+' '+str(exc))
            continue
        for r in batch:
            key=re.sub(r'\W','',r['title'].casefold())
            if not key or not r['abstract'] or key in seen or r['id'] in seen:
                continue
            seen.update((key,r['id']))
            rows.append(r)
            if len(rows)==limit:
                return rows
    if errors and not rows:
        raise RuntimeError(' | '.join(errors))
    return rows

def fetch(record):
    """Construct a canonical URL from a validated ID, never follow model-supplied URLs."""
    id_=record['id']
    if id_.startswith('arXiv:') and _ar.fullmatch(id_[6:]):
        data=_get('https://arxiv.org/pdf/'+id_[6:],40_000_000)
        if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:
            raise ValueError('invalid PDF')
        return data,'pdf'
    if _pm.fullmatch(id_):
        # PMC's open JATS archive, version 1. Retain checksums, do not assume it is latest.
        try:
            data=_get(f'https://pmc-oa-opendata.s3.amazonaws.com/{id_}.1/{id_}.1.xml',30_000_000)
        except (OSError,ValueError):
            data=_get(EPMC+id_+'/fullTextXML',30_000_000)
        root=ET.fromstring(data)
        ids=[(e.text or '').strip().removeprefix('PMC') for e in root.findall('.//{*}article-id')
             if e.get('pub-id-type') in ('pmc','pmcid')]
        if id_[3:] not in ids or root.find('{*}body') is None:
            raise ValueError('wrong article or missing body')
        return data,'xml'
    raise ValueError('invalid public article identifier')
