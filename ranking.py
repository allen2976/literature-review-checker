"""Use correction contexts and article-local quantitative claims to choose external references."""
import re
def prioritize(root,spans,refs,archive):
    def text(p):return ' '.join(' '.join(p.itertext()).split()) if p is not None else ''
    def words(s):return set(re.findall(r'[a-z]{4,}',s.lower()))-{'table','review','with','that','this','intervention','after','mean','control','years','data','trial','study','group','from','reported'}
    notices=[p['text'] for n in archive.get('notices',[]) for p in n.get('evidence',[])]
    cue=words(' '.join(notices))
    best={}
    for el in root.iter('ref'):
        k=el.get('id')
        if k not in refs:continue
        name=text(el.find('.//surname')).lower()
        year=text(el.find('.//year'))
        title=words(refs[k].get('title',''))
        if not name or len(name)<3:continue
        named=re.compile(r'(?<![a-z])'+re.escape(name)+r'(?![a-z])',re.I)
        cited=any(named.search(s) for s in notices)
        for row in spans:
            s=row['text']
            direct=k in row['refs']
            inferred='表格' in row['risk'] and named.search(s[:85])
            if not direct and not inferred:continue
            basis='明确引文' if direct else '表格作者匹配，需确认'
            if inferred:
                years=re.findall(r'(?:19|20)\d\d',s[:70])
                if years and year and year not in years:basis+='，年份差异待查'
            score=(30 if cited else 0)+min(10,len(cue&words(s)))+min(4,len(cue&title))
            score+=4 if direct else 1
            if re.search(r'\d[\d,.]*\s*(?:million|billion|thousand|%|cases|episodes)|\b(?:half|third|twice|fold|majority)\b',s,re.I):score+=5
            if named.search(s):score+=2
            if inferred and year in s[:70]:score+=2
            if not direct and not cited and not title&words(s):continue
            if k not in best or best[k]['score']<score:best[k]=dict(id=k,score=score,at=row['at'],basis=basis,mentioned_in_notice=cited)
    return sorted(best.values(),key=lambda v:-v['score'])
