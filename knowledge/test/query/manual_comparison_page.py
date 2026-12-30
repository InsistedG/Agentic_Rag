"""只渲染已通过双份指纹核对的本机实测快照。"""
from html import escape
from pathlib import Path
from string import Template


CASES = ("D2", "D1", "D3", "D5", "compare")
_LABELS = {"yes": "可行", "no": "不可行", "unknown": "资料不足", "facts": "已核实", "conflict": "资料冲突"}
_REASONS = {
    "D2": "原手册支持双屏输出，表格却有同一模式下的相反说明。补查后仍无法核实，建议先核对 D2 的手册版本。",
    "D1": "原手册明确否定这一接法，表格却有同一模式下的相反说明。这条提醒不足以推翻原文，也不能忽略。",
    "D3": "列出 HDMI 和 VGA 两个接口，无法证明它们能同时输出。还需要双屏模式下分辨率与刷新率的明确说明。",
    "D5": "两条原文对 75 Hz 的支持情况直接冲突。表格提到的是 60 Hz，不能据此判断 75 Hz 是否可用。",
    "compare": "表格只给出了个别接口的数量，缺少两款设备的完整接口清单。不能据此推断其他接口是否存在。",
}


def _panel(name, row):
    outcome = row["outcome"]
    status = _LABELS[outcome]
    if row["stop"] == "no_progress":
        stop = "补查后没有新增依据，停止检索"
    elif outcome == "conflict":
        stop = "同一条件下有相反的直接引文"
    elif outcome == "no":
        stop = "已有一个必要条件不满足"
    else:
        stop = "所有必要条件均有依据" if outcome == "yes" else "两款接口均有直接引文"
    heading = "原手册" if name == "original" else "加入表格后"
    answer = escape(row["answer"])
    return f"""<article id="{name}" data-verdict="{escape(outcome)}">
      <div class="eyebrow">{heading}</div>
      <h2>{status}</h2><p>{stop}</p>
      <dl>
        <div><dt>检索次数</dt><dd>{row['attempts']}</dd></div>
        <div><dt>补查轮次</dt><dd>{row['rounds']}</dd></div>
        <div><dt>引用数</dt><dd>{len(row['origins'])}</dd></div>
      </dl>
      <details><summary>查看{heading}的回答原文</summary><pre>{answer}</pre></details>
    </article>"""


def render(reports, case):
    if type(case) is not str or case not in CASES:
        raise ValueError("unknown_case")
    links = []
    for key in CASES:
        active = ' aria-current="page"' if case == key else ""
        label = "A1 与 B2" if key == "compare" else f"{key} 扩展坞"
        links.append(f'<a href="?case={key}"{active}>{label}</a>')
    compare = case == "compare"
    question = "A1 和 B2 的接口有什么区别？" if compare else f"{case} 能同时接两台屏幕吗？"
    condition = "对比 A1 和 B2 的接口清单" if compare else f"H1 通过 {case} 连接 S1 和 S2 · 1080p / 75 Hz"
    panels = [_panel(k, reports[k]["delivery"]["sync"][case]) for k in ("original", "tables")]
    template = Template(Path(__file__).with_name("manual_comparison.html").read_text(encoding="utf8"))
    return template.substitute(nav="".join(links), question=question, condition=condition,
                               panels="".join(panels), reason=_REASONS[case],
                               device="A1 · B2" if compare else case)
