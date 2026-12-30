"""SPEC-152 · 只使用替身，实测批次另验。"""
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import live_benchmark, live_calibration
from knowledge.evaluation.live_semantic import Judge
from knowledge.test.query.test_live_calibration import Fake, fixture

pytestmark = pytest.mark.usefixtures("isolated")


def controls(prefix="本节以扩展坞演示显示输出。"):
    rows, docs, other, other_docs, cases = fixture()
    for r in rows:
        case = next(c for c in live_benchmark.load_cases() if c["id"] == r["id"])
        p = r["proof"][0]
        start = "很早的背景材料。\n"+prefix+"\n\n"
        docs[case["items"][0],p["cid"]] = start+case["phrase"]+"\n不应外发的后文。"
        p.update(start=len(start),end=len(start)+len(case["phrase"]))
    return rows, docs, other, other_docs, cases


class Triples(Fake):
    def __call__(self, prompt):
        response = super().__call__(prompt)
        record = response["choices"][0]["message"]
        body = json.loads(record["content"])
        body["statements"][0]["verdict"] = int(len(self.jobs)%3 == 1)
        record["content"] = json.dumps(body)
        return response


def calibrate(send, *inputs):
    from knowledge.evaluation import constraint_judge as module
    return module.calibrate(Judge(send, limit=18), *inputs[:2])


def test_anchor(isolated):
    """TEST-510 / SC-510 · 固定原断言、同一片内紧邻的前一完整行，禁止混入后文或跨槽。"""
    send = Triples()
    sample = controls()
    report = calibrate(send,*sample)
    assert "本节以扩展坞演示显示输出。" in send.jobs[3]["context"]
    assert "很早" not in str(send.jobs) and "不应外发" not in str(send.jobs)
    assert len(send.jobs)==18 and report["calibrated"] is True
    assert report["billing"]["calls"]==18 and report["controls"]["correct"]==18
    assert "PRIVATE_REASON" not in str(report) and "扩展坞" not in str(report)
    for k in range(6):
        group = send.jobs[k*3:k*3+3]
        assert len({r["context"] for r in group})==1
        assert len({r["statements"][0] for r in group})==3
    for i,(key,(good,bad)) in enumerate(live_calibration._CONTROLS.items()):
        assert send.jobs[3*i]["statements"][0].endswith(good)
        assert send.jobs[3*i+1]["statements"][0].endswith(bad)
        assert send.jobs[3*i+2]["statements"][0].endswith(good)
        assert report["anchors"][key]["length"]==len("本节以扩展坞演示显示输出。")
        assert report["anchors"][key]["digest"]==sha256("本节以扩展坞演示显示输出。".encode()).hexdigest()


def test_additional_conditions():
    """TEST-510 / SC-510 · 旧校准辨别不了条件错换，正确语义需额外两个条件组。"""
    send = Fake()
    result = calibrate(send,*controls())
    assert not result["calibrated"]
    assert result["controls"]["valid"]==18 and result["controls"]["correct"]==14
    assert result["controls"]["rows"][-1]["kind"]=="wrong_condition"
    assert "PRIVATE_REASON" not in str(result)


@pytest.mark.parametrize("prefix", ["请访问 https://example.invalid", "用户邮箱 demo@example.invalid",
                                   "请注意\x00这里", "A"*161, "![图片](地址)", "# 另一章节",
                                   "提问：可否接入？", "试看一行未结束的文字"])
def test_untrusted_prefix(prefix):
    """TEST-510 / SC-510 · 不外发越界、敏感或未完结的前文，不越过被拒前文继续回溯。"""
    send = Triples()
    result = calibrate(send,*controls(prefix))
    assert len(send.jobs)==18
    assert all(prefix not in job["context"] and "很早" not in job["context"] for job in send.jobs)
    assert result["anchors"]["H03"]["length"]==0


@pytest.mark.parametrize("error", ["mixed","missing","repeated","start","source","digest","private","bool"])
def test_stop_before_controls(error):
    """TEST-510 / SC-510 · 先检查整批来源与位置，最后一道有问题时也不得发送前缀。"""
    data = controls()
    rows, docs = data[:2]
    last = rows[-1]
    p = last["proof"][0]
    if error=="mixed":
        p["slot"]=1
    elif error=="missing":
        rows.pop()
    elif error=="repeated":
        rows.append(last)
    elif error=="start":
        p["start"]=-1
    elif error=="source":
        last["source_errors"]=1
    elif error=="bool":
        last["source_errors"]=False
    elif error=="digest":
        p["digest"]="0"*64
    else:
        item = live_benchmark.load_cases()[10]["items"][0]
        text=docs[item,p["cid"]][p["start"]:p["end"]]+" demo@example.invalid"
        docs[item,p["cid"]]=text
        p.update(start=0,end=len(text),digest=sha256(text.encode()).hexdigest())
    send=Triples()
    with pytest.raises(ValueError):
        calibrate(send,*data)
    assert not send.jobs


@pytest.mark.parametrize("problem", ["timeout","receipt","claim","type","finish","empty"])
def test_control_errors(problem):
    """TEST-510 / SC-510 · 不接受换题、截断或未计费结果，错误分母不动。"""
    send=Triples()
    def once(prompt):
        result=send(prompt)
        if len(send.jobs)==2:
            part=result["choices"][0]
            if problem=="timeout":
                raise TimeoutError("PRIVATE_NETWORK")
            if problem=="receipt":
                result["usage"]["total_tokens"]=False
            if problem=="claim":
                part["message"]["content"]=part["message"]["content"].replace("statement", "other")
            if problem=="type":
                part["message"]["content"]=part["message"]["content"].replace('"verdict": 0','"verdict": false')
            if problem=="finish":
                part["finish_reason"]="length"
            if problem=="empty":
                result["choices"]=[]
        return result
    result=calibrate(once,*controls())
    assert not result["calibrated"] and result["controls"]["valid"]==17
    assert len(send.jobs)==result["billing"]["calls"]==18 and "PRIVATE" not in str(result)
    assert (result["billing"]["usd"] is None)==(problem in ("timeout","receipt"))


