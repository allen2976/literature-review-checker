"""Read text-bearing journal articles without fetching external XML entities.

PDF paragraphs are page-local text blocks. Multi-column layouts, scanned
figures and equations always need a visual check against the original.
"""
from io import BytesIO
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET


def _clean(value):
    return " ".join(value.split())


def title_key(text):
    """Normalize typography without folding minus signs or changing chemical indices."""
    import html
    text = unicodedata.normalize("NFC", html.unescape(html.unescape(text))).casefold()
    text = re.sub(r"</?(?:sub|sup|i|b|em|strong|italic|bold)>", "", text)
    text = re.sub(r'\s+\)',')',re.sub(r'\(\s+','(',text))
    text=text.translate(str.maketrans('–‘’“”',"""-''"""+'""'))
    text=re.sub(r'(?<=\b[gshm])−(?=\d)', '-', text)
    text=re.sub(r'\b(co|no|h|o|n|so) ([2-9])\b',r'\1\2',text)
    return _clean(text.translate(str.maketrans({"‐": "-", "‑": "-", "﹣": "-", "－": "-", "\u00ad": ""}))).rstrip(".")


def _table_rows(table, content):
    """Preserve empty cells. Explicitly distinguish merged positions from missing data."""
    groups = [el for el in table if el.tag in {"thead", "tbody", "tfoot"}] or [table]
    grid = []
    width = 0
    marked = False
    for group in groups:
        active = {}
        rows = group.findall("tr")
        for i, row in enumerate(rows):
            cells = {k: "〈同上格〉" for k, end in active.items() if i < end}
            col = 0
            for cell in row:
                if cell.tag not in {"td", "th"}:
                    continue
                while col in cells:
                    col += 1
                across = int(cell.get("colspan", "1"))
                down = int(cell.get("rowspan", "1")) or len(rows)-i
                if across < 1 or col+across > 1024 or down < 1:
                    raise ValueError("无效表格跨度")
                value = _clean(content(cell))
                marked |= not value or across > 1 or down > 1
                for j in range(col, col+across):
                    if j in cells:
                        raise ValueError("重叠的表格单元格")
                    cells[j] = (value or "〈空格〉") if j == col else "〈同左格〉"
                    if down > 1:
                        active[j] = i + down
                col += across
            width = max(width, max(cells, default=-1)+1)
            grid.append((row, cells))
            if width * len(grid) > 500_000:
                raise ValueError("表格展开后过大")
    if marked or width > 2 or any(len(cells) != width for _, cells in grid):
        for row, cells in grid:
            yield row, " | ".join(cells.get(j, "〈缺列〉") for j in range(width))


def _jats(data):
    if re.search(rb"<!ENTITY\b", data, flags=re.I):
        raise ValueError("拒绝含自定义实体的 XML")
    root = ET.fromstring(data)
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    if root.tag != "article":
        raise ValueError("需要单篇 JATS article")
    body = root.find("body")
    if body is None:
        raise ValueError("JATS 缺少正文，不能用摘要代替全文")

    rendered = {}
    def content(el):
        if el in rendered:
            return rendered[el]
        if el.tag in {"ref-list", "ref", "permissions", "sub-article"}:
            return ""
        if el.tag == "alternatives":
            return next((s for s in map(content, el) if s.strip()), "")
        text = el.text or ""
        for child in el:
            inner = content(child)
            if child.tag in {"td", "th", "p", "tr", "list-item", "title"}:
                inner = " " + inner + " "
            text += inner + (child.tail or "")
        return text

    for table in reversed(list(root.iter("table"))):
        rendered.update(_table_rows(table, content))

    def walk(el, path):
        if el.tag in {"ref-list", "ref", "sub-article", "permissions", "title"}:
            return
        if el.tag in {"sec", "app", "fig", "table-wrap", "boxed-text"}:
            name = _clean(content(el.find("title"))) if el.find("title") is not None else ""
            if re.fullmatch(r"references|bibliography|参考文献", name, re.I):
                return
            path = path + [name or el.findtext("label") or el.get("id") or el.tag]
        if el.tag in {"p", "tr", "disp-formula", "verse-line", "preformat"}:
            value = _clean(content(el))
            if value:
                yield dict(page=None, section=" / ".join(path) or "正文", text=value)
            return
        if el.tag == "caption" and el.find("title") is not None:
            yield dict(page=None, section=" / ".join(path) or "图表",
                       text=_clean(content(el.find("title"))))
        for child in el:
            yield from walk(child, path)

    rows = list(walk(body, []))
    if not rows:
        raise ValueError("正文无可读段落")
    for ab in root.findall("front/article-meta/abstract"):
        yield from walk(ab, ["摘要"])
    yield from rows
    for path in ("back/app", "back/app-group/app", "floats-group"):
        for extra in root.findall(path):
            yield from walk(extra, [])


