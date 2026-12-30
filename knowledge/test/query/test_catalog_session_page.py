"""SC-417、418 · 对真实事件终态执行页面脚本，Node 无网络、无用户资料。"""
import json
from pathlib import Path
import re

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_catalog_session_http import consume, focus, send
from knowledge.test.query.test_catalog_session_preview import client, PAGE, HIGH
from knowledge.test.query.test_manual_memory_page import execute


def html():
    return Path(__file__).with_name("catalog_session_lab.html").read_text("utf8")


def test_layout():
    """TEST-417 / SC-417 只在当前页执行可信脚本，操作可键盘到达。"""
    text = html()
    for key in ("模拟", "手册", "当前设备", "核验", "D1", "D2", "D3", "D5", "60 Hz", "75 Hz",
                "viewport", "@media", "prefers-reduced-motion", ":focus-visible", 'role="status"',
                'for="query"', 'id="query"', "<svg", "<button"):
        assert key in text
    for forbidden in ("innerHTML", "insertAdjacentHTML", "document.write", "eval(", "localStorage",
                      "sessionStorage", "http://", "https://", "method:'DELETE'", "window.open"):
        assert forbidden not in text


# 仅读取实际脚本，DOM 替身禁止 HTML 注入，保留文本、按钮事件及折叠明细。
DOM = r"""
const vm=require("node:vm"), data=JSON.parse(require("fs").readFileSync(0,"utf8"));
const nodes={}, timer=[], posts=[], streams=[], gets=[];
let now=100, blocked=false;
class El {
  constructor(tag="div"){this.tag=tag;this.value="";this.children=[];this.dataset={};this.hidden=false;}
  set innerHTML(v){throw Error("html")}
  set textContent(v){this.children=[v]}
  get textContent(){return this.children.map(x=>typeof x==="object"?x.textContent:x).join("")}
  replaceChildren(...items){this.children=items}
  append(...items){this.children.push(...items)}
  setAttribute(k,v){this[k]=v}
  focus(){}
  addEventListener(k,fn){this["on"+k]=fn}
  click(){if(!this.disabled)this.onclick?.({preventDefault(){},target:this})}
}
const document={getElementById:id=>nodes[id]??=new El(),createElement:tag=>new El(tag),
                addEventListener:(key,fn)=>{document[key]=fn},hidden:false};
const env={document,performance:{now:()=>now},Date:{now:()=>now},AbortController,
  setTimeout:(fn,ms)=>{const t={fn,ms};timer.push(t);return t},clearTimeout:t=>{if(t)t.off=true},
  setInterval:(fn,ms)=>({fn,ms}),clearInterval(){},confirm:()=>!blocked,
  EventSource:class{constructor(url){this.url=url;streams.push(this)}
    addEventListener(k,f){this[k]=f} close(){this.closed=true}
    fire(k,row){(this[k]??this["on"+k])({data:JSON.stringify(row)})}},
  fetch:async (url,options={})=>{
    const post=url==="/query";(post?posts:gets).push({url,options});
    const r=(post?data.post:data.get).shift();
    if(!r)throw Error("unexpected request");
    return {ok:r.code===200,status:r.code,json:async()=>r.body,headers:{get:k=>r.headers?.[k]??null}};
  }};
env.window=env;env.addEventListener=()=>{};
const ctx=vm.createContext(env), run=src=>vm.runInContext(src,ctx,{timeout:1500});
const n=id=>document.getElementById(id), text=id=>n(id).textContent;
const flush=()=>new Promise(r=>setImmediate(r));
function dump(){return {result:text("result"),focus:text("focus"),msg:text("status"),draft:n("query").value}}
function submit(){n("ask").onsubmit({preventDefault(){}})}
function type(s){n("query").value=s;n("query").oninput?.()}
function buttons(id){return n(id).children.filter(x=>x.tag==="button")}
function hit(id,label){const b=buttons(id).find(x=>x.textContent===label);if(!b)throw Error(label);b.click()}
run(data.script);
(async()=>{BODY})().then(r=>process.stdout.write(JSON.stringify(r)));
"""


def simulate(body, **data):
    scripts = re.findall(r"<script>(.*?)</script>", html(), re.S)
    assert len(scripts) == 1
    return execute(DOM.replace("BODY", body), dict(script=scripts[0], **data))


def exchange(c, q, sid=None):
    version = focus(c, sid).headers["X-Device-Version"] if sid else None
    res = send(c, q, sid, stream=True, version=version).json()
    frames = consume(c, res["task_id"])
    f = focus(c, res["session_id"])
    return (dict(code=200, body=res),
            dict(code=200, body=f.json(), headers={"X-Device-Version": f.headers["X-Device-Version"],
                 "X-Device-TTL-Ms": f.headers.get("X-Device-TTL-Ms")}), frames[-1][1])


