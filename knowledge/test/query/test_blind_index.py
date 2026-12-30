"""SC-600 / TEST-600 · 批次边界、数据所有权、图层读写及撤回故障。"""
from copy import deepcopy
from types import SimpleNamespace
import re

import pytest

from knowledge.evaluation import blind_index as x,blind_corpus as corpus


def docs():
    return [*corpus.segment("DJ01","独立设备 1",3,"蓝牙配对\n开启蓝牙配对后按下拍摄按键。\n充电操作\n可通过电源充电。"),
            *corpus.segment("DJ02","独立设备 2",6,"蓝牙配对\n发射器开启后可以进行配对。\n录音模式\n长按可开启独立录音。")]


@pytest.mark.parametrize("bad",["","old","a"*32,"p23_default","p23_"+"b"*24+"a","p23_"+"x"*24,"p23_"+"a"*23,
                                "../index","p23_"+"a"*22+"--","kb_chunks_v2",None,1,False,[],{}])
def test_only_owned_random_names(bad):
    with pytest.raises(ValueError):x.Space(bad)


def test_scoped_read_never_uses_business_labels():
    """TEST-600 / SC-600 · 真实 KG 形状必须转换为批次专属的图名，不能外溢到旧集合。"""
    spaces=[x.space() for _ in range(64)]
    assert len({s.run for s in spaces})==64
    s=spaces[0]
    assert re.fullmatch("p23_[a-f0-9]{24}",s.run)
    assert s.chunks!=s.entities and s.chunks.startswith(s.run) and s.entities.startswith(s.run)
    text="MATCH (e:Entity {name:n.name})-[:MENTIONED_IN]->(c:Chunk) RETURN c.id AS chunk_id LIMIT $limit"
    result=x.scoped(s,text)
    assert ":Entity" not in result and ":Chunk" not in result and result.count(s.run)==2
    assert x.scoped(s,"MATCH (seed:Entity)-[r]->(nbr:Entity) RETURN nbr.name LIMIT $limit").count(s.run)==2


@pytest.mark.parametrize("statement",["MATCH (n) RETURN n","MATCH (e:Entity) DELETE e",
                                      "RETURN 1","MATCH (e:Entity) SET e.x = 2 RETURN e",
                                      "MATCH (n:Other) RETURN n LIMIT $limit","CREATE (n:Chunk)","",
                                      "MATCH (e:Entity) RETURN e; MATCH (n) RETURN n",
                                      "MATCH (e:Entity) MERGE (n:User) RETURN n LIMIT $limit"])
def test_no_unscoped_statement(statement):
    with pytest.raises(ValueError):x.scoped(x.space(),statement)


def test_records_share_provenance():
    rows=docs()
    copy=deepcopy(rows)
    plan=x.material(rows)
    assert rows==copy and x.material(rows)==plan
    assert len(plan["chunks"])==2 and len(plan["entities"])>=2 and plan["mentions"]
    assert len({v["pk"] for v in plan["entities"]})==len(plan["entities"])
    for row in rows:
        assert any(str(c["chunk_id"])==row["chunk_id"] and c["content"]==row["content"]
                   and c["item_name"]==row["item_name"] for c in plan["chunks"])
        assert all(t["name"] in row["content"] and t["item_name"]==row["item_name"] for t in plan["mentions"]
                   if t["cid"]==row["chunk_id"])
    assert all(p["left"]!=p["right"] and p["item_name"] in {r["item_name"] for r in rows} for p in plan["edges"])


class DB:
    def __init__(self):
        self.state={"users":dict(collection_name="users",description="business",collection_id=5)}
        self.dropped=[]
    def has_collection(self,collection_name,**kw):return collection_name in self.state
    def describe_collection(self,collection_name,**kw):return self.state[collection_name]
    def drop_collection(self,collection_name,**kw):
        self.dropped.append(collection_name)
        del self.state[collection_name]


class Graph:
    def __init__(self):self.state=False;self.created=self.cleaned=0
    def empty(self,s):return not self.state
    def load(self,s,plan):self.state=True;self.created+=1
    def remove(self,s):
        if self.state:
            self.cleaned+=1
            self.state=False
    def verify(self,s,plan):return self.state