def _pages(data):
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            fitz = None
    if fitz and hasattr(fitz, "open"):
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise ValueError("PDF 已加密")
            for page in pdf:
                yield [b[4] for b in page.get_text("blocks") if b[6] == 0]
        return
    try:
        from pypdf import PdfReader
    except ImportError:
        binary = shutil.which("pdftotext")
        if not binary:
            raise ValueError("当前环境没有 PyMuPDF、pypdf 或 pdftotext，不能解析 PDF")
        proc = subprocess.run([binary, "-enc", "UTF-8", "-", "-"], input=data,
                              capture_output=True, timeout=60, check=True)
        pages = proc.stdout.decode().split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        for page in pages:
            yield re.split(r"\n\s*\n", page)
    else:
        for page in PdfReader(BytesIO(data)).pages:
            yield re.split(r"\n\s*\n", page.extract_text() or "")


_PREFIX = r"(?:(?:\d+(?:\.\d+)*|[IVX]+|[A-Z])[.)]?\s+)?"
_REF = re.compile(_PREFIX + r"(?:references(?: and notes)?|bibliography|literature cited|参考文献|引用文献)[:：.]?", re.I)
_HEAD = re.compile(_PREFIX + r"(?:abstract|summary|introduction|background|methods?|methodology|materials and methods|results(?: and discussion)?|discussion|conclusions?|limitations|acknowledg[e]?ments?|摘要|引言|方法|结果|讨论|结论)[:：.]?", re.I)
_APP = re.compile(r"(?:appendi(?:x|ces)|supplementary (?:materials?|information)|附录)(?:\s.{0,85})?", re.I)


def _pdf(data):
    if b"%PDF-" not in data[:1024]:
        raise ValueError("输入并非 PDF")
    section, refs = "正文", False
    for number, blocks in enumerate(_pages(data), 1):
        if not any(_clean(b) for b in blocks):
            raise ValueError(f"第 {number} 页无可提取文字，需核实扫描页或空白页")
        for block in blocks:
            para = []
            for line in block.splitlines() + [""]:
                line = _clean(line)
                app = _APP.fullmatch(line)
                if line and not app and not _REF.fullmatch(line) and not _HEAD.fullmatch(line):
                    if not refs:
                        para.append(line)
                    continue
                if para:
                    yield dict(page=number, section=section, text=" ".join(para))
                    para = []
                if _REF.fullmatch(line):
                    refs = True
                elif app:
                    section, refs = line, False
                elif line and not refs:
                    section = line


def parse(data: bytes, kind: str):
    """Return ordered {page, section, text} records or raise ValueError."""
    if kind not in ("pdf", "xml") or not isinstance(data, bytes) or not data:
        raise ValueError("需要非空 pdf 或 xml 字节数据")
    try:
        rows = list((_jats if kind == "xml" else _pdf)(data))
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"{kind} 全文解析失败 {exc}") from exc
    if not rows:
        raise ValueError("没有找到可核对的正文段落")
    return rows
