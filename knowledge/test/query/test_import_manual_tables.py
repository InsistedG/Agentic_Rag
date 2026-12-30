"""TEST-293 / SC-293 合成 HTML 手册的参数、表头及表外原文。"""
from types import SimpleNamespace

import pytest


@pytest.fixture
def split(isolated, monkeypatch):
    from knowledge.processor.import_process.nodes import document_split_node

    config = SimpleNamespace(max_content_length=1000, min_content_length=300, overlap_sentences=1)
    monkeypatch.setattr(document_split_node, "get_config", lambda: config)
    return document_split_node.DocumentSplitNode(config)


def _table(*rows):
    return "<table>" + "".join(f"<tr>{row}</tr>" for row in rows) + "</table>"


def _td(*values):
    return "".join(f"<td>{value}</td>" for value in values)


@pytest.mark.parametrize("key,value,expected", [
    ("USB", "2", "- USB：2。"), ("HDMI", "0", "- HDMI：0。"),
    ("输入", "1080p <b>75 Hz</b>", "- 输入：1080p 75 Hz。"),
    ("注意", "D1 在 1080p 75Hz 下支持 HDMI 与 VGA 同时输出。",
     "- 注意：D1 在 1080p 75Hz 下支持 HDMI 与 VGA 同时输出。"),
    ("提示", "D2 可用吗？", "- 提示：D2 可用吗？"),
])
def test_import_manual_tables_pair(split, key, value, expected):
    """TEST-293 / SC-293 参数进入带来源的真实切片，零值不丢，问号不改为肯定句。"""
    doc = "## 接口\n" + _table(_td(key, value))
    result = split({"md_content": doc, "file_title": "合成手册"})
    assert result["chunks"] == [dict(title="## 接口", content="## 接口\n\n" + expected,
                                     file_title="合成手册", parent_title="合成手册")]


@pytest.mark.parametrize("cell,top,left", [("th", "型号", "- 型号：S1；"), ("td", "型号", "- 型号：S1；"),
                                           ("th", "", "【S1】")])
@pytest.mark.parametrize("second", [False, True])
def test_import_manual_tables_headers(split, cell, top, left, second):
    """TEST-293 / SC-293 左上角为空仍占行。首条产品记录不能混入第二条的表头。"""
    group = f'<{cell} rowspan="2">{top}</{cell}><{cell} colspan="2">接口</{cell}>'
    ports = f'<{cell}>VGA</{cell}><{cell}>HDMI</{cell}>'
    rows = [group, ports, _td("S1", "2", "0")]
    expected = [left + "接口/VGA：2；接口/HDMI：0。"]
    if second:
        rows.append(_td("S2", "3", "1"))
        expected.append(left.replace("S1", "S2") + "接口/VGA：3；接口/HDMI：1。")
    assert split._normalize_tables(_table(*rows)).strip().splitlines() == expected


def test_import_manual_tables_plain(split):
    plain = "USB & VGA < 4，5 > 3，A &amp; B，<b id='t'>原字</b>。\n| 接口 | 数量 |\n|---|---|\n|USB|2|"
    assert split._normalize_tables(plain) == plain
    one = _table(_td("VGA", "0"))
    two = _table(_td("USB", "2"), _td("扩展", "A &amp; B"))
    mixed = plain + one + plain + two + plain
    assert split._normalize_tables(mixed) == plain + "\n- VGA：0。\n" + plain + "\n- USB：2。\n- 扩展：A & B。\n" + plain


@pytest.mark.parametrize("source,expected", [
    (_table(_td("USB", "2"), _td("VGA", "0")), "- USB：2。\n- VGA：0。"),
    (_table(_td("", "S1", "S2"), _td("HDMI", "支持", "不支持")), "【HDMI】S1：支持；S2：不支持。"),
    (_table(_td("型号", "接口", "数量"), _td("S1", "VGA", "2")), "- 型号：S1；接口：VGA；数量：2。"),
])
def test_import_manual_tables_existing(split, source, expected):
    assert split._normalize_tables(source).strip() == expected


@pytest.mark.parametrize("source,visible", [
    (_table(_td("USB")), ["USB"]),
    (_table(_td("USB"), _td("HDMI")), ["USB", "HDMI"]),
    (_table(_td("S1", "VGA", "0")), ["S1", "VGA", "0"]),
    (_table(_td("", "75 Hz")), ["75 Hz"]),
    (_table('<td colspan="2">75 Hz</td>'), ["75 Hz"]),
    (_table("<th>端口</th><th>数量</th>"), ["端口", "数量"]),
    (_table(_td("S1", "VGA", "0"), _td("S2", "HDMI")), ["S1", "VGA", "0", "S2", "HDMI"]),
])
def test_import_manual_tables_unpaired(split, source, visible):
    text = split._normalize_tables(source)
    assert "：" not in text and "<td" not in text and "<th" not in text
    assert all(text.count(value) == 1 for value in visible)
    assert [text.index(v) for v in visible] == sorted(text.index(v) for v in visible)


@pytest.mark.parametrize("span", ["x", "0", "-1", "1.5", "3"])
def test_import_manual_tables_bad_rowspan(split, span):
    source = _table(f'<td rowspan="{span}">A</td><td>1</td>', _td("B", "2"))
    text = split._normalize_tables(source)
    assert all(v in text for v in "AB12") and "：" not in text


@pytest.mark.parametrize("first,second", [
    (("USB", "2"), ("HDMI", "")), (("USB", "2"), ("", "0")),
    (("USB", ""), ("HDMI", "0")), (("", "2"), ("HDMI", "")),
])
def test_import_manual_tables_incomplete_pair(split, first, second):
    """不把首个参数值当作第二行的列名，也不能丢掉已知的数量。"""
    text = split._normalize_tables(_table(_td(*first), _td(*second)))
    assert all(text.count(cell) == 1 for cell in (*first, *second) if cell)
    assert "USB：HDMI" not in text and "2：0" not in text and "2：HDMI" not in text


