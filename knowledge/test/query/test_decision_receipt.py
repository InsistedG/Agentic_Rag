"""TEST-159 / SC-159，用隔离宿主实际终态回放多轮页的核验明细。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_memory_preview import ORIGIN, PENDING, _template, ask, client, create_preview


_START = ["确认会话范围", "路径与取证", "核对必要条件"]
_EXTRA = ["定向补查 1", "复核条件 1", "重排剩余任务", "定向补查 2", "复核条件 2"]
_END = ["整理可见证据", "核验陈述和来源", "答案已核验"]
_STEPS = ["检索当前问题的资料", "核对必要条件", "针对缺少依据的条件补查，再核对结果",
          "重新规划剩余任务，完成第二轮补查与复核", "核验答案和引用来源"]


def _expected(rounds, citations):
    return dict(rounds=rounds, citations=citations, steps=_STEPS[:2 + rounds] + _STEPS[-1:])


def _project(rows):
    """直接执行模板的投影函数。沙箱不提供 DOM、存储、系统环境或请求接口。"""
    _, html = _template()
    fn = re.search(r"^function verificationSummary\(result, citations\) \{.*?^\}", html, re.M | re.S)
    assert fn, "多轮页缺少核验终态投影函数"
    harness = r"""
    const vm = require('node:vm');
    const {fn, rows} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    const before = JSON.stringify(rows);
    const results = vm.runInNewContext(fn + '\nrows.map(args => verificationSummary(...args))',
                                       {rows}, {timeout: 1000});
    if (results.includes(undefined) || before !== JSON.stringify(rows)) throw Error();
    process.stdout.write(JSON.stringify(results));
    """
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "WINDIR") if key in os.environ}
    proc = subprocess.run(["node", "-e", harness], check=True, capture_output=True,
                          env=env, timeout=10, encoding="utf-8",
                          input=json.dumps(dict(fn=fn[0], rows=rows)))
    return json.loads(proc.stdout)


@pytest.mark.parametrize("stream", [False, True])
def test_receipt_host(isolated, monkeypatch, stream):
    """TEST-159 / SC-159 同步和 SSE 均能区分补查有结论、补查仍缺证、初次发现冲突。"""
    cases = [
        (chain("D2").question, "yes", 0, 4),
        (chain("D3").question, "unknown", 1, 3),
        (chain("D4").question, "no", 1, 4),
        (chain("D5").question, "conflict", 0, 5),
        ("A1 有哪些接口？", "facts", 0, 1),
        ("C1 有哪些接口？", "unknown", 1, 0),
        (PENDING, "clarify", None, 0),
        ("你好", "direct", None, 0),
        ("T1 有哪些接口？", "failed", None, 0),
    ]
    rows, expected = [], []
    with client(create_preview(monkeypatch, ORIGIN)) as c:
        for question, code, rounds, count in cases:
            result = ask(c, question, stream=stream)
            assert result["outcome"] == code
            assert result["status"] == ("failed" if code == "failed" else "completed")
            refs = re.findall(r"^.+〔.+ · 原片 ([0-9]+)〕$", result["answer"], re.M)
            assert len(refs) == count and all(int(ref) > 2**53 for ref in refs)
            if rounds is not None:
                done = _START + _EXTRA[:rounds * 2] + _END
                if code in ("yes", "no", "facts"):
                    done.append("更新会话目标")
                assert result["done_list"] == done
            rows.append((result, len(refs)))
            expected.append(_expected(rounds, count) if rounds is not None else None)
    assert _project(rows) == expected


def test_receipt_delayed(isolated, monkeypatch):
    """TEST-159 / SC-159 迟到订阅的核验结果被撤回，不能从先前的进度恢复明细。"""
    with client(create_preview(monkeypatch, ORIGIN)) as c:
        old = c.post("/query", json={"query": chain("D4").question, "is_stream": True}).json()
        assert ask(c, "忘记这套设备", old["session_id"])["outcome"] == "forgotten"
        frames = c.get("/stream/" + old["task_id"]).text
        before, final = frames.split("event: final\ndata: ")
        assert "event: progress" in before and "原片" not in frames
        result = json.loads(final)
        assert result["status"] == "failed" and not result["done_list"]
    assert _project([(result, 0)]) == [None]


def _terminal(done):
    return dict(status="completed", error="", outcome="unknown", running_list=[],
                answer="SYNTHETIC_PRIVATE", done_list=done)


def test_receipt_whitelist():
    """TEST-159 / SC-159 只展示固定核验短句，重排和补查区分轮次，记忆事件与正文均不进入摘要。"""
    rows, expected = [], []
    for rounds, extra in enumerate(([], _EXTRA[:2], _EXTRA)):
        for suffix in ([], ["更新会话目标"], ["沿用已确认条件"], ["沿用已确认条件", "更新会话目标"],
                       ["已撤回旧目标"], ["记忆暂不可用"], ["旧记录待清理"]):
            rows.append((_terminal(_START + extra + _END + suffix), 7))
            expected.append(_expected(rounds, 7))
    assert _project(rows) == expected


def test_receipt_invalid_sequence():
    """TEST-159 / SC-159 跳轮、漏复核、先后颠倒、重复、越界和未允许的记忆事件全部拒绝。"""
    done = _START + _EXTRA + _END
    cases = [done[:i] + done[i + 1:] for i in range(len(done))]
    cases += [done[:i] + [label] + done[i:] for i, label in enumerate(done)]
    cases += [done[:i] + [done[i + 1], done[i]] + done[i + 2:] for i in range(len(done) - 1)]
    cases += [_START + extra + _END for extra in (
        ["定向补查 1"], ["复核条件 1"], _EXTRA[2:], _EXTRA + ["定向补查 3", "复核条件 3"],
        ["<SYNTHETIC_PRIVATE>"], ["保守退出"], [None], [["定向补查 1"], "复核条件 1"],
    )]
    cases += [done + tail for tail in (
        ["更新会话目标", "沿用已确认条件"], ["更新会话目标", "旧记录待清理"],
        ["沿用已确认条件", "沿用已确认条件"], ["答案已核验"], ["SYNTHETIC_PRIVATE"],
    )]
    assert _project([(_terminal(labels), 4) for labels in cases]) == [None] * len(cases)


def test_receipt_invalid_result():
    """TEST-159 / SC-159 非核验路径混入完整成功阶段也不能误报。拒绝类型转换、缺字段及非法条数。"""
    valid = _terminal(_START + _END)
    rows = [(None, 1), ({}, 1), ([], 1)]
    rows += [({k: v for k, v in valid.items() if k != key}, 1) for key in valid]
    for key, values in {
        "status": ["failed", "processing", ["completed"]],
        "outcome": ["direct", "clarify", "failed", "forgotten", "pending", "other", ["yes"]],
        "error": ["query_failed", None, False],
        "answer": ["", "  ", None, 5],
        "running_list": [None, "", ["核验陈述和来源"]],
        "done_list": [None, [], {}, ",".join(valid["done_list"])],
    }.items():
        rows += [(dict(valid, **{key: value}), 1) for value in values]
    rows += [(valid, value) for value in (None, -1, 0.5, 2**53, "1", True)]
    assert _project(rows) == [None] * len(rows)


@pytest.mark.parametrize("extra,outcome,headline", [
    ([], "conflict", "首轮核验"), (_EXTRA[:2], "no", "补查 1 轮"),
    (_EXTRA, "yes", "补查 2 轮"), (["定向补查 1"], "yes", None), ([], "clarify", None),
])
def test_receipt_dom(extra, outcome, headline):
    """TEST-159 / SC-159 执行实际渲染与摘要衔接，计数只取已展示原片，不改变结论和引用。"""
    _, html = _template()
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert re.search(r"render\(turn.body, result.answer\);\s*showVerification\(turn.body, result\);", script)
    start = script.index("function verificationSummary")
    fragment = script[start:script.index("const bottom", start)]
    result = _terminal(_START + extra + _END)
    result.update(outcome=outcome,
                  answer="结论\n一句〔H1 · 原片 9007199254740993〕\n缺失原片 22\n一句〔S1 · 原片 9007199254740994〕")
    harness = r"""
    const data = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    function make(tag, text, cls) {
      const children = [];
      return {tag, text, cls, children, append(...items){ children.push(...items); }};
    }
    let summary = null;
    const body = make('div', '');
    body.replaceChildren = node => {
      body.children.length=0;
      body.append(node);
      body.firstElementChild = node;
      node.after = part => {summary = part};
    };
    body.querySelectorAll = selector => {
      if (selector !== '.proof small') throw Error();
      return body.children.filter(row => row.cls?.startsWith('proof')).flatMap(row=>row.children);
    };
    require('node:vm').runInNewContext(data.fragment+
      '\nrender(body,result.answer);showVerification(body,result);',
      {make,body,result:data.result}, {timeout:1000});
    process.stdout.write(JSON.stringify([body.children, summary]));
    """
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    trace = subprocess.run(["node", "-e", harness], check=True, capture_output=True, encoding="utf8",
                           timeout=10, env=env, input=json.dumps(dict(fragment=fragment, result=result)))
    rows, details = json.loads(trace.stdout)
    assert rows[0]["text"] == "结论" and rows[2]["text"] == "缺失原片 22"
    assert [rows[i]["children"][0]["text"] for i in (1, 3)] == [
        "H1 · 原片 9007199254740993", "S1 · 原片 9007199254740994"]
    if headline is None:
        assert details is None
        return
    assert details["tag"] == "details"
    title, steps = details["children"]
    assert title["tag"] == "summary" and headline in title["text"] and "2 条原片" in title["text"]
    assert steps["tag"] == "ol" and steps["children"][-1]["text"] == _STEPS[-1]
