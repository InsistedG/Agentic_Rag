"""SC-587 / TEST-587 · 有界分词和可见性。合成分词器刻意使字符数不同于 token 数。"""
import pytest

from knowledge.evaluation import passage_tokens as t
from knowledge.services.passage_rank import Passage,choose


class Fake:
    is_fast=True
    truncation_side=padding_side="right"
    def __call__(self,text,*,add_special_tokens,truncation,max_length=None,return_offsets_mapping=False):
        assert add_special_tokens is False
        indexed=[(i,ord(c)) for i,c in enumerate(text) for _ in range(2 if c=="🧪" else 1)]
        if truncation: indexed=indexed[:max_length]
        result={"input_ids":[v for i,v in indexed]}
        if return_offsets_mapping: result["offset_mapping"]=[(i,i+1) for i,v in indexed]
        return result

    def num_special_tokens_to_add(self,*,pair):
        assert pair
        return 4

    def build_inputs_with_special_tokens(self,q,d):
        return [0,*q,2,2,*d,2]

    def prepare_for_model(self,q,d,*,truncation,max_length,padding):
        assert truncation=="only_second" and max_length==512 and padding is False
        return dict(input_ids=self.build_inputs_with_special_tokens(q,d[:508-len(q)]))


@pytest.mark.parametrize("query",[1,23,128,355,383,384,385,512])
@pytest.mark.parametrize("amount",[12,124,125,300,484,507,508,511,512,513,860])
def test_offset_and_token_budget(query,amount):
    """TEST-587 / SC-587 · 截断必须扣除真实问题与特殊符号，查询本身也受限。"""
    trace=t.boundary(Fake(),"问"*query,"文"*amount)
    kept=min(amount,508-min(query,384))
    assert trace==(amount,kept,kept)


@pytest.mark.parametrize("first",[8,40,119,120,121,122,250])
def test_uses_offset_mapping_and_no_partial_character(first):
    n=2*first+18
    kept=min(n,241)
    stop=first+kept-2*first if kept>=first*2 else kept//2
    assert t.boundary(Fake(),"问"*267,"🧪"*first+"界"*18)==(n,kept,stop)


@pytest.mark.parametrize("offset",[350,400,452,453,454,455,456,457,458,480,830])
def test_line_and_phrase_separate_with_short_passage(offset):
    line="信号 HDMI 接口禁止外接。"
    content="前"*(offset-1)+"\n"+line
    q="问"*41
    part="HDMI 接口可以外接吗？"
    picked=choose(part,content)
    needle="HDMI接口禁止"
    val=t.coverage(Fake(),q,content,needle,part=part,passage=picked)
    assert val["tokens"]==len(content) and val["retained"]==min(len(content),467)
    assert val["phrase"]==(content.index("禁止")+2<=467)
    assert val["line"]==(len(content)<=467)
    assert val["extra"]==dict(tokens=len(line),retained=len(line),phrase=True,line=True)
    assert not any(s in str(val) for s in [line,part,needle,content])


@pytest.mark.parametrize("part_len", [30,60,80])
def test_supplement_may_also_truncate(part_len):
    part="询"*part_len
    line="🧪"*300+"开机时禁止外接。"
    chosen=Passage(line,0,len(line))
    val=t.coverage(Fake(),"输入",line,"开机时禁止",part=part,passage=chosen)
    assert not val["phrase"] and not val["line"]
    assert val["extra"]==dict(tokens=608,retained=508-part_len,phrase=False,line=False)


def test_different_sentence_cannot_be_counted():
    front="HDMI 支持连接显示器。"
    text=front+"\n"+"前"*610+"\nHDMI 不支持音频输出。"
    part="HDMI 支持连接显示器吗？"
    value=t.coverage(Fake(),"问",text,"不支持音频输出",part=part,passage=choose(part,text))
    assert not value["phrase"] and not value["line"] and not value["extra"]["phrase"]
    assert not value["extra"]["line"]


def test_duplicate_anchor_must_have_one_complete_occurrence():
    line="不能直接更改内部端口。"
    content=line+"\n"+"前"*650+"\n"+line
    selected=Passage(line,len(content)-len(line),len(content))
    value=t.coverage(Fake(),"问",content,"直接更改内部",passage=selected,part="内部端口怎么修改？")
    assert value["phrase"] and value["line"] and value["extra"]["phrase"] and value["extra"]["line"]
    assert t.coverage(Fake(),"问",content,"直接更改内部")["extra"] is None


@pytest.mark.parametrize("fault",["start","end","bool","suffix","forged","missing","split","empty","part","anchor"])
def test_no_cross_line_or_fake_occurrence(fault):
    line="不能直接更改内部端口。"
    text=line+"\n外接电源禁止拆卸。"
    passage=Passage(line,0,len(line))
    phrase="直接更改内部"
    part="如何设置内部端口？"
    if fault=="start":passage=Passage(line,1,len(line))
    if fault=="end":passage=Passage(line,0,len(line)+1)
    if fault=="bool":passage=Passage(line,False,len(line))
    if fault=="suffix":passage=Passage(line[1:],1,len(line))
    if fault=="forged":passage=Passage("替换后的原句",0,len(line))
    if fault=="missing":phrase="没有此短语"
    if fault=="split":phrase="端口。外接电源"
    if fault=="empty":phrase=""
    if fault=="part":part=None
    if fault=="anchor":phrase="  直接更改内部"
    with pytest.raises(ValueError):
        t.coverage(Fake(),"测试问",text,phrase,passage=passage,part=part)


@pytest.mark.parametrize("fault",["slow","left","offsets","negative","outside","order","pair","padding","bool","tail"])
def test_reject_unsupported_encoder(fault):
    class Broken(Fake):
        def __call__(self,text,**kw):
            result=super().__call__(text,**kw)
            if "offset_mapping" in result:
                offsets=result["offset_mapping"]
                if fault=="offsets": offsets.pop()
                if fault=="negative": offsets[0]=(-1,0)
                if fault=="outside": offsets[-1]=(1,len(text)+1)
                if fault=="order": offsets.reverse()
                if fault=="bool": offsets[0]=(False,True)
            if fault=="tail" and kw.get("max_length")==512:
                result["input_ids"][-1]=0
            return result
        def prepare_for_model(self,*a,**kw):
            result=super().prepare_for_model(*a,**kw)
            if fault=="pair": result["input_ids"][4]=100
            return result
    broken=Broken()
    if fault=="slow":broken.is_fast=False
    if fault=="left":broken.truncation_side="left"
    if fault=="padding":broken.padding_side="left"
    with pytest.raises(ValueError):t.boundary(broken,"问","测试"*530)


@pytest.mark.parametrize("key",["FlagEmbedding","transformers","tokenizers","encoder","vocab","engine","limit","query_limit"])
def test_runtime_profile_must_be_pinned(key):
    changed=dict(t.PROFILE)
    changed[key]=True if type(changed[key]) is int else "changed"
    with pytest.raises(ValueError):
        t.require_profile(changed)
    t.require_profile(t.PROFILE.copy())
