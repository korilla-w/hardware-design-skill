![Hardware Design Skill · 从主板 J1 到扩展板 P1 的四针串口配对图](assets/hardware-design.svg)

[![Tests](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml) [![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-24749b)](https://www.python.org/downloads/) [![v0.4.3](https://img.shields.io/badge/version-v0.4.3-117764)](https://github.com/korilla-w/hardware-design-skill/tree/v0.4.3)

**简体中文** · [English](README.en.md)　｜　[工作流能力](#工作流能力) · [设计实例](#从需求到复测) · [安装](#安装) · [离线试跑](#一分钟验证) · [设计指南](GUIDE.md) · [更新记录](CHANGELOG.md)

# AI 硬件设计与 PCB 审查

**`$hw` 让 Codex 等 AI 助手参与从电路设计、原理图绘制、PCB 布局布线到样板调试的全过程。**

从零设计时，给出供电、量程和约束，它会查原厂资料、比较拓扑、计算料值，给出能照着画图的逐脚连接。接手已有板时，交给它工程文件、BOM 或波形，它会沿信号路径追查问题，说明该改哪里、会影响什么、怎么复测。

| 你手上有什么 | 直接这样问 |
|---|---|
| 只有需求 | `$hw` 用 3.3 V 供电的 ADS1115 测 4～20 mA，24 mA 也要读得出来。先设计一路，给我料值、接线和测点。 |
| 已打开的嘉立创工程 | `$hw` 只读复核这块板。找出开关电源的高频回路，检查它和 ADC 输入的相对位置，把要改的地方标到网络、层和坐标。 |
| 一块异常的样板 | `$hw` 同一块主板接上扩展板才通信正常。对照两块板的 BOM 和波形，判断先测哪里，尽量只改主板。 |

## 工作流能力

可以直接从下面任一项开始。提供整批资料时，`$hw` 会先区分板卡、版本和装配方式，再把图纸、物料和测量记录对应起来。只有 PDF 或截图时，可以检查可见连接。要核实隐藏引脚、全局网络和实际铜层，还需要同版工程或导出数据。

| 任务 | 它会检查什么 | 你会拿到什么 |
|---|---|---|
| [整理工程资料](references/intake.md) | 识别目录、ZIP 和混合附件中的原理图、PCB、BOM、网表、手册与测试记录，核对图签和表头 | 按板卡和版次分组的清单，列出重复、冲突和缺件 |
| [查手册与选型](references/sources.md) | 按完整型号核对原厂手册、勘误、评估板和典型应用，比较供电、负载与封装条件 | 带页码或图号的依据，指出哪些连接可以沿用、哪些参数必须重算 |
| [设计电路](references/design.md) | 比较拓扑，核算[供电、启动、接口](references/circuit.md)和[模拟信号链](references/analog.md)的容差、功耗、带宽与幅相误差 | 逐级连接、候选料值、最坏工况余量，以及淘汰其他方案的原因 |
| [绘制与审查原理图](references/schematic.md) | 组织图页和端口，追踪反馈、保护、去耦和跨页网络，核对引脚方向、封装和实装状态 | 逐脚接线表、改版前后网表差异、需要传给 PCB 的布线约束 |
| [PCB 布局与布线](references/pcb.md#布线前联合试排) | 同时试排电源、敏感线、连接器扇出与回流，计入线宽、孔环、间距和禁区 | 最窄通道还剩多少空间，挤不下时如何调整摆件、方向或层分配 |
| [投板前复核](references/pcb.md#交付前) | 核对走线转角、分支、器件下过孔、长距离并行、回流中断、隔离、铺铜和制造层 | 标到位号、网络、层和坐标的疑点，分列原生 DRC 结果、修改建议和待验证项 |
| [板间连接](references/connectors.md)与[整机装配](references/enclosure.md) | 按插合面核对排针、金手指、端子和 Type-C，结合配对图与同版 STEP 检查极限尺寸 | 触点映射、电源地引出、开孔与限高余量、插拔干涉和试装清单 |
| [样板调试与改版](references/engineering.md) | 把计算值、仿真、实装和波形逐级对齐，找出信号第一次偏离预期的位置 | 能区分原因的测点、改动范围、受影响的功能和同条件复测方案 |

**接入 EDA 后可以直接做什么？** 嘉立创 EDA 专业版已连接 CLI 或 MCP 时，`$hw` 可以按板名读取原理图、PCB 图元、网表和 DRC 结果。获得编辑授权且当前接口支持时，可以在指定范围内画图、调整布局或布线，保存后重新读取并核对差异。只要求审查时保留原工程。KiCad 使用原生检查和导出工具，详见[工具与数据格式](references/tools.md)。

## 从需求到复测

### 设计一条能读到 24 mA 的采样通道

[这个设计练习](examples/current-loop.md)允许共地低端采样，要求在合格料值中尽量用满量程。ADS1115 设为 ±4.096 V 档，但供电最低只有 3.20 V。给输入留出 0.10 V 余量后，本例的上限是 **3.10 V**。仅看量程档位就会高估引脚能接收的电压。

![20 mA 稳态输入经过 124 Ω 分流和 RC 滤波，AIN0 理想电压为 2.480 V，预期原始码为 19840](assets/current-loop.svg)

图中只画信号路径。稳态输入 20 mA 时，R1 两端理想电压为 2.480 V。按 125 µV/LSB 换算，预期原始码为 **19840**。这是计算值，未计入器件误差和动态负载。

| 设计决定 | 推导结果 | 交给下一步的要求 |
|---|---|---|
| R1 选多大 | 按 ±0.1% 容差，24 mA 时 130 Ω 最高达 3.123 V，超出预算。124 Ω 最高约 2.979 V | 从 R1 两端分别引出取样与参考线，避免回路电流流经 ADC 参考地支线 |
| C1 为什么从 100 nF 改为 470 nF | R1 与 R2 合计 454 Ω。计入容差后，10 kHz 幅值比上限从 0.366 降至 0.083，满足不高于 0.10 的要求 | 时间常数增至原来的 4.7 倍，需复核阶跃响应和 ADC 输入建立时间 |
| 样板上先测哪里 | 4、20、24 mA 对应标称 0.496、2.480、2.976 V | 先测 R1 两端，再测 U1.4 相对 U1.3 的电压，最后对照 ADC 原始码 |

```mermaid
flowchart TD
    A[高端读数封顶] --> B{R1 两端电压符合预期吗}
    B -->|否| C[查输入电流、实装阻值与回流]
    B -->|是| D{ADC 引脚电压也正确吗}
    D -->|否| E[查滤波、负载与参考地压降]
    D -->|是| F[回读通道、量程与原始码]
```

**条件改变时会怎样？** 如果输入预算降到 2.90 V，在同一组候选中应改选 120 Ω。网表可能完全一样，但 BOM、滤波参数、固件换算系数、标定和测试期望都要复核。[查看计算命令与逐脚连接 →](examples/current-loop.md#算-r1-并保留淘汰理由)

### 布线前能否走通，布线后还要查什么

**布线前先算空间。** 假设两排焊盘之间净宽 1.20 mm，要穿过 3 根 0.20 mm 的线，线间和两侧到焊盘都要留 0.16 mm。需要的宽度是 `3 × 0.20 + 4 × 0.16 = 1.24 mm`，还差 **0.04 mm**。试排时就可以比较错开扇出和移动器件，保留原定间距。

**DRC 通过后再查信号路径。** 以两段相邻直线为例，已知起止坐标与线宽，[几何复算](references/tools.md#走线几何复算)得到 **平行 8 mm、铜边相距 0.3 mm**。判断是否需要改线，还得知道哪条是快速开关节点、哪条是敏感输入，以及它们的参考平面和回流路径。

`$hw` 会把这些条件与实际叠层对照，比较缩短并行段、调整扇出或换层的代价。改线后再查新增过孔附近的[锐角与分支](references/tools.md#转角与分支筛查)，确认回流没有被开槽或铺铜缺口切断。只有几何数据时，串扰风险仍需结合信号条件验证。

### 拔掉扩展板后 I²C 超时，先查哪里

[双板算例](examples/i2c.md)中，两块板各有 3.3 kΩ 上拉。装上模块后，同一根线的上拉并联成 1.65 kΩ。虽然总线电容从 120 pF 增至 200 pF，估算的最慢上升时间却从 **338.9 ns 降至 282.4 ns**，只有装上模块才满足 300 ns 上限。

若扩展板不能改，按 3.3 V ±5% 的供电条件复算，主板上拉可改为 **1.8 kΩ**。主板单独使用和带模块时，最慢上升时间分别约为 185 ns 与 199 ns，灌电流也在本例预算内。要确认超时原因，还需在两种装配下测 SDA、SCL 的上升时间与低电平。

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

在项目中重新打开 Codex 会话，输入 `$hw` 并说明任务。其他支持 Agent Skills 的工具可按各自的方式加载 [SKILL.md](SKILL.md)。以后在技能目录运行 `git pull --ff-only` 更新。共享目录的更新会影响所有引用它的项目。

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

<details>
<summary>展开查看 6 个离线脚本的输入与输出</summary>

只需 Python 标准库。助手负责读手册、选择工况和解释结果，脚本负责复算与筛查。脚本本身不会连接 EDA、改板或操作仪器。

| 脚本 | 输入与结果 |
|---|---|
| [intake.py](scripts/intake.py) | 由文件、目录和 ZIP 成员名生成分类索引，列出版次线索和待确认项 |
| [design_calc.py](scripts/design_calc.py) | 计算 RC 幅相、I²C 上拉、带载分压、LDO 压差与功耗，筛选采样与反馈电阻，复算两段走线的几何关系 |
| [check_pins.py](scripts/check_pins.py) | 用逐脚 CSV 或 JLCEDA `.enet` 2.0.0 比较两版网表，或按独立配对表核对板间接口 |
| [check_connector.py](scripts/check_connector.py) | 结合网表与 JSON 装配记录核对尺寸余量和供电触点引出记录 |
| [check_corners.py](scripts/check_corners.py) | 从试排文件或铜层快照筛查同网同层直线的锐角、直角折弯、非八方向线段及重叠 |
| [check_vias.py](scripts/check_vias.py) | 从引脚与过孔快照找出双矩形焊盘之间或接触焊盘的候选过孔，列出位号与净距 |

在技能目录执行 `python -B -m unittest discover -s tests -v` 运行测试。更多示例见[设计与审查指南](GUIDE.md)。

</details>

## 项目资料与许可

把[任务单](assets/brief.md)和[复测记录](assets/feedback.md)复制到产品项目后再填写。分类索引含本机路径，网表、铜层快照和工程文件含设计数据。提交公开问题时请用虚构的最小样例复现。

本仓库尚未为原创内容指定开源许可证。[参考来源](GUIDE.md#参考来源与使用范围)及[第三方许可](THIRD_PARTY_NOTICES.md)分别适用于对应的上游内容。
