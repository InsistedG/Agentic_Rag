"""从目录页生成独立的合成会话页。归属检查也能调用，无需加载图和客户端。"""


def render(source):
    guide = """<div class="cases">
<p><b>D1 / D2</b>查看两轮补查，再切换刷新率。</p>
<p><b>D6</b>对照手册中适用于所有模式的限制。</p>
<p><b>D7 / D8</b>辅助检索分别模拟超时和空结果。比较下方的当前设备。</p>
</div>"""
    style = """
.cases{color:#425776;font-size:13px;line-height:1.55;margin-top:12px}
.cases p{display:grid;grid-template-columns:64px 1fr;gap:8px;margin:4px 0}
.cases b{color:#254b82;font-weight:650;font-variant-numeric:tabular-nums}
#docks button{padding-inline:4px;min-width:0;min-height:44px}
@media(max-width:375px){#docks{grid-auto-flow:row;grid-template-columns:repeat(3,1fr)}}
"""
    changes = (
        ("<title>双屏兼容性核验", "<title>双屏会话实验室"),
        ("<h1>双屏兼容性核验</h1>", "<h1>双屏会话实验室</h1>"),
        ("一台主机接两台显示器，逐项核对主机、扩展坞和屏幕的手册依据。",
         "选择扩展坞和刷新率，查看补查找到了哪些原片，以及这套接法能否继续追问。"),
        ("7 种型号　/　35 个手册片段", "5 款扩展坞　/　2 档刷新率"),
        ("</style>", style + "</style>"),
        ('<div class="group"><span class="legend">目标刷新率',
         guide + '<div class="group"><span class="legend">目标刷新率'),
        ("const docks=['D1','D2','D3','D5']", "const docks=['D1','D2','D6','D7','D8']"),
        ("(hit.channel==='embedding'?'向量检索':hit.channel)",
         "({embedding:'向量检索',hyde:'HyDE 检索',kg:'图谱回查'}[hit.channel]||hit.channel)"),
    )
    for original, replacement in changes:
        if source.count(original) != 1:
            raise ValueError("invalid_b1_lab_template")
        source = source.replace(original, replacement)
    return source
