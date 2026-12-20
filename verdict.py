"""Guard against negative verdicts inferred from a missing outcome.

This examines the written justification, not raw papers. It does not classify
claims or establish that a cited result is true. Keep the original F/T/U labels
until a reviewer supplies a corrected justification or changes the verdict.
"""
import re
import unicodedata

_MISSING = re.compile(
    r'(?:未|没有|不曾|并无|未能)(?:明确|直接|单独|另外|分别|分层|分组|另行|具体|专门|单列|实际|完整|公开|独立|按组|作出|作|做|予以){0,4}'
    r'(?:报告|给出|提供|列出|公布|披露|说明|提及|展示|呈现|注明|交代|评估|测试|测量|分析|记录|列示|见|找到|检索到)'
    r'|(?:无|缺乏|缺少|没有|未有)(?!显著|差异|效应|变化|关联|相关性|统计学|改善|增加|减少|明显)[^，,。；;]{0,22}'
    r'(?:子集|子组|分组|分层|亚组|样本|评估|测定|测试|分析|结果|数据|报告|信息|记录|证据|中位数|均值|具体值|精确值|精确p|独立值)'
    r'|未单列|未报|缺报|缺失该|证据不足|无法(?:据此)?(?:判断|确定|确认|推出|推断)|不(?:能|足以)(?:据此)?(?:确认|推断|判断)'
    r'|\b(?:not (?:separately )?(?:reported|provided|measured|evaluated|available|assessed|specified)|no (?:subgroup|subset|separate|data|evidence)|unreported)\b')
_MEDIAN = r'(?:中位数?|第?50(?:%|百分位数?)|p50\b|\bmedian\b)'
_MEAN = r'(?:均值|平均值?|均数|\bmean\b|\baverage\b)'
_GROUP = r'(?:子组|子集|亚组|分组|分层|子样本|subgroup|subset)'
_POP = r'(?:总体|全体|全数据集|整体|全部样本|全样本|全人群|overall|entire dataset)'
_MISMATCH = re.compile(
    rf'(?:{_MEAN}.{{0,20}}?(?:而非|并非|不是|非|not |rather than ){_MEDIAN}'
    rf'|{_MEDIAN}.{{0,20}}?(?:而非|并非|不是|非|not |rather than ){_MEAN}'
    rf'|{_POP}.{{0,42}}?(?:而非|并非|不是|非|not |rather than ).{{0,14}}?{_GROUP}'
    rf'|{_MEAN}.{{0,30}}?(?:故|因此|所以|由此).{{0,8}}?{_MEDIAN}'
    rf'|(?:仅|只)(?:报告|提供|列出|给出|有|见|给了)(?:了|的是)?{_POP})')
# A concrete value or comparison for the requested target can contradict even
# if the author also notes an unrelated missing outcome in another clause.
_DIRECT = re.compile(
    r'(?:[a-z\u4e00-\u9fff0-9)](?:实际|明确|实测|确实)?(?:为|等于|是|=|:|达|得到|报告|测得)|\bwas |\bis )'
    r'(?:约|仅|[a-z]+)?[<>≤≥≈=]?[+\-−]?\d'
    r'|(?:显著)?(?:低于|高于|多于|少于|小于|大于|超过|不超过|未超过|更高|更低|上升|下降|增加|减少)'
    r'|(?:差异|结果)(?:不显著|显著)|(?:明确|实际)(?:排除|禁用|禁止|采用|使用|指出|说明|规定|否定)'
    r'|[a-z][<>=≤≥][.\d]')
_REPORT_TYPE = re.compile(r'待核(?:问题|说法|命题|的)?(?:仅|只)?(?:是|为|涉及)(?:报告|统计量|表头|列名|标注)(?:类型|形式|名称|方式|口径)?')

