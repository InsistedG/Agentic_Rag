"""TEST-316 / SC-316 本机重排工作台使用真实模板和离线浏览器替身。"""
import pytest

from knowledge.test.query.test_workbench_form import replay


DOCKS = ("D1", "D2", "D3", "D5")
CATALOG = {"interfaces": ["A1", "B2"], "layouts": [["H1", dock, "S1", "S2"] for dock in DOCKS]}
LIVE = dict(CATALOG, simulated=True, liveBge=True)
READ_MODE = """
result=[nodes.environment.textContent, nodes.hint.textContent,
        nodes.resolution.children.map(e=>e.value), nodes.rate.children.map(e=>e.value)];
"""


def test_live_bge_explains_scope():
    badge, hint, _, _ = replay(READ_MODE, LIVE)
    assert badge == "本机 BGE"
    for phrase in ("合成手册", "BGE-M3", "预编码", "内存检索", "实时重排", "模拟", "规划", "HyDE",
                   "单轮", "一次只处理一个问题", "1080p 75Hz", "请勿输入个人信息"):
        assert phrase in hint


def test_live_bge_fixed_mode():
    _, _, resolution, rate = replay(READ_MODE, LIVE)
    assert resolution == ["1080"] and rate == ["75"]


@pytest.mark.parametrize("flags", [
    {"simulated": True}, {"simulated": False}, {"liveBge": True},
    {"simulated": False, "liveBge": True}, {"simulated": "true", "liveBge": True},
    *({"simulated": True, "liveBge": flag} for flag in (False, "true", 1)),
])
def test_live_bge_requires_two_explicit_flags(flags):
    badge, hint, resolution, rate = replay(READ_MODE, dict(CATALOG, **flags))
    assert "BGE" not in badge + hint
    if flags.get("simulated") is True:
        assert badge == "离线模拟"
        assert hint == "仅使用合成手册。每次独立核验，不继承上轮条件。请勿输入个人信息。"
    assert resolution == ["1080", "1440", "2160"] and rate == ["75", "60", "120", "144"]


def test_live_bge_try_each_setup_and_reverse_comparison_without_submitting():
    guide, setups, comparison, single, calls = replay("""
const setups=nodes.layout.children.map(option=>{
  change('layout',option.value);
  return [nodes.question.value,nodes.portExample.textContent];
});
change('kind','compare');change('first','B2');
const comparison=nodes.question.value;
change('kind','single');
result=[nodes.emptyHint?.textContent ?? '',setups,comparison,nodes.question.value,calls];
""", LIVE)
    assert all(dock in guide for dock in DOCKS)
    assert not any(label in guide for label in ("可行", "资料不足", "冲突", "已核实"))
    assert setups == [[f"H1 通过 {dock} 同时连接 S1 和 S2，1080p 75Hz 可行吗？",
                       f"H1 通过 {dock} 同时连接 S2（HDMI）和 S1（VGA），1080p 75Hz 可行吗？"]
                      for dock in DOCKS]
    assert comparison == "对比 B2 和 A1 的接口" and single == "B2 有哪些接口？"
    assert not calls


@pytest.mark.parametrize("stream", [True, False])
def test_live_bge_preserves_manual_mode_and_displays_clarification(stream):
    query = "H1 通过 D2 同时连接 S1 和 S2，1080p 60Hz 可行吗？"
    calls, state, answer, sources = replay("const stream=" + str(stream).lower() + ";" + """
result=(async()=>{
  const sid='a'.repeat(48);
  const final={status:'completed',outcome:'clarify',done_list:['路径与取证'],
               answer:'请补充或确认目录内的型号与完整查询条件。'};
  nodes.stream.checked=stream;
  response={session_id:sid,...(stream?{task_id:'q_'+'c'.repeat(32)}:final)};
  change('layout','1');
  change('question',nodes.question.value.replace('75Hz','60Hz'),'input');
  await submit();
  if(stream){
    assert.ok(nodes.run.disabled);
    await submit();
    assert.equal(streams.length,1);
    streams[0].frame('final',final);
    assert.ok(streams[0].closed);
  }
  assert.ok(!nodes.run.disabled);
  return [calls,nodes.state.textContent,nodes.summary.textContent,nodes.evidence.textContent];
})();
""", LIVE)
    assert calls == [["/query", {"query": query, "is_stream": stream}]]
    assert state == "待补充" and answer == "请补充或确认目录内的型号与完整查询条件。"
    assert not sources
