"""仅在明确授权的隔离批次创建资源。业务检索仍使用原生 Milvus 和只读图查询。"""
from contextlib import contextmanager
from dataclasses import dataclass,field
from itertools import pairwise
import math
import os
import re
from uuid import uuid4

from . import blind_corpus as corpus
from .bge_reliability import _json,_local,_require


@dataclass(frozen=True)
class Space:
    run: str
    owner: str=field(default_factory=lambda:"shopkeeper23-"+uuid4().hex)

    def __post_init__(self):
        _require(type(self.run) is str and re.fullmatch("p23_[0-9a-f]{24}",self.run)
                 and type(self.owner) is str and re.fullmatch("shopkeeper23-[0-9a-f]{32}",self.owner))

    @property
    def chunks(self):
        return self.run+"_chunks"

    @property
    def entities(self):
        return self.run+"_entities"


def space():
    return Space("p23_"+uuid4().hex[:24])


def material(rows):
    """只用原文的标题或术语。边只表示共现，不能作为产品结论。"""
    _require(rows and len(rows)==len({r["chunk_id"] for r in rows}))
    chunks,mentions,names,edges=[],[],set(),set()
    for row in rows:
        cid=row["chunk_id"]
        item=row["item_name"]
        _require(re.fullmatch(r"[0-9]{18}",cid))
        chunks.append(dict(chunk_id=int(cid),item_name=item,title=row["title"],content=row["content"]))
        terms=corpus.terms(row["content"])
        for term in terms:
            names.add((item,term))
            mentions.append(dict(item_name=item,name=term,cid=cid))
        edges.update((item,a,b) for a,b in pairwise(terms))
    entities=[dict(pk=i,item_name=item,entity_name=name) for i,(item,name) in enumerate(sorted(names),1)]
    return dict(chunks=chunks,entities=entities,mentions=mentions,
                edges=[dict(item_name=item,left=a,right=b) for item,a,b in sorted(edges)])


def scoped(s,statement):
    """只映射程序内的四种参数化读查询。所有运行时值仍走参数传递。"""
    _require(type(s) is Space and type(statement) is str and "$limit" in statement
             and re.match(r"\s*(MATCH|UNWIND)\b",statement)
             and " RETURN " in " "+" ".join(statement.split())+" "
             and not re.search(r";|[\\\x60]|//|/\*|\b(CREATE|DELETE|SET|MERGE|REMOVE|DROP|LOAD|ALTER|USE|FOREACH)\b",
                               statement,re.I))
    _require(not re.search(r"\bCALL\b(?!\s*\(seed\)\s*\{)",statement,re.I))
    nodes=re.findall(r"\(\s*\w+\s*:(\w+)",statement)
    _require(nodes and set(nodes)<={"Entity","Chunk"})
    return statement.replace(":Entity",":"+s.entities).replace(":Chunk",":"+s.chunks)


class BoundSession:
    def __init__(self,session,scope):
        self.session,self.scope=session,scope

    def run(self,statement,**kwargs):
        return self.session.run(scoped(self.scope,statement),**kwargs)

    def execute_read(self,fn,*args):
        return self.session.execute_read(lambda tx:fn(BoundSession(tx,self.scope),*args))


