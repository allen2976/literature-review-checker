"""Verify each proposed edit against the original JATS occurrence, never infer semantics."""
import json,sys,re
from pathlib import Path
import xml.etree.ElementTree as ET
from probe import content,ordered_nodes
def norm(s):return ' '.join(s.split())
def table_anchor(root,e,r):
    from urllib.parse import urlsplit
    if e.tag!='tr' or len(e)<2 or e.find('.//xref') is not None:return False
    text=lambda x:' '.join(''.join(x.itertext()).split()) if x is not None else ''
    who,year=text(e[0]).casefold(),text(e[1])
    if len(who)<3 or not re.fullmatch(r'(19|20)\d\d',year):return False
    refs=[a for a in root.iter('ref') if text(a.find('.//surname')).casefold()==who and text(a.find('.//year'))==year]
    if len(refs)!=1 or refs[0].get('id')!=r['ref']:return False
    pc=text(refs[0].find('.//pub-id[@pub-id-type="pmcid"]'))
    link=urlsplit(r.get('url',''))
    if not re.fullmatch(r'PMC\d+',pc) or link.scheme!='https':return False
    if (link.hostname,link.path.rstrip('/')) not in {('pmc.ncbi.nlm.nih.gov','/articles/'+pc),('pmc-oa-opendata.s3.amazonaws.com',f'/{pc}.1/{pc}.1.xml'),('www.ebi.ac.uk',f'/europepmc/webservices/rest/{pc}/fullTextXML')}:return False
    # No silent fallback. A second pass needs a recorded binding and verified local text.
    if r.get('table_source')!=pc or r.get('source_checked') is not True:return False
    return True


def check(raw,r):
    root=ET.fromstring(raw)
    for e in root.iter():e.tag=e.tag.split('}')[-1]
    items=[e for area,nodes in ordered_nodes(root) for e in nodes]
    at=r['at']
    if type(at)!=int or not 1<=at<=len(items):return '位置越界'
    e=items[at-1]
    if e.find('.//table') is not None:return '需定位到表内具体行'
    if r['ref'] not in {x.get('id') for x in root.iter('ref')}:return '参考文献不存在'
    marked=[]
    for x in e.iter('xref'):
        if r['ref'] not in x.get('rid','').split():continue
        saved=x.text
        x.text='@CITE@'+(saved or '')
        s=content(e)
        x.text=saved
        for part in ([s] if e.tag=='tr' else re.split(r'(?<=[.!?])\s+(?=[A-Z])',s)):
            if '@CITE@' in part:marked.append(norm(part.replace('@CITE@','')))
    if not marked and table_anchor(root,e,r):
        marked.append(norm(content(e)))
        r['anchor_basis']='表内首列作者、第二列年份、唯一书目及PMC全文标识'
    if not marked:return '该处没有直接引文，人工核对作者年份'
    if norm(r['claim']) not in marked:return '句子或表格行与该引文不一致'
    if not norm(r['target']) or norm(r['target']) not in norm(r['claim']):return '被修改字段不在原句'
    if not all(r.get(k,'').strip() for k in ['fix','reason','url','evidence']):return '缺修订或原研究依据'
    return '定位通过'
if __name__=='__main__':
    raw=Path(sys.argv[1]).read_bytes()
    rows=json.loads(Path(sys.argv[2]).read_bytes())
    for r in rows:
        if r['verdict']=='错引':
            try:state=check(raw,r)
            except (KeyError,TypeError,AttributeError):state='字段缺失或格式错误'
            r['location_check']=state
            if state!='定位通过':
                r.update(verdict='待核',proposed_fix=r.get('fix',''),fix='')
    print(json.dumps(rows,ensure_ascii=False,indent=2))
