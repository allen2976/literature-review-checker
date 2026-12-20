"""Prefer inspectable sources on close calls. No labels or per-paper rules."""
import re
def concrete(z):
    direct={'独立样本列不一致','汇总与单项研究','同值多测试集','属名分歧','同数异指标','数字相同单位不同','总量须单列'}
    found=direct.intersection(z)
    if z.get('署名需核',0)>=30:found.add('署名需核')
    if '干预时间需区分随访' in z and '相同时长单位数值不同' in z:found.add('时程偏差')
    return sorted(found)
def accessible(x):
    return bool(x.get('reference',{}).get('pmcid') or (x.get('record') or {}).get('pmcid'))
def checkable(x):
    a=(x.get('record') or {}).get('abstractText') or ''
    if accessible(x):return 2
    if not a:return 0
    return 1
def refine(pool,selected):
    selected=list(selected)
    # A reserve may displace an initial choice if it has a specific mismatch,
    # better evidence or a clear advantage on the same source tier.
    def order(x):
        return bool(x.get('protect')),bool(concrete(x['review_signals'])),checkable(x),x['review_score']
    old=sorted([x for x in pool if x['initial'] and x not in selected],key=order,reverse=True)
    new=sorted([x for x in selected if not x['initial']],key=order)
    assert len(new)==len(old)
    for prior,candidate in zip(old,new):
        why=''
        p=order(prior);c=order(candidate)
        gap=c[-1]-p[-1]
        if p[0]:why='初选存在需保留的具体冲突'
        elif c[0]:pass
        elif p[1] and not c[1] and p[2]:why='初选有独立疑点，替补只有一般信号'
        elif c[1] and c[2]:pass
        elif p[2]>c[2] and gap<15:why='证据可得性下降且没有明显新疑点'
        elif p[2]==c[2] and gap<4:why='同等证据下分数接近'
        elif c[2]==0 and p[2]>0:why='替补缺可核对材料'
        note=dict(initial=prior['ref'],reserve=candidate['ref'],advantage=round(gap,2),
                  reason=why or '替补存在具体疑点、来源较完整或分数优势',changed=not bool(why))
        candidate['comparison']=prior['comparison']=note
        if why:selected[selected.index(candidate)]=prior
    # At most one close call. Do not crowd out hard discrepancy signals.
    limit=max(1,len(selected)//2)
    def potential(x):
        return x['review_score']+4*int(x['initial'])
    reserve=[x for x in pool if x not in selected and accessible(x) and x['review_score']>=30]
    reserve.sort(key=potential,reverse=True)
    for prior in sorted(selected,key=potential):
        if accessible(prior) or prior.get('protect') or concrete(prior['review_signals']):continue
        better=next((x for x in reserve if x['review_score']+15>=prior['review_score']
                     and sum(not y['initial'] for y in selected if y!=prior)+int(not x['initial'])<=limit),None)
        if better:
            why=dict(initial=prior['ref'],reserve=better['ref'],reason='风险相近时保留可查全文的候选',changed=True)
            prior['evidence_swap']=better['evidence_swap']=why
            selected[selected.index(prior)]=better
            break
    return selected
