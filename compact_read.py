"""Reversible display-only compression. Hash original pages, never these aliases."""
import re

_HINT = '【〃沿用上一段的页码与章节】\n'
_ID = re.compile(r'R([1-9][0-9]*)\.([1-9][0-9]*)')
_HEADER = re.compile(r'(?:-|[1-9][0-9]*) [^\r\n]+')
_END = re.compile(r'^ Part [1-9][0-9]*/[1-9][0-9]*\n', re.M)


def _transform(body, expand):
    """Keep the complete first header and every change in page or section."""
    if not body.endswith('\n') or '\r' in body:
        raise ValueError('not a paragraph frame')
    previous = None
    last = None
    result = []
    for line in body[:-1].split('\n'):
        label, _, remainder = line.partition(' ')
        match = _ID.fullmatch(label)
        header, delimiter, text = remainder.partition(' | ')
        if not match or not delimiter or not text:
            raise ValueError('unrecognized paragraph')
        doc, index = match[1], int(match[2])
        if last and (doc, index) != last:
            raise ValueError('nonsequential paragraphs')
        last = (doc, index+1)
        if expand and header == '〃':
            if previous is None:
                raise ValueError('missing page and section')
            header = previous
        elif not _HEADER.fullmatch(header):
            raise ValueError('invalid page or section')
        if not expand and previous == header:
            header = '〃'
        else:
            previous = header
        result.append(label + ' ' + header + delimiter + text + '\n')
    return ''.join(result)


def restore(output):
    """Restore the exact previous display including spaces and Part footers."""
    if _HINT not in output:
        return output
    frames = []
    start = 0
    for footer in _END.finditer(output):
        body = output[start:footer.start()]
        if body.startswith(_HINT):
            body = _transform(body[len(_HINT):], True)
        frames.extend((body,footer[0]))
        start = footer.end()
    if start != len(output):
        raise ValueError('incomplete compact output')
    return ''.join(frames)


def render(frames, indices):
    """Render a consecutive, 1-based interval. Never expand or trim a page."""
    ids = list(indices)
    if (not ids or any(type(i) is not int or not 1 <= i <= len(frames) for i in ids)
            or any(b != a+1 for a,b in zip(ids,ids[1:]))):
        raise ValueError('expected consecutive valid part numbers')
    raw = []
    packed = []
    for i in ids:
        page = frames[i-1]
        footer = f' Part {i}/{len(frames)}\n'
        raw.append(page+footer)
        try:
            candidate = _HINT + _transform(page, False)
        except ValueError:
            candidate = page
        packed.append((candidate if len(candidate)<len(page) else page)+footer)
    original, result = ''.join(raw), ''.join(packed)
    if len(result) >= len(original):
        return original
    try:
        if restore(result) == original:
            return result
    except ValueError:
        pass
    return original
