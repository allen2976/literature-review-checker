"""Verified recovery for a single work directory with a trusted host session ID.

Host integration contract: REVIEW_HOST_SESSION_ID is opaque, session-unique,
stable across commands and never assigned by the agent. No ID => no recovery.
Checks detect stale/changed artifacts, not malicious rewriting of a workspace.

开发说明
借鉴 ChineseResearchLaTeX 的 research-literature-review 对只读输入和分阶段
恢复的处理。这里独立实现，仅在宿主绑定会话时启用。find 完成后保存检索结果，
pick 后固定初筛，open 每成功收齐一篇就记录原始字节和解析文本的 SHA-256。
正在执行但还没有写入检查点的请求不能复用。resume 严格检查参数顺序、脚本目录
中的 Python 文件及 SKILL.md、任务工作目录、宿主标识和各阶段产物。重试失败
的下载时继续用原题录，不重新检索。通过 epoch 和阅读记录摘要隔离复读批次。
中断日志保留在本地，不把宿主标识、旧阅读凭据或可恢复状态放入交付包。

这不是远程备份。云端重建清空目录、会话结束或宿主未提供标识时不能恢复。
同一工作目录内顺序运行命令；并发写入、主动改写运行环境与重放早期完整快照
不在完整性校验的保障范围内。回归命令为 python -B -m unittest discover -s tests。
"""
from pathlib import Path
import hashlib
import hmac
import json
import os
import tempfile

STATE=Path('.review-state.json')

def digest(data):
    return hashlib.sha256(data).hexdigest()

def fingerprint(value):
    return digest(json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode())

def host_session():
    value=os.environ.get('REVIEW_HOST_SESSION_ID','').strip()
    return digest(value.encode()) if value else None

def scripts():
    root=Path(__file__).resolve().parent
    return {p.name:digest(p.read_bytes()) for p in [*root.glob('*.py'),root/'SKILL.md']}

def save(state):
    stamp=hmac.new(os.environ['REVIEW_HOST_SESSION_ID'].encode(),fingerprint(state).encode(),'sha256').hexdigest()
    with tempfile.NamedTemporaryFile(dir='.',mode='w',encoding='utf8',delete=False) as f:
        json.dump(dict(content=state,stamp=stamp),f,ensure_ascii=False)
    Path(f.name).replace(STATE)

def record(state,stage,*files):
    for name in files:
        state['files'][name]=digest(Path(name).read_bytes())
    state['stage']=stage
    save(state)

def begin(args):
    if not host_session():
        return None
    state=dict(task=fingerprint(args),session=host_session(),root=str(Path.cwd().resolve()),
               scripts=scripts(),files={},saved={},epoch=0,shown=None)
    record(state,'find','study.json')
    return state

def checkpoint_file(state,k,meta):
    if state is not None and 'missing' not in meta:
        state['saved'][k]=meta
        record(state,'opening',meta['file'],k+'.json')

def shown_hash():
    return digest(Path('shown.txt').read_bytes()) if Path('shown.txt').exists() else None

def load(cmd,args):
    if not STATE.exists():
        if cmd=='resume' or host_session():
            raise ValueError('no bound checkpoint; use a fresh directory')
        return None
    package=json.loads(STATE.read_bytes())
    state=package['content']
    if not host_session() or state['session']!=host_session() or state['root']!=str(Path.cwd().resolve()):
        raise ValueError('different or unavailable host session or directory')
    stamp=hmac.new(os.environ['REVIEW_HOST_SESSION_ID'].encode(),fingerprint(state).encode(),'sha256').hexdigest()
    if not hmac.compare_digest(package['stamp'],stamp):
        raise ValueError('checkpoint changed')
    if state['scripts']!=scripts():
        raise ValueError('scripts changed')
    if cmd=='resume' and state['task']!=fingerprint(args):
        raise ValueError('task mismatch; copy the exact original find arguments')
    for name,expected in state['files'].items():
        path=Path(name)
        if path.name!=name or path.is_symlink() or not path.is_file() or digest(path.read_bytes())!=expected:
            raise ValueError('checkpoint file changed: '+name)
    stages={'find':{'pick'},'pick':{'open'},'opening':set(),'ready':{'read','seal'}}
    if state['stage'] not in stages or Path('result.zip').exists():
        raise ValueError('finished or invalid checkpoint')
    if cmd!='resume' and cmd not in stages[state['stage']]:
        raise ValueError('unexpected stage; resume the original task')
    if cmd!='resume' and state['shown']!=shown_hash():
        raise ValueError('reading log changed; resume then reread')
    return state

def restart(state):
    # Never restore an earlier reading receipt. Prior logs remain available locally.
    shown=Path('shown.txt')
    if shown.exists():
        archive=Path('.shown-'+os.urandom(8).hex()+'.txt')
        shown.rename(archive)
    state['shown']=None
    state['epoch']+=1
    save(state)