class Graph:
    def __init__(self,driver,database):
        self.driver,self.database=driver,database

    @contextmanager
    def reader(self,s):
        from neo4j import READ_ACCESS
        with self.driver.session(database=self.database,default_access_mode=READ_ACCESS) as session:
            yield BoundSession(session,s)

    def confirm(self,s,keys):
        from neo4j import Query,READ_ACCESS
        with self.driver.session(database=self.database,default_access_mode=READ_ACCESS) as session:
            result=session.run(Query("UNWIND $rows AS row MATCH (c:"+s.chunks+
                " {id:row.id,item_name:row.item,owner:$owner}) RETURN c.item_name AS item,c.id AS id",timeout=4),
                owner=s.owner,rows=[dict(id=cid,item=item) for item,cid in keys])
            return {(v["item"],v["id"]) for v in result}

    def empty(self,s):
        with self.driver.session(database=self.database) as session:
            return all(session.run("MATCH (n:"+k+") RETURN count(n) AS n").single()["n"]==0
                       for k in (s.entities,s.chunks))

    def load(self,s,plan):
        e,c=s.entities,s.chunks
        with self.driver.session(database=self.database) as session,session.begin_transaction(timeout=100) as tx:
            for label in (e,c):
                _require(tx.run("MATCH (n:"+label+") RETURN count(n) AS n").single()["n"]==0)
            queries={
                "chunks":"CREATE (:"+c+" {owner:$owner,item_name:r.item_name,id:toString(r.chunk_id)})",
                "entities":"CREATE (:"+e+" {owner:$owner,item_name:r.item_name,name:r.entity_name})",
                "mentions":"MATCH (a:"+e+" {owner:$owner,item_name:r.item_name,name:r.name}),"
                           "(b:"+c+" {owner:$owner,id:r.cid,item_name:r.item_name}) "
                           "CREATE (a)-[:MENTIONED_IN {owner:$owner}]->(b)",
                "edges":"MATCH (a:"+e+" {owner:$owner,item_name:r.item_name,name:r.left}),"
                        "(b:"+e+" {owner:$owner,item_name:r.item_name,name:r.right}) "
                        "CREATE (a)-[:CO_OCCURS {owner:$owner}]->(b)"}
            for k,query in queries.items():
                result=tx.run("UNWIND $rows AS r "+query+" RETURN count(*) AS total",
                              rows=plan[k],owner=s.owner).single()
                _require(result["total"]==len(plan[k]))
            tx.commit()

    def verify(self,s,plan):
        e,c=s.entities,s.chunks
        # 每种关系逐一回读，禁止只核对条数。
        checks={
            "chunks":("MATCH (v:"+c+" {owner:$owner}) RETURN v.item_name AS item_name,toInteger(v.id) AS chunk_id",
                      [dict(item_name=v["item_name"],chunk_id=v["chunk_id"]) for v in plan["chunks"]]),
            "entities":("MATCH (v:"+e+" {owner:$owner}) RETURN v.item_name AS item_name,v.name AS entity_name",
                         [dict(item_name=v["item_name"],entity_name=v["entity_name"]) for v in plan["entities"]]),
            "mentions":("MATCH (a:"+e+" {owner:$owner})-[:MENTIONED_IN {owner:$owner}]->(b:"+c+" {owner:$owner}) "
                        "WHERE a.item_name=b.item_name RETURN a.item_name AS item_name,a.name AS name,b.id AS cid",
                        plan["mentions"]),
            "edges":("MATCH (a:"+e+" {owner:$owner})-[:CO_OCCURS {owner:$owner}]->(b:"+e+" {owner:$owner}) "
                     "WHERE a.item_name=b.item_name RETURN a.item_name AS item_name,a.name AS left,b.name AS right",
                     plan["edges"])}
        with self.driver.session(database=self.database) as session:
            for query,values in checks.values():
                observed=session.run(query,owner=s.owner).data()
                if sorted(map(_json,observed))!=sorted(map(_json,values)):
                    return False
            return self._owned(session,s)

    def _owned(self,tx,s):
        labels=[s.entities,s.chunks]
        for label in labels:
            invalid=tx.run("MATCH (n:"+label+") OPTIONAL MATCH (n)-[r]-(m) "
                           "WITH n,r,m WHERE coalesce(n.owner,'')<>$owner OR size(labels(n))<>1 OR "
                           "(r IS NOT NULL AND (coalesce(r.owner,'')<>$owner OR coalesce(m.owner,'')<>$owner "
                           "OR NOT any(k IN labels(m) WHERE k IN $labels) OR NOT type(r) IN ['CO_OCCURS','MENTIONED_IN'])) "
                           "RETURN count(*) AS n",owner=s.owner,labels=labels).single()
            if invalid["n"]!=0:
                return False
        return True

    def remove(self,s):
        # 不使用 DETACH DELETE。出现跨批边或未知节点时整笔回滚。
        with self.driver.session(database=self.database) as session,session.begin_transaction(timeout=60) as tx:
            _require(self._owned(tx,s))
            for rel,label in (("MENTIONED_IN",s.chunks),("CO_OCCURS",s.entities)):
                tx.run("MATCH (a:"+s.entities+" {owner:$owner})-[r:"+rel+" {owner:$owner}]->(b:"+label+
                       " {owner:$owner}) DELETE r",owner=s.owner).consume()
            for k in (s.entities,s.chunks):
                tx.run("MATCH (n:"+k+" {owner:$owner}) DELETE n",owner=s.owner).consume()
            tx.commit()
        _require(self.empty(s))


def vectors(result,n):
    _require(type(result) is dict and all(type(result.get(k)) is list and len(result[k])==n for k in ("dense","sparse")))
    for d,v in zip(result["dense"],result["sparse"],strict=True):
        _require(type(d) is list and len(d)==1024 and any(d) and type(v) is dict and v
                 and all(type(i) is int and 0<=i<2**32-1 for i in v)
                 and all(type(t) in (int,float) and -1e20<t<1e20 and math.isfinite(t) for t in (*d,*v.values())))
    return result


