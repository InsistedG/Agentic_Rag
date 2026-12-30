"""新手册的可复算页级索引。私有运行目录保存 PDF 和逐页副本，仓库只保留来源信息。"""
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from knowledge.services.clause_policy import trusted
from .bge_reliability import _json, _local, _require, _signature


DATA=Path(__file__).resolve().parent/"data/blind_sources_v1.json"
SOURCE="900a7618fc5cd721b26c5bdab305fc94e8039510fa0026be8d5bd851111b1935"
_TAG=re.compile(r"DJ[0-9]{2}")
_FOOTER=re.compile(r"版权所有|大疆创新|©|用户手册\s*\d*$|^目录$|^\d{1,3}$")
_NUMBER=re.compile(r"^(?:[•●▪➢\-]|\d+(?:\.\d+)*[\.、 ]\s*)")
_CONTROL=re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
_TERM=re.compile(r"[a-zA-Z][a-zA-Z0-9_.-]{1,18}|[\u4e00-\u9fff]{2,24}")


def digest(raw):
    return sha256(raw).hexdigest()


def sources(raw=None):
    body=_local(DATA).read_bytes().replace(b"\r\n",b"\n") if raw is None else raw
    _require(type(body) is bytes and digest(body)==SOURCE)
    return json.loads(body)


def verify_sources(group):
    _require(type(group) is list and _json(group)==_json(sources()) and len(group)==12)
    for key in ("tag","item","url","name","sha256","extract","source"):
        _require(len({d[key] for d in group})==len(group))
    for row in group:
        url=urlsplit(row["url"])
        _require(_TAG.fullmatch(row["tag"]) and row["source"]=="https://www.dji.com/cn/downloads/products/"+row["name"]
                 and url.scheme=="https" and url.netloc in {"dl.djicdn.com","terra-1-g.djicdn.com"}
                 and not url.query and not url.fragment and url.path.endswith(".pdf")
                 and _signature(row["sha256"]) and _signature(row["extract"])
                 and re.fullmatch(r"DJI [\w .-]{2,72}",row["item"]))


def extract(pdf):
    """仅在 PDF 工具环境显式调用，运行时使用经摘要核实的逐页文件。"""
    from importlib.metadata import version
    import pypdfium2 as pdfium
    _require(version("pypdfium2")=="5.13.0")
    with pdfium.PdfDocument(pdf) as doc:
        values=[p.get_textpage().get_text_bounded().replace("\r\n","\n") for p in doc]
    return json.dumps(values,ensure_ascii=False,indent=1).encode()


def pages(root,note):
    tag=note["tag"]
    _require(type(tag) is str and _TAG.fullmatch(tag) and type(note["pages"]) is int and 1<=note["pages"]<=999)
    pdf=_local(root/(tag+".pdf"))
    _require(pdf.stat().st_size==note["size"]<=35_000_000 and digest(pdf.read_bytes())==note["sha256"])
    raw=_local(root/(tag+".pages")).read_bytes()
    _require(digest(raw)==note["extract"])
    values=json.loads(raw)
    _require(type(values) is list and len(values)==note["pages"]
             and all(type(t) is str and "\ufffd" not in t for t in values))
    return values


def _lines(text):
    # 只合并同一物理页面内的软换行。标号、段尾和不可靠内容均中断拼接。
    acc=""
    for raw in re.split(r"[\r\n]+",text)+[""]:
        value=" ".join(raw.split())
        if (not value or _FOOTER.search(value) or _CONTROL.search(raw)
                or len(value)>440 or not trusted(value) or "![" in value
                or re.fullmatch(r"[\d\s./+、•△▲® ]+",value)):
            value=""
        if acc and (not value or _NUMBER.match(value) or acc.endswith(("。","！","？","；","!","?","：",":"))
                    or len(acc)<14 and not acc.endswith(("、","，",",","（"))
                    or len(acc)+len(value)+1>440):
            if 5<=len(acc)<=440 and trusted(acc):
                yield acc
            acc=""
        if value:
            separator=" " if acc and acc[-1].isascii() and value[0].isascii() else ""
            acc+=separator+value


def segment(tag,item,page,text):
    _require(_TAG.fullmatch(tag) and type(page) is int and 1<=page<=999)
    segments=[]
    for line in _lines(text):
        if not segments or len(segments[-1])+1+len(line)>620:
            segments.append(line)
        else:
            segments[-1]+="\n"+line
    return [dict(tag=tag,item_name=item,page=page,title=f"{item} 手册 第{page}页",content=block,
                 chunk_id=f"93{tag[2:]}00000000{page:03}{i:03}") for i,block in enumerate(segments,1)]


def terms(content):
    """按原行提取短标题、技术词和短术语，建图只表达共现。"""
    values=[]
    for text in content.splitlines():
        raw=re.sub(r"^[•\-0-9. ]+","",text)
        if 2<=len(raw)<=18 and all(c.isalnum() or c in " -_" for c in raw):
            values.append(raw)
        for token in _TERM.findall(raw):
            if 2<=len(token)<=10:
                values.append(token)
            elif len(token)>10 and token.isascii() is False:
                values.extend(re.findall(r"[\u4e00-\u9fff]{2,4}(?:键|模式|接口|功能|状态|设备|设置|参数)",token))
    return sorted(dict.fromkeys(t for t in values if 2<=len(t)<=24 and t in content and trusted(t)))[:6]


def fingerprint(rows):
    return digest(_json(rows))


def verify(rows,expected):
    _require(type(rows) is list and rows and fingerprint(rows)==expected
             and len({r["chunk_id"] for r in rows})==len(rows))
    for row in rows:
        _require(row.keys()=={"tag","item_name","chunk_id","page","title","content"}
                 and type(row["page"]) is int and 1<=row["page"]<=999
                 and type(row["chunk_id"]) is str and re.fullmatch("[0-9]{18}",row["chunk_id"])
                 and 5<=len(row["content"])<=620 and all(5<=len(t)<=440 and trusted(t)
                                                        for t in row["content"].split("\n")))


def build(root):
    group=sources()
    verify_sources(group)
    rows=[]
    for note in group:
        for page,text in enumerate(pages(root,note),1):
            if page>1:
                rows.extend(segment(note["tag"],note["item"],page,text))
    _require(set(r["item_name"] for r in rows)=={s["item"] for s in group})
    verify(rows,fingerprint(rows))
    return rows