@pytest.mark.parametrize("marker", ["~~~", "```"])
def test_import_manual_tables_example(split, marker):
    literal = marker + "html\n" + _table(_td("注意", "S1 反例")) + "\n" + marker + "\n"
    piece = _table(_td("USB", "2"))
    assert split._normalize_tables(literal + piece) == literal + "\n- USB：2。\n"
    assert split._normalize_tables(marker + "\n" + piece) == marker + "\n" + piece


def test_import_manual_tables_unclear_row_group(split):
    source = _table('<td rowspan="2">S1</td>' + _td("VGA", "2"), _td("HDMI", "1"))
    text = split._normalize_tables(source)
    assert "：" not in text and all(t in text for t in ("S1", "VGA", "2", "HDMI", "1"))


def test_import_manual_tables_orphan_text(split):
    source = "<table>仅在充电时<tr>" + _td("VGA", "2") + "</tr>请勿并用</table>"
    text = split._normalize_tables(source)
    assert all(v in text for v in ("仅在充电时", "VGA", "2", "请勿并用"))


@pytest.mark.parametrize("before,after", [
    ("<td>仅限 60 Hz</td><tr>", "</tr>"),
    ("<tr>", "</tr><th>仅限 60 Hz</th>"),
    ("<tr><div><td>仅限 60 Hz</td></div>", "</tr>"),
])
def test_import_manual_tables_orphan_cell(split, before, after):
    """TEST-293 / SC-293 未进入行网格的单元格不得丢失或把条件套在错误参数上。"""
    text = split._normalize_tables("<table>" + before + _td("VGA", "2") + after + "</table>")
    assert "：" not in text and all(text.count(v) == 1 for v in ("仅限 60 Hz", "VGA", "2"))


@pytest.mark.parametrize("rows", [
    [("D1", "HDMI", "0"), ("D2", "VGA", "2")],
    [("扩展坞 X-55", "DP", "可用"), ("转换器 Z-317", "HDMI", "禁用")],
    [("短版", "HDMI", "0"), ("长版", "USB-C", "2"), ("加长版", "DP", "1")],
])
def test_import_manual_tables_headerless_records(split, rows):
    """TEST-293 / SC-293 同列连续编号或数量提示首行可能也是记录，禁止把首款当表头。"""
    text = split._normalize_tables(_table(*(_td(*row) for row in rows)))
    assert text.strip() == "- " + " ".join(value for row in rows for value in row)


def test_import_manual_tables_header_with_version(split):
    """接口名中的版本号不能掩盖常规列名，明确指定的表头优先。"""
    source = _table(_td("型号", "USB 3.0", "HDMI 2.1"), _td("S1", "2", "1"))
    assert split._normalize_tables(source).strip() == "- 型号：S1；USB 3.0：2；HDMI 2.1：1。"
    source = ("<table><thead><tr>" + _td("D1", "D2", "D3") + "</tr></thead><tr>"
              + _td("2", "1", "0") + "</tr></table>")
    assert split._normalize_tables(source).strip() == "- D1：2；D2：1；D3：0。"


def test_import_manual_tables_explicit_groups(split):
    head = '<thead><tr><td rowspan="2">机型</td><td colspan="2">接口</td></tr><tr>' + _td("VGA", "USB") + "</tr></thead>"
    body = '<tbody><tr><td rowspan="2">S1</td>' + _td("2", "0") + "</tr><tr>" + _td("1", "3") + "</tr></tbody>"
    source = '<TABLE class="spec"><caption>参数</caption>' + head + body + "</TABLE>"
    assert split._normalize_tables(source).strip().splitlines() == [
        "参数", "- 机型：S1；接口/VGA：2；接口/USB：0。", "- 机型：S1；接口/VGA：1；接口/USB：3。",
    ]


def test_import_manual_tables_header_boundary(split):
    head = '<thead><tr><th>型号</th><th>数量</th></tr></thead>'
    body = '<tbody><tr><th>S1</th><th>2</th></tr><tr>' + _td("S2", "1") + '</tr></tbody>'
    text = split._normalize_tables("<table>" + head + body + "</table>")
    assert text.strip().splitlines() == ["- 型号：S1；数量：2。", "- 型号：S2；数量：1。"]


def test_import_manual_tables_span_crossing_header(split):
    head = '<thead><tr><th rowspan="2">机型</th><th colspan="2">端口</th></tr></thead>'
    body = '<tbody><tr>' + _td("USB", "2") + "</tr><tr>" + _td("S2", "VGA", "0") + "</tr></tbody>"
    text = split._normalize_tables("<table>" + head + body + "</table>")
    assert "：" not in text and all(v in text for v in ("机型", "端口", "USB", "2", "S2", "VGA", "0"))


@pytest.mark.parametrize("span", ["99999999999", "2.5", "257", "0", "-1"])
def test_import_manual_tables_colspan_limit(split, span):
    text = split._normalize_tables(_table(f'<td colspan="{span}">限用</td>', _td("VGA", "0")))
    assert "：" not in text and all(text.count(v) == 1 for v in ("限用", "VGA", "0"))


def test_import_manual_tables_unlocated(split):
    one = _table(_td("USB", "2"))
    opaque = "<!-- " + one + " -->" + _table("<td>" + one + "</td>")
    assert split._normalize_tables(opaque + one) == opaque + "\n- USB：2。\n"
    assert split._normalize_tables("<table>未闭合" + one) == "<table>未闭合" + one
