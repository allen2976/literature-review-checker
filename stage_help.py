"""Short contextual guidance. No network, no changes to the user's evidence."""
import re
from decimal import Decimal
from review import convert
from pathlib import Path

def guidance(question):
    items=[]
    if re.search(r'换算|折算|g\s*/\s*kg|mg/g|每千克|质量百分|单位转换',question,re.I):
        items.append('质量百分数转g/kg用 M R1.7 干重蛋白13.0±0.3% 。只写原值，程序核对w/w表题并换算两项。常规成分分析原段未标分母时用 M? 标明假设。其他换算用 C ["R1.7","","质量1.5 g，折合0.0015 kg",[["1.5","g","kg"]]]。')
    if re.search(r'交集|重叠|overlap',question,re.I):
        items.append('求交集时分别用 C [段号,短引,中文事实] 写两个区间，短引只含一个区间，事实开头同一对象名。另行 X ["对象名",1,2,"THz"]，填两条事实编号和原单位。')
    if re.search(r'相对变化|相对增|相对降|增幅|降幅|relative change',question,re.I):
        items.append('求相对变化另行 D [1,2,"10","12","g/袋"]，填同论文同指标两条事实号、正的基准与对比均值、原单位。')
    if re.search(r'置信|分组|亚组|抽样|验证集|样本|交叉验证|子组',question):
        items.append('核对样本来源、匿名与处理、分组、时间、区间类型、置信水平和抽样方法。逐组指明每个指标偏向哪个对象。')
    if re.search(r'直接检验|显著性|[pP]\s*[值=<>]|中位数|置信区间|模拟|仿真',question):
        items.append('阈值不能替代精确p值。模拟值不能推断实测分布。均值不能否定中位数。没有直接检验则保留未知。')
    return '\n'.join(items)
def task_context(question):
    task=Path('TASK.md')
    extra=task.read_text(encoding='utf8')[:10000] if task.is_file() and not task.is_symlink() else ''
    return question+'\n'+extra
def mass_line(text,conditional):
    """One explicit source measurement. Existing unit and evidence gates run later."""
    ref,body=text.split(None,1)
    matches=list(re.finditer(r'(?<![.\d−+-])(\d+(?:\.\d+)?)\s*(?:±\s*(\d+(?:\.\d+)?)\s*)?%',body))
    if len(matches)!=1 or body.count('%')!=1 or re.search(r'[/／]|\bppm\b|鲜重转干重|体积|增幅|增速|抑制率|下降|升高|相对变化',body):
        raise ValueError('每行只写一个质量百分数，可含±。')
    m=matches[0]
    if body[m.end():].strip(' 。.，,;；') or not body[:m.start()].strip() or re.search(r'[±\d.]\s*$',body[:m.start()]):
        raise ValueError('对象及干湿重口径在前，原始数值和百分号在末尾')
    vals=[v for v in m.groups() if v is not None]
    if Decimal(vals[0])>100:raise ValueError('质量百分数超过100')
    result='±'.join(convert(v,'%w/w','g/kg') for v in vals)
    prefix='原段未明确分母，若按质量分数，' if conditional else ''
    return [ref,'',prefix+body[:m.end()]+'折合'+result+' g/kg。',[[v,'%','g/kg'] for v in vals]]
