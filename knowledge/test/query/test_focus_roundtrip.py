"""SC-194 用进程管道让页面的实际 fetch 经过 TestClient，不开放端口。"""
import json
import os
import re
import subprocess
import threading

import pytest

from knowledge.test.query.test_memory_preview import (
    ORIGIN, PENDING, VERSION, _template, ask, client, create_preview,
)
from knowledge.test.query.test_replan_delivery import FULL, TARGET


_BROWSER = r"""
const vm = require('node:vm');
const input = require('node:readline').createInterface({input:process.stdin})[Symbol.asyncIterator]();
async function rpc(message) {
  if (message) console.log(JSON.stringify(message));
  const {value} = await input.next();
  return JSON.parse(value);
}
function element(tag) {
  return {tag, value:'', children:[], handlers:{}, isConnected:true,
    replaceChildren(...items){this.children=items},
    append(...items){this.children.push(...items)},
    addEventListener(k,f){this.handlers[k]=f}, cloneNode:element, focus(){},
    get firstElementChild(){return this.children[0]}, after(){}, removeAttribute(){},
    querySelectorAll(){return []}, scrollIntoView(){}};
}
(async()=>{
  const config=await rpc(), dom=Object.fromEntries(config.ids.map(id=>[id,element(id)]));
  let elapsed=0, saved=JSON.stringify(config.record);
  const document={getElementById:id=>dom[id], createElement:element, createTextNode:element,
    querySelectorAll:()=>[], addEventListener(){}, visibilityState:'visible'};
  const context=vm.createContext({document,window:{addEventListener(){},innerWidth:360},
    Date:{now:()=>elapsed},performance:{now:()=>elapsed},
    setTimeout:()=>1,clearTimeout(){},AbortSignal:{timeout:()=>null},
    sessionStorage:{getItem:()=>saved,setItem:(_,v)=>{saved=v}},
    fetch:async(path,options)=>{
      const {status,headers,data}=await rpc({path,method:options.method||'GET',
        headers:options.headers||{},payload:options.body && JSON.parse(options.body)});
      return {status,ok:status===200,headers:{get:key=>headers[key.toLowerCase()]??null},json:async()=>data};
    }});
  vm.runInContext(config.script,context,{timeout:1500});
  const ready=async()=>{
    while(dom.newSession.disabled) await new Promise(r=>setImmediate(r));
  };
  const submit=async(text)=>{
    dom.query.value=text;
    dom.query.handlers.input();
    await dom.form.onsubmit({preventDefault(){}});
    await ready();
    return {draft:dom.query.value, title:dom.focus.children[0].textContent,
      record:JSON.parse(saved), blocked:dom.send.disabled};
  };
  await ready();
  elapsed=config.elapsed;
  const first=await submit(config.draft);
  // 第二次只由这里显式触发表单，期间没有调度任何重发。
  const second=await submit(config.next);
  console.log(JSON.stringify({first,second}));
  process.stdin.destroy();
})();
"""


def _roundtrip(c, sid, elapsed, change):
    template, page = _template()
    script, = re.findall(r"<script>(.*?)</script>", page, re.S)
    config = dict(ids=list(template.ids), script=script, elapsed=elapsed, draft="  选 D2\n ",
                  record=dict(session_id=sid, generation=1), next=FULL)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    history = []
    with subprocess.Popen(["node", "-e", _BROWSER], env=env, encoding="utf8",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as node:
        deadline = threading.Timer(12, node.kill)
        deadline.start()
        try:
            answer = config
            for _ in range(8):
                print(json.dumps(answer), file=node.stdin, flush=True)
                message = json.loads(node.stdout.readline())
                if "first" in message:
                    assert node.wait(timeout=3) == 0
                    return history, message
                path, method = message["path"], message["method"]
                assert (method, path) in {("GET", f"/history/{sid}/focus"), ("POST", "/query")}
                headers = message["headers"]
                resp = c.request(method, path, headers=headers, json=message.get("payload"))
                history.append((method, resp.status_code, headers.get(VERSION), headers.get("If-Match")))
                answer = dict(status=resp.status_code, headers=dict(resp.headers), data=resp.json())
                if len(history) == 1:
                    change()
            pytest.fail("出现额外请求")
        finally:
            deadline.cancel()
            if node.poll() is None:
                node.kill()


@pytest.mark.parametrize("race", ["local", "server", "other", "clear", "normal"])
def test_focus_roundtrip(isolated, monkeypatch, race):
    """TEST-194 / SC-194 超时、他页更换和跨代清理后，重新提交只能使用新设备版本。"""
    app = create_preview(monkeypatch, ORIGIN)
    now = [1000.0]
    app.state.memory.clock = lambda: now[0]
    with client(app) as c:
        sid = ask(c, PENDING)["session_id"]
        initial = c.get(f"/history/{sid}/focus").headers[VERSION]

        def change():
            if race in ("local", "server"):
                now[0] += 300
            if race == "other":
                assert ask(c, "D1", sid)["outcome"] == "no"
            if race == "clear":
                assert c.delete(f"/history/{sid}", headers={
                    "If-Match": "1", VERSION: initial, "Idempotency-Key": "clear-test",
                }).status_code == 200

        events, ui = _roundtrip(c, sid, 300000 if race == "local" else 0, change)
        read = ("GET", 200, None, None)
        increment = 1 if race in ("local", "server") else 2
        generation, version = (2, "0") if race == "clear" else (1, str(int(initial) + increment))
        first_submit = [] if race == "local" else [
            ("POST", 200 if race == "normal" else 409, initial, "1")]
        assert events == [read, *first_submit, read, ("POST", 200, version, str(generation)), read]
        assert ui["first"]["draft"] == ("" if race in ("normal", "clear") else "  选 D2\n ")
        assert ui["first"]["title"] == {
            "normal": "扩展坞 D2", "other": "扩展坞 D1",
        }.get(race, "尚未选择")
        for stage in ui.values():
            assert stage["record"] == {"session_id": sid, "generation": generation, "pending": None}
            assert not stage["blocked"]
        assert not ui["second"]["draft"] and ui["second"]["title"] == "扩展坞 D2"
        assert c.get(f"/history/{sid}/focus").json() == {"generation": generation, "target": TARGET}
