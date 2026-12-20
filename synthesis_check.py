"""Conservative checks for one outcome being attributed to multiple subjects.

Only explicit, shared affirmative assertions are checked. We require a named
comparison or unambiguous evidence labels. We do not infer latency from FPS,
derive recall from precision, or assess whether a measured value is 'good'.
"""
import re
import unicodedata

_METRICS = {
    '延迟': r'延迟|时延|延时|响应时间|单帧耗时|latenc(?:y|ies)|response time',
    '吞吐': r'吞吐|帧率|帧每秒|每秒.{0,8}帧|throughput|\bfps\b|frames per second',
    '准确率': r'准确率|正确率|准确度|\baccuracy\b',
    '召回率': r'召回率|查全率|\brecall\b',
    '精确率': r'精确率|查准率|\bprecision\b',
    '功耗': r'功耗|功率消耗|power consumption',
    '能耗': r'能耗|能量消耗|energy consumption',
}
_SHARED = re.compile(r'均(?!值|方|匀|线|衡|数|等|分)|都(?!市)|皆|无一例外|\bboth\b')
_DOUBT = re.compile(r'未能|无法|不(?:能|足|可|代表|意味着|保证|一定|说明|等于|必然|支持|表明)|难以|尚待|有待|待核|是否|假设|若|仅凭|没有证据|证据不足|并非|不宜|未必|不能推断|尚不|不确定|[?？]')
_ABSENT = re.compile(r'(?:没有|未|无)(?:单独|分别|明确|直接|实际|完整|独立)?(?:给出|测量|报告|披露|列出|提供|记录|实测|测得|说明|测试|注明|测|报)|未知|缺报|待核|不详|无数据|not (?:measured|reported|available)|unreported')
_DESKTOP = re.compile(r'桌面|台式|独立显卡|显卡|(?:rtx|gtx)\s*\d+|desktop')
_EDGE = re.compile(r'边缘(?!检测|引导|特征|提取|增强|轮廓|分割|信息|纹理)|嵌入式|jetson|edge device|embedded')
_PAIR = re.compile(r'(?:(?:模型|方法|平台|设备|处理|方案|机型|系统|组别|组)\s*[a-z甲乙丙丁](?![a-z0-9])|(?:(?<![a-z0-9])[a-z甲乙丙丁]|试验|实验|干预|治疗|对照|观察|安慰剂|高剂量|低剂量|基线)(?:组|平台|设备|模型|方法|方案))')
_MANY = re.compile(r'两(?:个|种|台|款|类|套)?(?:平台|设备|方法|模型|组|系统|方案|机型)|两者|二者|各组|各平台|各设备|两项研究|各模型|\bboth\b')
_SPLIT = re.compile(r'[。;；\n]|(?:但是|而且仅|但|然而|而仅|却|whereas|however)')

def _norm(text):
    return unicodedata.normalize('NFKC',text).casefold()

def _labels(text):
    labels={re.sub(r'\s+','',m.group()) for m in _PAIR.finditer(text)}
    if _EDGE.search(text):labels.add('边缘平台')
    if _DESKTOP.search(text):labels.add('桌面平台')
    return labels

def _measures(text):
    metrics=set()
    for piece in re.split(r'[,;。]|\bbut\b',text):
        if not _ABSENT.search(piece) and not _DOUBT.search(piece):
            metrics.update(k for k,p in _METRICS.items() if re.search(p,piece))
    return metrics

def _evidence_units(item):
    text=_norm(item['text'])
    labels=_labels(text)
    # The quoted passage can span several hardware setups or other models.
    # Prefer explicit fact labels; only use a single-context quote as fallback.
    quote=_norm(item.get('quote',''))
    if len(labels)<=1:
        fallback=_labels(quote)
        if not labels and len(fallback)==1:labels=fallback
        metrics=_measures(text)
        if labels==fallback and len(labels)==1 and not _ABSENT.search(text):
            metrics.update(_measures(quote))
        if labels:yield next(iter(labels)),metrics
        return
    for part in re.split(r'[;。]|(?:而|但|相比之下)',text):
        local=_labels(part)
        if len(local)==1:yield next(iter(local)),_measures(part)

def check(text,indices,evidence):
    """Check 1-based references. On suspicion request narrower prose or evidence."""
    if not indices or any(type(i) is not int or not 1<=i<=len(evidence) for i in indices):
        raise ValueError('综合判断的事实序号无效')
    refs={}
    for i in indices:
        for label,metrics in _evidence_units(evidence[i-1]):
            refs.setdefault(label,[]).append((i,metrics))
    if len(refs)<2:return None
    for clause in _SPLIT.split(_norm(text)):
        match=_SHARED.search(clause)
        if not match or _DOUBT.search(clause) or re.search(r'\b(not|cannot|whether|only)\b',clause):continue
        # Restrict scope to the shared predicate, not a later subject's clause.
        pred=clause[match.end():].split(',',1)[0]
        head=clause[:match.start()]
        if _ABSENT.search(pred) or re.search('分别|各自|前者|后者|不能|并无|不代表|并不',pred):continue
        labels=_labels(head)&refs.keys()
        if len(labels)<2:
            if not _MANY.search(head+match.group()) or len(refs)!=2:continue
            labels=set(refs)
        groups={k:set().union(*(ms for _,ms in refs[k])) for k in labels}
        # Only check a target if some subject supplies it, or if all provide
        # throughput but a separate latency result is claimed.
        for metric in sorted(_measures(pred)):
            available=[k for k,ms in groups.items() if metric in ms]
            if not available and not (metric=='延迟' and all('吞吐' in ms for ms in groups.values())):continue
            missing=[k for k,ms in groups.items() if metric not in ms and ms]
            if missing:
                details='、'.join(k+'（事实'+','.join(str(i) for i,_ in refs[k])+'）' for k in sorted(missing))
                hint='吞吐不能直接证明低延迟。' if metric=='延迟' else ''
                raise ValueError(f'{details}缺少{metric}的直接依据。{hint}请分对象陈述或补引同条件结果。')
    return None