def synthetic():
    from knowledge.evaluation import constraint_benchmark as b
    cases=b.load_cases()
    rows=[]
    docs={}
    for c,method,n in b.schedule(cases,2):
        proof=[]
        for i,cid in enumerate(c["gold"]):
            key=c["items"][i],cid
            text="这是本轮实际引文。"
            docs[key]="禁止随附的完整前文。\n"+text+"\n禁止随附的后文。"
            a=docs[key].index(text)
            proof.append(dict(cid=cid,slot=i,start=a,end=a+len(text),digest=sha256(text.encode()).hexdigest()))
        rows.append(dict(id=c["id"],method=method,repeat=n,proof=proof,failed=False,tool_error=False,
                         source_errors=0,sources=c["gold"].copy(),action="facts"))
    return rows,docs,cases


def assess(send, rows, docs, cases):
    from knowledge.evaluation import constraint_judge as module
    return module.assess(Judge(send,limit=48),rows,docs,cases)


def test_source_only():
    """TEST-510 / SC-510 · 48 个位置只发实际引文，校准上下文禁止带入新题。"""
    send=Triples()
    data=synthetic()
    result=assess(send,*data)
    assert len(result["results"])==48
    assert result["billing"]["calls"]==len(send.jobs)==48
    assert "实际引文" in str(send.jobs) and "禁止随附" not in str(send.jobs)
    assert "实际引文" not in str(result) and "PRIVATE" not in str(result)
    assert "Q09" not in {r["id"] for r in result["results"]}
    assert result["results"][0]["id"]=="Q01" and result["results"][0]["method"]=="agent"
    assert send.jobs[0]["statements"][0].endswith(data[2][0]["reference"])


@pytest.mark.parametrize("mode", ["abstain","timeout","tool","invalid","empty_proof"])
def test_unevaluable(mode):
    """TEST-510 / SC-510 · 正常空引文才是零分，执行或来源故障留空并阻断。"""
    rows,docs,cases=synthetic()
    first=rows[0]
    if mode=="invalid":
        first["proof"][0]["start"]=0
    else:
        first["proof"]=[]
        if mode!="empty_proof":
            first["sources"]=[]
        first["failed"]=mode=="timeout"
        first["tool_error"]=mode=="tool"
        first["action"]="verification_rejected"
    send=Triples()
    result=assess(send,rows,docs,cases)
    assert len(result["results"])==48 and len(send.jobs)==47
    pos=result["results"][0]
    assert pos["verdict"]==(0 if mode=="abstain" else None)
    assert (pos["issue"]=="no_evidence")== (mode=="abstain")


@pytest.mark.parametrize("fault",["swapped","case","duplicate","boolean","foreign","origin","missing"])
def test_judge_contract(fault):
    """TEST-510 / SC-510 · 不能换断言、错商品或在错误位置派发。"""
    rows,docs,cases=synthetic()
    send=Triples()
    if fault=="origin":
        rows[0]["sources"][0]="267814"
        result=assess(send,rows,docs,cases)
        assert len(send.jobs)==47 and result["results"][0]["verdict"] is None
        return
    if fault=="swapped":
        rows[0],rows[1]=rows[1],rows[0]
    elif fault=="duplicate":
        rows[-1]=rows[-2]
    elif fault=="case":
        cases[0]["reference"]="私人断言"
    elif fault=="foreign":
        cases[0]["items"][0]="另一款设备"
    elif fault=="boolean":
        rows[0]["repeat"]=True
    elif fault=="missing":
        rows.pop()
    with pytest.raises(ValueError):
        assess(send,rows,docs,cases)
    assert not send.jobs


def test_binding(tmp_path,monkeypatch):
    """TEST-510 / SC-510 · 仅将完整的固定三臂批次交给裁判。改清单、调序或替换都停止。"""
    from knowledge.evaluation import constraint_benchmark as b
    from knowledge.test import live_phase12_judge as current
    module=current
    rows,_,_=synthetic()
    def build():
        payload="".join(json.dumps(r)+"\n" for r in rows).encode()
        digest=sha256(payload).hexdigest()
        meta=dict(stage="holdout",model="deepseek-flash",cases=b.FINGERPRINT,corpus=b.CORPUS,ownership=b.OWNERS,
                  complete=True,positions=len(rows),sha256=digest)
        (tmp_path/"rows.jsonl").write_bytes(payload)
        (tmp_path/"manifest.json").write_text(json.dumps(meta),"utf8")
        return digest
    monkeypatch.setattr(module,"FROZEN",build())
    assert module.frozen(tmp_path)==rows
    rows[0],rows[-1]=rows[-1],rows[0]
    swapped=build()
    with pytest.raises(ValueError):
        module.frozen(tmp_path)
    monkeypatch.setattr(module,"FROZEN",swapped)
    with pytest.raises(ValueError):
        module.frozen(tmp_path)
    rows.pop()
    monkeypatch.setattr(module,"FROZEN",build())
    with pytest.raises(ValueError):
        module.frozen(tmp_path)
