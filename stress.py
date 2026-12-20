"""Flag dimensions of claim scope without deciding truth by keyword count."""
import re,json,sys
from pathlib import Path
PATTERNS={
'对象和结局逐个核对':r'\b(?:and|or|both|as well as|including|each|either)\b',
'外推和强度':r'\b(?:always|every|major|primary|obligate|all|only|entire|most|should|critical|essential|universally|key|must|definitely|required|principal)\b',
'方向和比较组':r'\b(?:increas\w*|decreas\w*|declin\w*|higher|lower|unlike|rather than|less|whereas|compared|without|not|neither)\b',
'因果与建议':r'\b(?:caus\w*|mediat\w*|trigger\w*|prevent\w*|responsible|promot\w*|lead\w* to|result\w* in|recommend\w*)\b',
'数值分母和时间':r'\b\d+(?:\.\d+)?(?:\s?%|\s?days?|\s?weeks?|\s?years?|[–-]\d+)?',
'检查并引归属':r'<\|(?:other|multi)_cit\|>'}
def ask(c):
 return {key:sorted(set(re.findall(rx,c['claim'],re.I))) for key,rx in PATTERNS.items() if re.search(rx,c['claim'],re.I)}
if __name__=='__main__':
 data=json.loads(Path(sys.argv[1]).read_bytes())
 with Path(sys.argv[2]).open('x',encoding='utf8') as f:json.dump({c['id']:ask(c) for c in data},f,ensure_ascii=False)