def make_lab(tmp_path,monkeypatch):
    db,graph,s=DB(),Graph(),x.space()
    def create(client,space,role):
        name=getattr(space,role)
        assert name not in db.state
        db.state[name]=dict(collection_name=name,collection_id=len(db.state)+40,description=space.owner)
    monkeypatch.setattr(x,"_create",create)
    monkeypatch.setattr(x,"_fill",lambda *a:None)
    monkeypatch.setattr(x,"_confirm_vectors",lambda *args:True)
    return x.Index(db,graph,s,tmp_path.resolve()/"ticket.json"),db,graph,s


@pytest.mark.parametrize("point",["first","second","graph","fill","check","body","ok"])
def test_owned_cleanup_on_partial_creation(tmp_path,monkeypatch,point):
    index,db,graph,s=make_lab(tmp_path,monkeypatch)
    original=x._create
    def create(db,space,role):
        original(db,space,role)
        if (point,role) in (("first","chunks"),("second","entities")):raise RuntimeError("reply lost")
    monkeypatch.setattr(x,"_create",create)
    if point=="check":monkeypatch.setattr(x,"_confirm_vectors",lambda *args:False)
    if point=="graph":
        def error(*a):graph.state=True;raise RuntimeError
        monkeypatch.setattr(graph,"load",error)
    if point=="fill":monkeypatch.setattr(x,"_fill",lambda *a:(_ for _ in ()).throw(RuntimeError()))
    try:
        with index.use(docs(),None):
            if point=="body":raise RuntimeError
            assert point=="ok"
            assert set(db.state)=={"users",s.entities,s.chunks}
    except (ValueError,RuntimeError):
        assert point!="ok"
    else:assert point=="ok"
    assert set(db.state)=={"users"} and not graph.state
    assert set(db.dropped)<=set((s.chunks,s.entities))
    assert len(db.dropped)==(1 if point=="first" else 2)


@pytest.mark.parametrize("occupied",["chunks","entities","graph","file"])
def test_collision_is_never_cleaned(tmp_path,monkeypatch,occupied):
    index,db,graph,s=make_lab(tmp_path,monkeypatch)
    if occupied=="graph":graph.state=True
    elif occupied=="file":(tmp_path/"ticket.json").write_text("old")
    else:db.state[getattr(s,occupied)]=deepcopy(db.state["users"])
    prior=deepcopy(db.state)
    with pytest.raises((ValueError,FileExistsError)):
        with index.use(docs(),None):pytest.fail("collision")
    assert db.state==prior and not db.dropped and not graph.cleaned and not graph.created


@pytest.mark.parametrize("field,wrong",[("description","other"),("collection_id",True),("collection_id",999),
                                         ("collection_name","users")])
@pytest.mark.parametrize("role",["chunks","entities"])
def test_stale_receipt_never_drops_replacement(tmp_path,monkeypatch,field,wrong,role):
    index,db,graph,s=make_lab(tmp_path,monkeypatch)
    name=getattr(s,role)
    with pytest.raises((ValueError,RuntimeError)):
        with index.use(docs(),None):db.state[name][field]=wrong
    assert "users" in db.state and name in db.state and name not in db.dropped
    assert not graph.state


@pytest.mark.parametrize("fault",["short","nan","sparse","small","type","empty","negative","zero","mismatch"])
def test_embedding_verification(fault):
    out=dict(dense=[[.125]*1024],sparse=[{3:.5}])
    if fault=="short":out["dense"][0].pop()
    if fault=="nan":out["dense"][0][0]=float("nan")
    if fault=="sparse":out["sparse"]=[{}]
    if fault=="small":out["sparse"]=[]
    if fault=="type":out["sparse"]=[{True:.1}]
    if fault=="empty":out["dense"]=[]
    if fault=="negative":out["sparse"]=[{-1:.1}]
    if fault=="zero":out["dense"]=[[0]*1024]
    if fault=="mismatch":out["dense"]*=2
    with pytest.raises(ValueError):x.vectors(out,1)


def test_kg_session_adapts_transaction_and_direct_reads():
    calls=[]
    class Driver:
        def run(self,statement,**kw):calls.append((statement,kw));return "value"
        def execute_read(self,fn,*args):return fn(self,*args)
    s=x.space()
    bound=x.BoundSession(Driver(),s)
    query="MATCH (n:Entity) WHERE n.name=$name RETURN n.name LIMIT $limit"
    for result in [bound.run(query,limit=1,name="云台"),
                   bound.execute_read(lambda tx,n:tx.run(query,limit=1,name=n),"云台")]:
        assert result=="value"
    assert len(calls)==2 and all(s.run in t and ":Entity" not in t and p["name"]=="云台" for t,p in calls)
