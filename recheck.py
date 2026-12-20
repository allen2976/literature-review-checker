"""Flag internal tension for review. Never infer a contradiction from silence."""
import re
def flag(label,reason):
    if label!='T':return ''
    if re.search(r'未(?:见|达|能|显|变|降|升|增|减|改变|观察到|下降|改善|证实|验证|覆盖|报告|涉及|提供|测量|支持|证明)|没有(?:变化|显著|改善|下降|证据)|无(?:变化|显著|下降|差异|改善)|仅限|并非全部|不能(?:支持|证明|外推)|不(?:支持|显著|适用|成立)|不足以',reason):
        return '核对原句是否已包含理由中的例外，或例外是否属于别的分句。'
    return ''
def check(record):
    note=flag(record['label'],record['reason'])
    if note:
        record['review_note']=note
        record['initial_label']='T'
        record['review_required']=True
    return record