def _issue(reason):
    s=unicodedata.normalize('NFKC',reason).casefold()
    s=re.sub(r'\s+',' ',s)
    s=re.sub(r'(?<=[\u4e00-\u9fff=:<>±]) | (?=[\u4e00-\u9fff])','',s)
    # A modelled estimate and a measured distribution are distinct outcomes.
    # Explicit questions about what method the paper used are different.
    if (re.search(r'仿真|模拟|理论(?:设计|预测|计算)|计算研究|simulation|modelled',s)
            and re.search(r'实测|实物|重复试验|实验验证|现场测量|实地观测|实验测量',s)
            and re.search(r'中位|均值|平均|分位|区间|标准差|重复次数|实测值',s)
            and re.search(r'尚待|未来|有待|后续|未做|未开展|未进行|无实测|(?:非|不是|并非|没有|缺少|未给出|未报告)(?:实物|实测|实验|现场|重复)',s)
            and not re.search(r'待核(?:问题|命题|说法)?(?:仅|只)?(?:为|是|涉及)(?:数据来源|研究方法|是否实测|试验设计)',s)):
        clauses=re.split(r'[，,。；;\n]',s)
        observed=any(re.search(r'(?:实测|实物|现场|实验|观测).{0,18}(?:中位|均值|平均|分位|区间|标准差|重复次数|测量值)',c)
                     and _DIRECT.search(c) and not _MISSING.search(c)
                     and not re.search(r'题述|^q\d|未来|非实|仿真|模拟|假设|不是|尚待|后续',c) for c in clauses)
        if not observed:return '模拟量不能排除未经测量的统计量，请提供同条件实测反证或说明证据不足'
    if (re.search(r'(?:无|并非|不是|未(?:作|进行|提供|做|报告)?|没有|缺乏)[^，,。；;]{0,25}(?:直接检验|直接比较|组间检验|差异检验|跨研究检验)',s)
            and re.search(r'\bp\s*[=<>≤≥]|p值|精确p|无p[=<>≤≥]|[无有的]p\s*[=<>≤≥]',s)
            and not re.search(r'(?:跨组|组间|直接比较|直接检验|该比较|该对照)(?:结果)?(?:的|显示|实际|为)?p(?:值)?(?:为|[=<>≤≥])\d',s)
            and not re.search(r'待核(?:命题|问题)仅为是否进行',s)):
        return '没有直接检验，不能据此确定该比较的显著性或精确概率'
    if (re.search('显著性(?:阈值|水平|标准)|检验水准|预设阈值',s)
            and re.search(r'(?:题称|声称|题述|待核|命题).{0,20}p(?:值)?(?:=|为)\d',s)
            and not re.search(r'(?:实测|实际|检验结果|该比较|正文报告|表中给出).{0,15}p(?:值)?(?:=|为)\d',s)):
        return '显著性阈值不能代替观察到的精确 p 值'
    if not (_MISSING.search(s) or _MISMATCH.search(s)):
        return None
    if not _MISSING.search(s) and _REPORT_TYPE.search(s):
        return None
    # A numbered proposition copied before a colon is not an observation.
    evidence=re.sub(r'^(?:q\s*\d+|题述|待核命题|原命题|待核陈述)[^:。；;]{2,180}:','',s,count=1)
    parts=re.split(r'[，,。；;\n]|\.\s+(?=[a-z])|但是|然而|但(?=有|同|该|此|实|原|另|表|文|其|该|明)',evidence)
    direct=[c for c in parts if _DIRECT.search(c) and not (_MISSING.search(c) or _MISMATCH.search(c))]
    if re.search(_MEDIAN,s) and any(_MISSING.search(c) and re.search(_MEDIAN,c) for c in parts) and not any(re.search(_MEDIAN,c) for c in direct):
        return '缺少中位数，不能用命题中的数值或其他统计量作为反证'
    if re.search(_MEDIAN,s) and re.search(_MEAN,s):
        # A mean cannot bound a median. Require an actual observation of the
        # missing statistic, not just another number copied from the mean.
        target=_MEAN if re.search(rf'(?:非|不是|未报告|未给出|not ){_MEAN}',s) else _MEDIAN
        if not any(re.search(target,c) and not re.search(r'并非|不是|而非|声称|题称|题述',c) for c in direct):
            return '均值与中位数不能互相否定，需核对待判断的统计量'
    elif re.search(_POP,s) and (_MISMATCH.search(s) or re.search(_GROUP+r'|仅.{0,12}(?:样本|评估|测试)',s)):
        if not any(re.search(_GROUP,c) and not re.search(_POP+r'|题述|声称',c) for c in direct):
            return '整体结果不能否定未报告的特定子组'
    elif not direct:
        return '缺报或口径不同不能推出相反结论'
    return None

def check_verdicts(checks):
    """Validate two-field [decision, reason] records. Report every flagged F."""
    errors=[]
    for i,item in enumerate(checks,1):
        if not (isinstance(item,(list,tuple)) and len(item)==2 and item[0] in ('T','F','U')
                and isinstance(item[1],str) and item[1].strip()):
            raise ValueError(f'第{i}条须含判断和非空理由')
        if item[0]=='F':
            issue=_issue(item[1])
            if issue:errors.append(f'第{i}条：{issue}')
    if errors:
        raise ValueError('；'.join(errors)+'。请复核原文，F 须列同对象、同条件、同统计量的直接反证。若只有缺报，改为 U 并说明范围。')
