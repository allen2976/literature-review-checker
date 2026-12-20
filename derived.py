"""Compute the numerical overlap of two explicitly cited closed ranges."""
from decimal import Decimal, localcontext
import re

# Keep the case of SI prefixes. Never infer conversions, uncertainty or confidence.
_UNIT = re.compile(r"(?:[fpnumµμkMGT]?(?:Hz|m|s|g|V|A|W|Pa|J|L|K|eV|mol)|°C|°|%|dB|cm|mmHg|min|h|年|天|小时|分钟|秒)(?:/(?:s|m|kg|g|L|h|cm|mL|年|天))?")
_N = r"[+\-−]?\d{1,18}(?:\.\d{1,16})?"
_PAIR = re.compile(
    r"(?<![a-zA-Z0-9_.±+−\-–—/×])(?P<lo>" + _N + r")"
    r"\s*(?P<unit1>[a-zA-Z°µμ%/]{1,12})?\s*?"
    r"(?:–|—|-|~|～|至|到|\bto\b)\s*(?P<hi>" + _N + r")"
)
_TAIL = re.compile(r"(?![A-Za-z0-9_µμ²³⁰¹⁴⁵⁶⁷⁸⁹⁻^·⋅/*%°])")
_BLOCK = re.compile(r"(?:[<>≤≥±≈~～]|约|大约|不含|至少|至多|不到|超过|approximately|about|less than|more than)\s*$", re.I)


def _interval(s, unit):
    if not isinstance(s, str) or '\n' in s or '\r' in s:
        raise ValueError("区间需要单条原句和中文事实")
    matches = list(_PAIR.finditer(s))
    if len(matches) != 1:
        raise ValueError("每条引句与事实均需唯一一组区间，多个区间请拆开")
    m = matches[0]
    suffix = s[m.end():].lstrip()
    if (_BLOCK.search(s[:m.start()]) or m['unit1'] not in (None, unit)
            or not suffix.startswith(unit) or not _TAIL.match(suffix, len(unit))
            or re.match(r"\s*(?:/|[·⋅^]|[-−]\d|[A-Za-z]+[⁻−-]\d)", suffix[len(unit):])):
        raise ValueError("区间必须明确、同单位且无近似或单边限定")
    lo, hi = (Decimal(m[k].replace('−', '-')) for k in ('lo', 'hi'))
    if lo > hi:
        raise ValueError("区间上下界顺序错误")
    return lo, hi


def _fmt(v):
    return format(v.normalize(), 'f') if v else '0'


def derive(spec, evidence):
    """[object label, 1-based index, 1-based index, literal unit] -> Chinese line."""
    if not isinstance(spec, list) or len(spec) != 4 or not isinstance(evidence, list):
        raise ValueError("需要标签、两个依据序号、单位")
    label, i, j, unit = spec
    if i == j or not all(type(k) is int and 1 <= k <= len(evidence) for k in (i, j)):
        raise ValueError("需要两个不同的有效依据序号")
    a, b = evidence[i-1], evidence[j-1]
    if not all(isinstance(x, dict) and isinstance(x.get('text'), str) for x in (a,b)):
        raise ValueError("依据格式错误")
    sources = [x.get('source') or str(x.get('ref') or '').partition('.')[0] for x in (a,b)]
    if sources[0] != sources[1]:
        raise ValueError("仅接受同一篇文献的依据")
    if not isinstance(unit, str) or not _UNIT.fullmatch(unit):
        raise ValueError("不支持该单位，请保留原文数值")
    if not isinstance(label, str) or (label not in ('', '区间') and not (
            re.fullmatch(r'[\u4e00-\u9fffA-Za-z]{2,12}', label)
            and all(x['text'].startswith(label) for x in (a, b))
            and not re.search(r'优|差|增加|降低|更|证明|最|显著|提高|超过|高于|低于|有效|结论|未|不|等于',label))):
        raise ValueError("标签请留空或使用两条事实共同开头的简短对象名")
    with localcontext() as ctx:
        ctx.prec = 40
        bounds = []
        for x in (a,b):
            pair = _interval(x['text'], unit)
            if pair != _interval(x.get('quote'), unit):
                raise ValueError("引句与事实区间不一致")
            bounds.append(pair)
        lo, hi = max(t[0] for t in bounds), min(t[1] for t in bounds)
        prefix = f"{label or '区间'}（据第{i}、{j}条计算）"
        if lo > hi:
            return prefix + f"无交集，重叠宽度为0 {unit}。"
        overlap = _fmt(lo) if lo == hi else f"{_fmt(lo)}–{_fmt(hi)}"
        return prefix + f"交集为{overlap} {unit}，宽度为{_fmt(hi-lo)} {unit}。"