def _create(db,s,role):
    from pymilvus import DataType
    chunks=role=="chunks"
    schema=db.create_schema(auto_id=False,enable_dynamic_field=False,description=s.owner)
    schema.add_field("chunk_id" if chunks else "pk",DataType.INT64,is_primary=True)
    for key in (("item_name","title","content") if chunks else ("item_name","entity_name")):
        schema.add_field(key,DataType.VARCHAR,max_length=4096)
    schema.add_field("dense_vector",DataType.FLOAT_VECTOR,dim=1024)
    schema.add_field("sparse_vector",DataType.SPARSE_FLOAT_VECTOR)
    indexes=db.prepare_index_params()
    if chunks:
        indexes.add_index(field_name="dense_vector",index_type="AUTOINDEX",metric_type="IP")
    else:
        indexes.add_index(field_name="dense_vector",index_type="IVF_FLAT",metric_type="COSINE",params={"nlist":32})
    indexes.add_index(field_name="sparse_vector",index_type="SPARSE_INVERTED_INDEX",metric_type="IP")
    db.create_collection(collection_name=getattr(s,role),schema=schema,index_params=indexes,
                         consistency_level="Strong",timeout=80)


def _fill(db,s,role,records,encode):
    name=getattr(s,role)
    key="content" if role=="chunks" else "entity_name"
    for pos in range(0,len(records),16):
        part=records[pos:pos+16]
        v=vectors(encode([p[key] for p in part]),len(part))
        data=[dict(p,dense_vector=d,sparse_vector=r) for p,d,r in zip(part,v["dense"],v["sparse"],strict=True)]
        res=db.insert(collection_name=name,data=data,timeout=30)
        _require(res["insert_count"]==len(data))
    db.flush(collection_name=name,timeout=60)


def _confirm_vectors(db,s,plan):
    for role in ("chunks","entities"):
        records=plan[role]
        result=db.query(collection_name=getattr(s,role),filter="",output_fields=list(records[0]),
                        limit=len(records)+1,timeout=20)
        if sorted(_json(dict(r)) for r in result)!=sorted(map(_json,records)):
            return False
    return True


class Index:
    """独占本地登记表。不接受调用方指定的业务库名。"""
    def __init__(self,db,graph,scope,ticket):
        _require(type(scope) is Space)
        self.db,self.graph,self.s,self.ticket=db,graph,scope,ticket
        self.ids={}
        self.touched=[]
        self.graph_attempt=False

    def _pin(self,role):
        name=getattr(self.s,role)
        meta=self.db.describe_collection(collection_name=name,timeout=8)
        key=meta["collection_id"]
        _require(type(key) is int and key>0 and meta["collection_name"]==name
                 and meta["description"]==self.s.owner and not meta.get("aliases")
                 and self.ids.get(role,key)==key)
        self.ids[role]=key

    def _log(self,stage):
        self.journal.write(_json(dict(run=self.s.run,owner=self.s.owner,stage=stage,ids=self.ids)))
        self.journal.flush()
        os.fsync(self.journal.fileno())

    def verify(self,plan):
        for role in ("chunks","entities"):
            self._pin(role)
        _require(_confirm_vectors(self.db,self.s,plan) and self.graph.verify(self.s,plan))
        return True

    def cleanup(self):
        errors=[]
        if self.graph_attempt:
            try:self.graph.remove(self.s)
            except Exception:errors.append("graph")
        for role in reversed(self.touched):
            name=getattr(self.s,role)
            try:
                if self.db.has_collection(collection_name=name,timeout=10):
                    self._pin(role)
                    self.db.drop_collection(collection_name=name,timeout=60)
                    _require(not self.db.has_collection(collection_name=name,timeout=10))
            except Exception:
                errors.append(role)
        self._log("attention" if errors else "clean")
        if errors:
            raise RuntimeError("unconfirmed_cleanup_"+"_".join(errors))

    @contextmanager
    def use(self,rows,encode):
        plan=material(rows)
        roles=("chunks","entities")
        with _local(self.ticket).open("xb") as self.journal:
            _require(self.graph.empty(self.s) and not self.touched and not self.graph_attempt)
            for role in roles:
                _require(not self.db.has_collection(collection_name=getattr(self.s,role),timeout=10))
            self._log("reserved")
            try:
                for role in roles:
                    self.touched.append(role)
                    _create(self.db,self.s,role)
                    self._pin(role)
                    self._log(role)
                self.graph_attempt=True
                self._log("graph")
                self.graph.load(self.s,plan)
                for role in roles:
                    _fill(self.db,self.s,role,plan[role],encode)
                self.verify(plan)
                self._log("ready")
                yield plan
            finally:
                self.cleanup()
