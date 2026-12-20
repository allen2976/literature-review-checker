"""Review-side chronological consistency and comparison linkage. Screening only."""
import re
def before(row):
    c=row['claim'];head=row.get('header') or ''
    if '|' not in c or row.get('multi'):return {}
    cells=c.split('|')
    year=re.search(r'\b(19\d{2}|20\d{2})\b',cells[0])
    z={}
    if year and re.search(r'search|database|date range|literature',head,re.I):
        for cell in cells[1:]:
            end=re.search(r'\b(?:up to|until|through|to the end of|searched to)\s+(?:[a-z]+\s+)?(19\d\d|20\d\d)\b',cell,re.I)
            if end and int(end[1])>int(year[1])+1:z['检索晚于发表']=55
    # Match a table's leading named study against the first author, even without et al.
    author=row['reference'].get('first_author','')
    if author and year and not re.search(r"^(method|model|algorithm|dataset)",head,re.I) and re.fullmatch(r'[A-Za-zÀ-ž-]{3,}\s*[( ]*',cells[0][:year.start()]):
        from difflib import SequenceMatcher
        name=cells[0][:year.start()].strip(' (').lower()
        if min(len(name),len(author))>=2 and max(len(name),len(author))>=4 and SequenceMatcher(None,name,author.lower()).ratio()<.62 and name not in author.lower() and author.lower() not in name:
            z['表中作者不同']=32
    if re.search(r'\bmean (?:age|duration|weight|height)\s*[:=]?\s*\d+(?:\.\d+)?\s*[-–]\s*\d+',c,re.I):
        z['均值写成区间']=32
    if re.search(r'\b(?:correlat\w+|r\s*=)',c,re.I) and re.search(r'\bgroup\s*:',c,re.I) and re.search(r'\b(?:vs|versus|sham|placebo)\b',c,re.I):
        z['相关分析与组内效应']=32
    # Distinguish controls selected by baseline status from randomized groups.
    if re.search(r'\b(?:controls|matched controls|control subjects)\b',c,re.I) and re.search(r'\b(?:sham|placebo)\b',c,re.I) and re.search(r'\b(?:volumes?|structures?|density|anatomical|morpholog\w*)\b',c,re.I):
        z['基线对照与干预分组']=36
    return z
def after(row):
    c=row['claim'];a=(row.get('record') or {}).get('abstractText') or ''
    z={}
    if not a or '|' not in c:return z
    if re.search(r'randomi[sz]|trial|sham|placebo',a,re.I) and not re.search(r'meta.analysis|systematic review|pooled analysis',a,re.I) and re.search(r'\b(?:v(?:s\.?|ersus)|sham|placebo)\b',c,re.I) and len(re.findall(r'\bn\s*=\s*\d+',a,re.I))>=3 and len(re.findall(r'\bn\s*=\s*\d+',c,re.I))<3:z['多臂试验归属']=42
    if re.search(r'less effective than|more effective than|superior to|inferior to|compared (?:with|to)',a,re.I):
        effects=lambda s:set(re.findall(r'(?:[gG]|SMD|MD|RR|HR|OR)\s*[=:]\s*([−-]?\d+\.\d+)',s))
        if len(effects(c)&effects(a))>=2:z['多比较共用效应量']=46
    if re.search('photocatal|photo.catal',c,re.I) and re.search('persulfate|fenton|electrochem|adsorben|biodegradation',a,re.I) and not re.search(r'photo|irradiat|light|ultraviolet',a,re.I):
        z['处理工艺区别']=39
    # Do not infer a conflict from rounding alone. Surface the paired time for review.
    if re.search(r'%|removal|efficiency|yield|conversion|recovery',c+' '+(row.get('header') or ''),re.I):
        duration=lambda t:{float(n)*factor[u.lower()] for n,u in re.findall(r'(\d+(?:\.\d+)?)\s*(min|mins|minutes?|h|hrs?|hours?)\b',t,re.I)}
        factor={k:1 for k in ['min','mins','minute','minutes']}
        factor.update({k:60 for k in ['h','hr','hrs','hour','hours']})
        times=duration(c)
        pct=re.findall(r'(?:^|\|)\s*(\d{1,3}(?:\.\d+)?)\s*%?\s*(?=\||$)',c)+re.findall(r'(\d+(?:\.\d+)?)\s*%',c)
        for sentence in re.split(r'(?<=[.!?])\s+|[…]',a):
            if not times or not duration(sentence) or times&duration(sentence):continue
            if any(abs(float(m)-float(n))<=.5 for m in re.findall(r'(\d+(?:\.\d+)?)\s*%',sentence) for n in pct):
                z['近似百分数不同时间']=38
    return z
