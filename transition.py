"""Cross-check successful read commands against the expected article batches."""
import hashlib,json
from pathlib import Path

def audit(runs,docs):
    valid=[x for x in runs if x['exit']==0]
    commands=[x['cmd'][1] for x in valid]
    if 'find' not in commands:
        if any(c!='seal' for c in commands):raise ValueError('缺少成功的检索命令')
        return {'verified':False,'reason':'仅导入终稿，无独立阅读日志'}
    if commands.count('open')>1:raise ValueError('重复复筛')
    start=max((i for i,c in enumerate(commands) if c in ('open','resume')),default=-1)
    if start<0:raise ValueError('缺少复筛或恢复')
    covered={k:set() for k in docs}
    count=0
    for r in valid[start+1:]:
        if r['cmd'][1]!='read':continue
        args=r['cmd'][2:]
        if not args or args[0] not in docs:raise ValueError('未知阅读对象')
        k=args[0];frames=docs[k]
        n=int(args[1]) if len(args)>1 else 1
        if not 1<=n<=len(frames):raise ValueError('阅读位置越界')
        indices=r.get('parts',[n])
        if not indices or indices!=list(range(n,n+len(indices))) or indices[-1]>len(frames):
            raise ValueError('批次不连续')
        mode=args[2] if len(args)>=3 else None
        if mode not in (None,'batch','compact') or len(args)>4:raise ValueError('阅读参数无效')
        if len(indices)>1 and not mode:raise ValueError('单批命令不能声明多批')
        if 'parts' in r:
            s=''.join(frames[i-1]+f' Part {i}/{len(frames)}\n' for i in indices)
            if mode=='compact':
                from compact_read import render,restore
                packed=render(frames,indices)
                if restore(packed)!=s:raise ValueError('压缩文本不能还原')
                s=packed
            if mode:
                limit=int(args[3]) if len(args)==4 else 22080
                if not len(s)<=limit<=24000:raise ValueError('阅读输出超限')
                next_id=indices[-1]+1
                if next_id<=len(frames):
                    nxt=(render(frames,[next_id]) if mode=='compact'
                         else frames[next_id-1]+f' Part {next_id}/{len(frames)}\n')
                    if len(s)+len(nxt)<=limit:raise ValueError('阅读范围与字符预算不符')
            if len(s)!=r.get('characters') or hashlib.sha256(s.encode()).hexdigest()!=r.get('output_sha'):
                raise ValueError('阅读输出与原段不一致')
        elif mode:raise ValueError('连续阅读缺少输出校验记录')
        count+=1
        covered[k].update(indices)
    if any(len(covered[k])!=len(v) for k,v in docs.items()):raise ValueError('命令记录未覆盖全部原文批次')
    return dict(verified=True,read_commands=count,parts={k:len(v) for k,v in covered.items()},failed_commands=sum(r['exit']!=0 for r in runs))

def check(docs):
    p=Path('runs.jsonl')
    return audit([json.loads(s) for s in p.read_bytes().splitlines()] if p.exists() else [],docs)