@pytest.mark.parametrize("dock", HIGH)
@pytest.mark.parametrize("hz", [60, 75])
def test_render_original_citations(client, dock, hz):
    """TEST-417 / SC-417 同片冲突保留两条原句，无证的设备不生成引用。"""
    assert client.get(PAGE).text == html()
    _, f, row = exchange(client, chain(dock, f"1080p {hz}Hz").question)
    page = simulate('env.final=data.final;env.snapshot=data.snapshot;'
                    'run("showFocus(snapshot);showResult(final)");return dump()',
                    final=row, snapshot=f["body"]["target"])
    for sentence in row["answer"].split("\n\n"):
        assert sentence.split("〔")[0] in page["result"]
    for source in row["citation_origins"]:
        key = source["chunk_id"]
        assert page["result"].count(key) == row["answer"].count(key)
    assert "向量" in page["result"]
    if row["outcome"] in ("yes", "no"):
        assert dock in page["focus"] and f"{hz}Hz" in page["focus"]
    else:
        assert dock not in page["focus"] and "未记录" in page["focus"]


def test_no_untrusted_markup_or_wrong_hit():
    row = dict(status="completed", outcome="no", answer="<b>结论</b>\n\n<img>〔D1 · 原片 9300000000000012〕",
               citation_origins=[dict(item="D2", chunk_id="9300000000000012", hits=[dict(channel="embedding", round=1)])])
    result = simulate('env.final=data.final;run("showResult(final)");return dump()', final=row)["result"]
    assert "<img>" in result and "<b>结论</b>" in result and "向量" not in result


# TEST-418 / SC-418 以实际三轮请求/响应驱动事件，控制乱序及故障。
def series(c, questions):
    post, get, final = [], [], []
    sid = None
    for q in questions:
        r, f, answer = exchange(c, q, sid)
        sid = r["body"]["session_id"]
        post.append(r)
        get.append(f)
        final.append(answer)
    return dict(post=post, get=get, final=final)


START = """
const send=async i=>{
  submit();await flush();
  streams[i].fire("final",data.final[i]);await flush();
};
"""


def test_no_unrequested_send_or_draft_loss():
    rows = simulate("""
const initial=dump();hit("rates","60 Hz");hit("docks","D5");
const chosen=dump();type("手写的问题");hit("docks","D3");n("missing").click();
const kept=dump();n("clear").click();n("missing").click();
return [initial,chosen,kept,dump(),posts.length];
""")
    first, chosen, kept, missing, count = rows
    assert "D1" in first["draft"] and "75Hz" in first["draft"] and "D1" not in first["focus"]
    assert chosen["draft"] == chain("D5", "1080p 60Hz").question
    assert kept["draft"] == "手写的问题" and count == 0
    assert "扩展坞" in missing["draft"] and "D5" not in missing["draft"]


def test_flow(client):
    data = series(client, [chain("D1").question, "改为 60 Hz", "忘记设备"])
    rows = simulate(START+"""
submit();submit();await flush();
streams[0].fire("progress",{running_list:["路径与取证"],answer:"错误正文"});
const during=dump();
streams[0].fire("final",data.final[0]);await flush();
const first=dump();hit("follow","改为 60 Hz");const filled=dump();
await send(1);streams[0].fire("final",data.final[0]);await flush();
const second=dump();
n("forget").click();const before=posts.length;blocked=true;submit();await flush();
const escaped=posts.length;blocked=false;await send(2);
return {during,first,filled,second,before,escaped,after:dump(),posts,
        streams:streams.map(s=>[s.url,s.closed]),gets:gets.map(g=>g.url)};
""", **data)
    assert "路径与取证" in rows["during"]["msg"]
    assert not rows["during"]["result"] and rows["first"]["draft"] == ""
    assert rows["filled"]["draft"] == "改为 60 Hz"
    assert "不可行" in rows["first"]["result"] and "60Hz" in rows["second"]["result"]
    assert "75Hz" not in rows["second"]["result"]
    assert rows["before"] == rows["escaped"] == 2 and len(rows["posts"]) == 3
    assert "未记录" in rows["after"]["focus"] and "原片" not in rows["after"]["result"]
    for i, req in enumerate(rows["posts"]):
        opt = req["options"]
        assert opt["method"] == "POST" and opt["headers"]["Prefer"] == 'include="citation-origins"'
        body = json.loads(opt["body"])
        assert body["is_stream"] is True
        if i:
            assert body["session_id"] == data["post"][0]["body"]["session_id"]
            assert opt["headers"]["If-Match"] == "1"
            assert opt["headers"]["X-Device-Version"] == data["get"][i-1]["headers"]["X-Device-Version"]
        else:
            assert "If-Match" not in opt["headers"] and not body.get("session_id")
        assert rows["streams"][i] == ["/stream/"+data["post"][i]["body"]["task_id"], True]
    assert rows["gets"] == ["/history/"+data["post"][0]["body"]["session_id"]+"/focus"] * 3


