![Hardware Design Skill · 从主板 J1 到扩展板 P1 的四针串口配对图](assets/hardware-design.svg)

[![Tests](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml) [![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-24749b)](https://www.python.org/downloads/) [![v0.4.3](https://img.shields.io/badge/version-v0.4.3-117764)](https://github.com/korilla-w/hardware-design-skill/tree/v0.4.3)

**简体中文** · [English](README.en.md)　｜　[安装](#安装) · [试跑示例](#一分钟验证) · [设计指南](GUIDE.md) · [更新记录](CHANGELOG.md)

# AI 硬件设计与 PCB 审查

用 `$hw` 把硬件问题定位到具体的引脚、走线或元件参数。交给它一批图纸、网表和手册，或直接描述设计需求。它会核对板卡与版次，列出判断依据、计算余量和需要上板验证的项目。

> `$hw` 只读检查主板 J1 和扩展板 P1。两边的 1 脚在相反方向，请按插合关系核对串口收发，列出接错的引脚和预期网络。

[技能入口](SKILL.md)供 Codex 等支持 Agent Skills 的工具加载。六个 Python 脚本也能独立运行，只用标准库。示例无需联网或安装 EDA。

## 安装

两种方式任选其一。已安装 `hw` 或使用目录链接时，先检查现有路径，避免加载两个版本。

**多个项目共用** · 在 PowerShell 中克隆到 Codex 用户技能目录。

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$HOME/.codex" }
git clone https://github.com/korilla-w/hardware-design-skill.git "$codexDir/skills/hw"
Set-Location -LiteralPath "$codexDir/skills/hw"
```

**仅当前项目使用** · 在项目根目录运行。若项目本身用 Git 管理，注意避免把嵌套仓库误提交到产品项目。

```bash
git clone https://github.com/korilla-w/hardware-design-skill.git .agents/skills/hw
cd .agents/skills/hw
```

在项目中重新打开 Codex 会话，输入 `$hw` 并说明任务。以后在技能目录运行 `git pull --ff-only` 更新。共享目录的更新会影响所有引用它的项目。

## 一分钟验证

在技能目录用 Python 3.9+ 运行下面的命令。首页图中，主板 `J1.2 TX` 对应扩展板 `P1.3 UART_RX`，`J1.3 RX` 对应 `P1.2 UART_TX`。我们在[错误样例](examples/module-swapped.csv)中交换了这两个信号。

```bash
python scripts/check_pins.py mate examples/host.csv J1 examples/module-swapped.csv P1 examples/pairs.csv
```

```text
两侧网名对照，共 4 对声明的触点，发现 2 项差异
B/P1.2 预期 'UART_TX'，实际 'UART_RX'
B/P1.3 预期 'UART_RX'，实际 'UART_TX'
```

这两处差异会让命令返回 `1`。换成[正确网表](examples/module.csv)，用同一份[触点配对表](examples/pairs.csv)复查。

```bash
python scripts/check_pins.py mate examples/host.csv J1 examples/module.csv P1 examples/pairs.csv
```

预期为 **4 对触点，0 项差异**，退出码 `0`。退出码 `2` 表示输入或执行出错。网表一致时，仍需核对实物插合方向和电气条件。

## 从需求到复测

```mermaid
flowchart LR
    A[核对板卡与版次] --> B[计算参数与余量]
    B --> C[核对原理图与 PCB]
    C --> D[回读设计并实测]
    D -- 偏差超限 --> B
```

可以从任一环节开始。只给资料时先整理清单，要求只读审查时保留原件。明确允许修改后，再按授权范围操作并回读复核。

| 想解决的问题 | 可以交给 `$hw` 的任务 | 参考 |
|---|---|---|
| 一批资料混有多个版次 | 按板卡关联原理图、BOM、网表和手册，标出冲突与缺件 | [资料接收](references/intake.md) |
| 4～20 mA 输入怎么选电阻 | 按 24 mA 校核，解释为什么示例中可用 124 Ω，而 130 Ω 超出 3.10 V 预算 | [完整采样通道](examples/current-loop.md) |
| 插上模块后 I²C 才正常 | 对比两种装配下的上拉、总线电容和上升时间 | [上拉计算](examples/i2c.md) |
| 布线转角和过孔是否合适 | 按本版工艺检查分支角度、双焊盘器件下方的过孔和回流路径 | [PCB 审查](references/pcb.md) · [检查脚本](references/tools.md#转角与分支筛查) |
| 装入机壳后插头插不到底 | 结合连接器图纸和同版 STEP 核算开孔、公差与插拔行程 | [插合](references/connectors.md) · [装配](references/enclosure.md) |

## 工具与验证范围

- **嘉立创 EDA 专业版 / EasyEDA Pro**　已连接 CLI 或 MCP 时，可按板名查询工程。写入与回读取决于当前版本支持的接口。
- **KiCad 与其他 EDA**　使用原生工具检查或导出。逐脚核对脚本读取约定的 CSV 和 JLCEDA `.enet` 2.0.0，详见[格式和命令](references/tools.md#网表与装配核对)。
- **离线测试**　运行 `python -B -m unittest discover -s tests -v`。自动测试覆盖脚本行为。实物连通、信号质量和安全合规还需独立验证。

## 项目资料与许可

把[任务单](assets/brief.md)和[复测记录](assets/feedback.md)复制到产品项目后再填写。分类索引含本机路径，网表、铜层快照和工程文件含设计数据。提交公开问题时请用虚构的最小样例复现。

本仓库尚未为原创内容指定开源许可证。[参考来源](GUIDE.md#参考来源与使用范围)及[第三方许可](THIRD_PARTY_NOTICES.md)分别适用于对应的上游内容。
