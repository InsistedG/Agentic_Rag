"""正式入口的隔离调度。这里只处理输入、选品记忆和原始返回，不接收评分字段。"""
from hashlib import sha256
from time import perf_counter
from uuid import uuid4

from knowledge.services import qualified_review


class MemoryFault(RuntimeError):
    pass


def _owner():
    return sha256(uuid4().bytes).hexdigest()


def _state(record,expected,version):
    if (type(record) is not dict or record.get("pending") is not False
            or type(record.get("version")) is not int or record["version"]!=version
            or type(record.get("items")) is not list or record["items"]!=expected):
        raise MemoryFault("isolated_memory_mismatch")


def recall(memory,mode,items):
    """三版只取已选商品。每次从空身份开始，另查未授权身份，用完立即遗忘。"""
    if memory is None or mode not in ("store","change","forget") or not items:
        raise MemoryFault("invalid_memory_mode")
    owner,other=_owner(),_owner()
    try:
        _state(memory.read(owner),[],0)
        _state(memory.read(other),[],0)
        earlier=[next(x for x in sorted(memory.catalog) if x not in items)]
        changes={"store":[items],"change":[earlier,items],"forget":[earlier,[],items]}[mode]
        try:
            for v,new in enumerate(changes):
                _state(memory.change(owner,v,new),new,v+1)
                _state(memory.read(other),[],0)
            saved=memory.read(owner)
            _state(saved,items,len(changes))
            restored=saved["items"].copy()
        finally:
            latest=memory.read(owner)
            if latest["items"]:
                _state(memory.change(owner,latest["version"],[]),[],latest["version"]+1)
        _state(memory.read(owner),[],len(changes)+1)
        _state(memory.read(other),[],0)
        return restored,dict(mode=mode,writes=len(changes),matched=True,isolated=True,forgotten=True)
    except Exception:
        raise MemoryFault("isolated_memory_failed") from None


def _elapsed(start):
    return max(.001,round((perf_counter()-start)*1000,3))


def execute(service,arm,payload,*,memory=None,mode=""):
    if (type(arm) is not str or arm not in ("A","B","C") or type(payload) is not dict
            or payload.keys()!={"items","question"} or type(payload["items"]) is not list
            or type(payload["question"]) is not str or type(mode) is not str):
        raise ValueError("invalid_blind_input")
    items,question=payload["items"].copy(),payload["question"]
    record=None
    memory_ms=0
    if mode:
        begin=perf_counter()
        items,record=recall(memory,mode,items)
        memory_ms=_elapsed(begin)
    trace,steps=[],[]
    def observe(stage,slot,values):
        trace.append((stage,slot,list(values)))
    options=dict(observer=observe,progress=steps.append)
    output=None
    start=perf_counter()
    try:
        if arm=="C":
            output=qualified_review.query(service,items,question,**options)
        elif arm=="B":
            output=service.agent_query(items,question,scoped=True,**options)
        else:
            output=service.agent_query(items,question,**options)
        state="ok"
    except TimeoutError:
        state="timeout"
    except PermissionError:
        state="cancelled"
    except ValueError as error:
        state={"invalid_query":"invalid","plan_rejected":"plan","invalid_plan":"plan",
               "invalid_review":"review"}.get(str(error),"error")
    except Exception:
        state="error"
    return dict(state=state,ms=_elapsed(start),memory=record,memory_ms=memory_ms,
                events=trace,output=output,planned="规划商品与依赖" in steps)
