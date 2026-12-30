"""多轮手册宿主和只读归属检查共用的轻量页面转换。"""

ARGUMENTS = ("-B", "-X", "utf8", "-m", "knowledge.test.query.manual_memory_preview")


def render(html):
    # 沿用同一模板。仅服务器写入固定的预览标识和试填问题。
    marker = "<span>试填追问</span>"
    if html.count("<body>") != 1 or html.count(marker) != 1:
        raise ValueError("manual_page_mismatch")
    return (html.replace("<body>", '<body data-manual="dual">')
            .replace("设备记忆实验室", "双频手册 · 会话核验")
            .replace("先问接法，再补型号", "同一套双屏，换个刷新率")
            .replace("试着分几次告诉我你的设备。记错了，随时可以更正。",
                     "先试 D1 的 75 Hz 接法，再改成 60 Hz。每次都会重新查证四个条件。")
            .replace(marker, marker + '<button type="button" data-followup="H1 通过 D1 同时连接 '
                     'S1 和 S2，1080p 75Hz 可行吗？">D1 双频对照</button>'))
