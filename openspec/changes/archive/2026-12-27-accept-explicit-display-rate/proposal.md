## Why

PRD-001 B1 中用户会把分辨率和刷新率写成 1080p@75Hz。现有目录会把这条条件完整的请求送去澄清。输入写法不应改变可核实的设备、端口、模式或检索结果。

## What Changes

只在分辨率与刷新率都完整时接受单个 @ 或 ＠。覆盖单轮、多轮及真实重排工作台。不改变目录、记忆存储、模型输入目标、检索或回答逻辑。

## Capabilities

### New Capabilities

- `explicit-display-rate` 双屏目标的显式刷新率写法。

## Impact

修改 agent/routing.py 的共用解析与测试。保留单轮原问、现有多轮规范化方式与其他问法。
