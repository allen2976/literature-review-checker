"""Compact line input for seal. No executable input or guessing of partial records."""
import json,re
def parse(raw,expected=6):
    if raw.lstrip().startswith('{'):
        return json.loads(raw)
    out={'claims':[],'synthesis':[]}
    for i,row in enumerate(raw.splitlines(),1):
        if not row.strip():continue
        try:
            tag,text=row.strip().split(None,1)
            if re.fullmatch(r'R[1-9]\d*\.[1-9]\d*',tag):
                out['claims'].append([tag,text])
            elif re.fullmatch(r'S[1-9]\d*(?:,[1-9]\d*)*',tag):
                out['synthesis'].append([text,list(map(int,tag[1:].split(',')))])
            elif tag in ('T','F','U'):
                out.setdefault('checks',[]).append([tag,text])
            elif tag in ('M','M?'):
                from stage_help import mass_line
                out['claims'].append(mass_line(text,tag=='M?'))
            elif tag in ('C','X','D'):
                value=json.loads(text)
                if not isinstance(value,list) or len(value) not in {'C':(3,4),'X':(4,),'D':(5,)}[tag]:raise ValueError()
                out.setdefault({'C':'claims','X':'intersections','D':'changes'}[tag],[]).append(value)
            else:raise ValueError()
        except ValueError as err:
            raise ValueError(f'第{i}行格式有误。M 或 M? 后接段号、对象及一个百分数，S 加事实号，T/F/U 后接理由，C/X/D 后接数组。') from err
    if not out['claims'] or not out['synthesis']:raise ValueError('缺正文事实或综合判断')
    if 'checks' in out and len(out['checks'])!=expected:raise ValueError(f'请按题目顺序列出{expected}条判断')
    return out
