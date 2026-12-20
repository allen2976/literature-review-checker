"""Repair only identified lines of the last rejected draft in this run."""
import hashlib,json,re
from pathlib import Path

CACHE=Path('.failed-lines.json')
def digest(data):
    return hashlib.sha256(data).hexdigest()

def context():
    keys=['study.json','initial.json','screen.json','full.json','shown.txt','.review-state.json']
    return [digest(Path(name).read_bytes()) if Path(name).exists() else None for name in keys]

def prepare(raw):
    if not raw.startswith('FIX '):
        return raw
    lines=raw.splitlines()
    if CACHE.is_symlink() or not CACHE.is_file():raise ValueError('缺少本任务的失败草稿')
    saved=json.loads(CACHE.read_bytes())
    old=saved['draft']
    if saved['context']!=context() or lines[0]!='FIX '+digest(old.encode())[:16]:
        raise ValueError('草稿或阅读记录已变化，请重新提交全部行')
    changed=set()
    draft=old.splitlines()
    for line in lines[1:]:
        match=re.fullmatch(r'([1-9][0-9]*) (\S.*)',line)
        if not match:raise ValueError('修订格式为行号、空格、整行新内容')
        i=int(match[1])
        if i>len(draft) or i in changed:raise ValueError('行号越界或重复')
        changed.add(i)
        draft[i-1]=match[2]
    if not changed:raise ValueError('空修订')
    return '\n'.join(draft)

def remember(raw):
    if not raw.strip() or raw.lstrip().startswith('{') or len(raw)>100000:return
    if CACHE.is_symlink():return
    token=digest(raw.encode())[:16]
    with CACHE.open('w',encoding='utf8') as f:
        json.dump({'context':context(),'draft':raw},f,ensure_ascii=False)
    print('局部修订首行 FIX '+token+'，随后每行写原行号、空格、整行新内容。行号与首字段如下')
    print(' '.join(str(i)+':'+s.split()[0][:16] for i,s in enumerate(raw.splitlines(),1) if s.strip())[:900])
