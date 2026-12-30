"""按本机 FlagEmbedding 编码器的实际配置回放输入。该模块不加载模型权重。"""
from hashlib import sha256
from importlib import metadata
import json
from pathlib import Path
import re

from knowledge.services.passage_rank import Passage


PROFILE = {
    "FlagEmbedding":"1.4.0", "transformers":"4.57.6", "tokenizers":"0.22.2",
    "engine":"XLMRobertaTokenizerFast", "limit":512, "query_limit":384,
    "encoder":"26b993fd9d8b442327d6727e203f343cf4dcc3df6125d7a621a38163a00b647e",
    "vocab":"1db925fdeefe6fe1319ae179c64246d21a4cfc22f0da6e92a247bc6ac7ef8f84",
}


def _check(ok):
    if not ok:
        raise ValueError("invalid_passage_encoding")


def require_profile(actual):
    _check(type(actual) is dict and actual.keys()==PROFILE.keys()
           and all(type(actual[k]) is type(v) and v==actual[k] for k,v in PROFILE.items()))


def load_local(config):
    import dotenv
    from transformers import AutoTokenizer

    location=dotenv.dotenv_values(config,interpolate=False)["BGE_RERANKER_LARGE"]
    _check(location and Path(location).is_dir())
    tokenizer=AutoTokenizer.from_pretrained(location,local_files_only=True,trust_remote_code=False)
    raw=json.loads(tokenizer.backend_tokenizer.to_str())
    # 每次分词会改变这两个瞬时选项，实际截断由 boundary 重新核对。
    raw.pop("truncation",None)
    raw.pop("padding",None)
    vocab=json.dumps(raw,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
    encoder=metadata.distribution("FlagEmbedding").locate_file("FlagEmbedding/inference/reranker/encoder_only/base.py")
    require_profile({k:metadata.version(k) for k in ("FlagEmbedding","transformers","tokenizers")} |
                    dict(encoder=sha256(Path(encoder).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                         engine=type(tokenizer).__name__,vocab=sha256(vocab).hexdigest(),limit=512,query_limit=384))
    boundary(tokenizer,"端口","本地分词自检")
    return tokenizer


def boundary(tokenizer,query,content):
    """返回全文 token 数、实际保留数和连续可见原文的右开字符边界。"""
    _check(tokenizer.is_fast is True and tokenizer.truncation_side==tokenizer.padding_side=="right"
           and tokenizer.num_special_tokens_to_add(pair=True)==4
           and all(type(t) is str and t.strip() for t in (query,content)))
    q=tokenizer(query,add_special_tokens=False,truncation=True,max_length=384)["input_ids"]
    full=tokenizer(content,add_special_tokens=False,truncation=False,return_offsets_mapping=True)
    ids,offsets=full["input_ids"],full["offset_mapping"]
    d=tokenizer(content,add_special_tokens=False,truncation=True,max_length=512)["input_ids"]
    _check(0<len(q)<=384 and len(ids)==len(offsets)>0 and d==ids[:512])
    left=right=0
    for pair in offsets:
        _check(type(pair) in (tuple,list) and len(pair)==2 and all(type(x) is int for x in pair)
               and left<=pair[0]<=pair[1]<=len(content) and right<=pair[1])
        left,right=pair
    kept=min(len(d),508-len(q))
    prepared=tokenizer.prepare_for_model(q,d,truncation="only_second",max_length=512,padding=False)
    _check(prepared["input_ids"]==tokenizer.build_inputs_with_special_tokens(q,d[:kept])
           and len(prepared["input_ids"])==len(q)+kept+4)
    stop=offsets[kept-1][1]
    if kept<len(ids):
        # 一个字符可能对应多个 token。被截断的最后一个字符不计入完整证据。
        stop=min(stop,offsets[kept][0])
    return len(ids),kept,stop


def _lines(content):
    for match in re.finditer(r"[^\r\n]+",content):
        raw=match.group()
        text=raw.strip(" \t")
        if text:
            start=match.start()+len(raw)-len(raw.lstrip(" \t"))
            yield Passage(text,start,start+len(text))


def _measure(tokenizer,query,content,needle,*,required):
    count,kept,end=boundary(tokenizer,query,content)
    found=phrase=line=False
    for row in _lines(content):
        positions=[i for i,c in enumerate(row.text) if not c.isspace()]
        index="".join(row.text[i] for i in positions).find(needle)
        if index>=0:
            found=True
            phrase |= row.start+positions[index+len(needle)-1]<end
            line |= row.end<=end
    _check(found or not required)
    return dict(tokens=count,retained=kept,phrase=phrase,line=line)


def coverage(tokenizer,query,content,phrase,*,part=None,passage=None):
    """预标短语只用于评分。复演原片与附加输入，二者均以确切原始位置判定。"""
    _check(type(phrase) is str and phrase and phrase==phrase.strip() and phrase.isprintable()
           and (part is None)==(passage is None))
    needle="".join(phrase.split())
    result=_measure(tokenizer,query,content,needle,required=True)
    result["extra"]=None
    if passage is not None:
        _check(type(passage) is Passage and type(passage.start) is type(passage.end) is int
               and passage in _lines(content))
        result["extra"]=_measure(tokenizer,part,passage.text,needle,required=False)
    return result
