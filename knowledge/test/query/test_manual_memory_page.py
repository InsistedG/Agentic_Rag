"""TEST-392 / SC-392 使用宿主实际模板，在 Node 中检查输入和引用明细。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.memory_preview import page as original_page
from knowledge.test.query.test_citation_origin_page import _SCRIPT
from knowledge.test.query.test_manual_memory import manual_client
from knowledge.test.query.test_memory_preview import ask
from knowledge.test.query.test_pending_delivery import SETUP


def execute(source, data):
    env = {k: os.environ[k] for k in ("PATH", "WINDIR", "SYSTEMROOT") if k in os.environ}
    proc = subprocess.run(["node", "-e", source], input=json.dumps(data), env=env, check=True,
                          timeout=10, capture_output=True, encoding="utf-8")
    return json.loads(proc.stdout)


@pytest.fixture
def manual_page(isolated, monkeypatch):
    with manual_client(monkeypatch) as c:
        res = c.get("/front/chat.html")
        assert res.status_code == 200 and "no-store" in res.headers["cache-control"]
        assert "default-src 'none'" in res.headers["content-security-policy"]
        yield c, res.text


def test_manual_memory_page_identity(manual_page):
    _, page = manual_page
    assert 'data-manual="dual"' in page and "双频手册" in page and "离线模拟" in page
    assert "D1 双频对照" in page and f'data-followup="{chain("D1").question}"' in page
    assert 'data-manual="dual"' not in original_page() and "D1 双频对照" not in original_page()
    assert page.count("<script>") == 1 and "<script src" not in page


def _body(page):
    return 'document.body={dataset:' + json.dumps(
        {"manual": "dual"} if 'data-manual="dual"' in page else {}) + '};\n'


def test_manual_memory_page_actions(manual_page):
    _, page = manual_page
    script = page[page.index("function fillOptions"):page.index("function notify")]
    targets = [SETUP, dict(SETUP, mode="1080p 60Hz"), None, dict(SETUP, kind="single"),
               dict(SETUP, item="D4"), dict(SETUP, left="S5", right="S6"),
               dict(SETUP, mode="720p 75Hz"), dict(SETUP, item="D3", mode="1080p 60Hz"),
               dict(SETUP, item="D5", mode="1080p 60Hz")]
    harness = r"""
const vm = require('node:vm');
const {script, targets} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const init = `
let fillSpec, draftOrigin, stale=false;
const document={}, query={value:'',focus(){},addEventListener(){}}, defaultHint='';
const refreshIfExpired=()=>stale, notify=()=>{};
const box={replaceChildren(...items){this.items=items}};
const el=id=>box, make=(tag,text)=>({tag,text});`;
const check = `
const options=targets.map(t=>fillOptions(t)?.values??null);
fillSpec=fillOptions(targets[0]);
showFills(false);
if (!fillSpec) throw Error('missing amendment');
const button=box.items[1], clicks=[];
function click(){button.onclick(); clicks.push(query.value)}
query.value='原草稿';click();
query.value='';stale=true;click();
stale=false;query.readOnly=true;click();
query.readOnly=false;click();
showFills(true);click();
({options,clicks});`;
process.stdout.write(JSON.stringify(vm.runInNewContext(init+script+check,{targets},{timeout:1000})));
"""
    result = execute(harness, dict(script=_body(page) + script, targets=targets))
    low, high = ["刷新率改成 60 Hz"], ["刷新率改成 75 Hz"]
    assert result["options"] == [low, high, None, None, None, None, None, high, high]
    assert result["clicks"] == ["原草稿", "", "", low[0], ""]


@pytest.mark.parametrize("stream", [False, True])
def test_manual_memory_page_sources(manual_page, stream):
    c, page = manual_page
    make = re.search(r"^function make\(.*?^\}", page, re.S | re.M)[0]
    fragment = page[page.index("function verificationSummary"):page.index("const bottom")]
    results = [ask(c, chain(dock).question, stream=stream) for dock in ("D1", "D3", "D5")]
    views = execute(_SCRIPT, dict(script=_body(page) + make + "\n" + fragment, results=results))
    for view, places, total in zip(views, (4, 3, 5), (4, 3, 4), strict=True):
        assert f"{places} 处引文 · {total} 片原文" in view["summary"]
        assert len(view["proof"]) == places
        assert len({proof[0][2] for proof in view["proof"]}) == total
        assert all(proof[1][2] == "首轮 · 向量检索" for proof in view["proof"])
    assert sum(line.startswith("D5 在") for line in views[-1]["lines"]) == 2
