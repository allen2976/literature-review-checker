"""Check auditable claim/source bindings. Human or model supplies the semantics."""
import json, re, sys
from pathlib import Path
from recheck import flag

def bind(row, record):
    claim, evidence, owner, extent, relation, reason, review = record
    if not all(isinstance(x,str) and x.strip() for x in record):
        raise ValueError("缺字段")
    if claim not in row["claim"] or evidence not in row["source"]:
        raise ValueError("请分别从主张和证据逐字摘录")
    if owner not in ("属实","错归","未明") or extent not in ("一致","扩大","缺项") or relation not in ("支持","反向","缺据"):
        raise ValueError("检查三轴枚举")
    if relation=="反向":
        if not review.startswith("同口径：") or len(review)<=5:
            raise ValueError("反向必须写明同口径比较依据")
        parts=review[4:].split("｜")
        if len(parts)!=3 or any(not x.strip() for x in parts) or parts[0] not in row["claim"] or parts[1] not in row["source"]:
            raise ValueError("反向需对齐两端原词并写明互斥依据")
        if re.search("未说明|未提及|未报告|不一定|无法确认|不能确定|缺乏|没有交代",parts[2]):
            raise ValueError("缺失不能作为反证，重审互斥关系")
        label="F"
    elif (owner,extent,relation)==("属实","一致","支持"):
        label="T"
    else:
        label="U"
    if label=="T" and (flag(label,reason) or re.search("另文|二手|转引|其他研究|只在|仅在|仅有|仅支持|不能|不代表|不足",reason+evidence)):
        if not review.startswith("已消解：") or len(review)<=5:
            raise ValueError("核查是否例外已写明或不涉及该主张")
    if label=="T" and re.search("原句过强|原句不成立|证据不足|归属有误|范围过宽|不能支持原句",reason):
        raise ValueError("肯定判定与理由冲突")
    return dict(id=row["id"],label=label,reason=reason,claim_span=claim,source_span=evidence,
                owner=owner,extent=extent,relation=relation,review=review,
                reference=row["reference"],article=row["article"])

def run(rows,records):
    ids=[r["id"] for r in rows]
    if len(set(ids))!=len(ids) or set(ids)!=set(records):
        raise ValueError("题号重复或不匹配")
    out=[];errors=[]
    for row in rows:
        try:out.append(bind(row,records[row["id"]]))
        except (ValueError,TypeError) as e:errors.append(f"{row['id']} {e}")
    if errors:raise ValueError("\n".join(errors))
    return out

if __name__=="__main__":
    q,a,d=map(Path,sys.argv[1:])
    out=run(json.loads(q.read_text(encoding="utf-8-sig")),json.loads(a.read_text(encoding="utf-8-sig")))
    with d.open("x",encoding="utf8") as f:json.dump(out,f,ensure_ascii=False,indent=1)
    print(len(out),"bindings checked")