@pytest.mark.parametrize("missing,choice", [("扩展坞同时连接 S1 和 S2，1080p 75Hz", "D2"),
                                           ("D1 同时连接 S1 和 S2，1080p", "60 Hz"),
                                           ("D1 同时连接 S1 和 S2，75Hz", "1080p")])
def test_pending(client, missing, choice):
    question = "H1 通过 " + missing + " 可行吗？"
    data = series(client, [question, choice])
    assert data["get"][0]["body"]["target"]["kind"].startswith("pending")
    rows = simulate(START+"""
type(data.q);await send(0);hit("follow",data.choice);
const first=dump();await send(1);return [first,dump()];
""", **data, q=question, choice=choice)
    assert "待补" in rows[0]["focus"] and rows[0]["draft"] == choice
    assert "可续问" in rows[1]["focus"] and "原片" in rows[1]["result"]


@pytest.mark.parametrize("fault", ["error", "timeout", "stale", "conflict", "missing", "bad_version",
                                   "bad_task", "failed", "expired", "server"])
def test_block_stale(client, fault):
    data = series(client, [chain("D1").question, "改为 60 Hz"])
    rows = simulate(START+"""
await send(0);type("改为 60 Hz");
if(data.fault==="expired"){
  now+=1800001;for(const t of timer.slice())if(!t.off)t.fn();
}else{
  const f=data.fault;
  if(f==="conflict")data.post[0].code=409;
  if(f==="server")data.post[0].code=503;
  if(f==="missing")data.get[0].code=404;
  if(f==="bad_task")data.post[0].body.task_id="../unexpected";
  if(f==="bad_version")data.get[0].headers["X-Device-Version"]="1,2";
  if(f==="stale")data.get[0].body.generation=2;
  if(f==="failed")data.final[1].status="failed";
  submit();await flush();
  const stream=streams[1];
  if(f==="error")stream.fire("error",{});
  else if(f==="timeout")for(const t of timer.slice())if(!t.off)t.fn();
  else if(stream)stream.fire("final",data.final[1]);
  await flush();
  if(stream)stream.fire("final",data.final[1]);
}
await flush();return [dump(),posts.length,streams.length];
""", **data, fault=fault)
    state, posts, streams = rows
    assert state["draft"] == "改为 60 Hz" and state["msg"]
    assert "原片" not in state["result"] and "可行" not in state["result"]
    assert "D1" not in state["focus"]
    assert posts == (1 if fault == "expired" else 2)
    if fault in ("conflict", "bad_task", "server"):
        assert streams == 1


@pytest.mark.parametrize("forget", ["忘记设备", "忘记这套设备", "忘记这套设备！", "忘记设备。"])
def test_click_cannot_bypass_forget_prompt(client, forget):
    data = series(client, [chain("D1").question])
    rows = simulate(START+"""
await send(0);type(data.command);blocked=true;submit();await flush();
return [posts.length,dump()];
""", **data, command=forget)
    assert rows[0] == 1 and rows[1]["draft"] == forget and "D1" in rows[1]["focus"]


def test_use_confirmed_dock_on_next_preset(client):
    data = series(client, [chain("D2", "1080p 60Hz").question])
    rows = simulate(START+"""
type(data.q);await send(0);hit("rates","75 Hz");const draft=dump();
hit("docks","D5");return [draft,dump()];
""", **data, q=chain("D2", "1080p 60Hz").question)
    assert rows[0]["draft"] == chain("D2").question
    assert rows[1]["draft"] == chain("D5").question


def test_resync_after_conflict_before_manual_retry(client):
    data = series(client, [chain("D1").question, "改为 60 Hz"])
    data["post"].insert(1, {"code": 409})
    data["get"].insert(1, data["get"][0])
    rows = simulate(START+"""
await send(0);type("改为 60 Hz");submit();await flush();
const failed=dump();submit();await flush();const tries=posts.length;
n("sync").click();await flush();const sync=dump();
await send(1);return [failed,tries,sync,dump(),posts.length];
""", **data)
    assert not rows[0]["result"] and rows[1] == 2
    assert "75Hz" in rows[2]["focus"] and rows[2]["draft"] == "改为 60 Hz"
    assert "60Hz" in rows[3]["result"] and rows[4] == 3


def test_deadline_does_not_follow_wall_clock_backwards(client):
    data = series(client, [chain("D1").question])
    state = simulate(START+"""
await send(0);env.Date.now=()=>0;now+=1800001;
document.visibilitychange();return dump();
""", **data)
    assert "原片" not in state["result"] and "D1" not in state["focus"]
