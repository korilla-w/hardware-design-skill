# Hardware Design Skill · AI 硬件设计与 PCB 审查

**v0.4.3** · [技能入口](SKILL.md) · [设计与审查指南](#设计与审查指南) · [离线验证](#一分钟验证) · [第三方说明](THIRD_PARTY_NOTICES.md)

把原理图、PCB、BOM、网表和手册交给 `$hw`，说明这次要解决的问题。它会先核对板卡和版次，再沿电路逐项检查，给出计算依据、可定位到引脚或走线的发现，以及还需要实测的项目。

> `$hw` 只读核对主板 J1 和扩展板 P1 的串口连接。按插合方向逐脚比较，指出哪一端接错了，列出还需要确认的条件。

也可以从需求开始。试试[为 4～20 mA 输入选采样电阻](examples/current-loop.md)，或[为两种装配方式计算 I²C 上拉](examples/i2c.md)。仓库提供设计方法、记录模板、虚构网表和可离线运行的 Python 工具。实际产品资料保留在各自的工程中。

## 安装与更新

在 Codex 中任选一种安装方式。下面的命令适用于 PowerShell，需安装 Git 并拥有仓库读取权限。目标目录已有 `hw` 或目录链接时，先核对其来源，避免重复安装。

**多个项目共用**　将仓库克隆到用户技能目录。下面使用默认的 Codex 主目录，自定义了 `CODEX_HOME` 时使用相应路径。

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$HOME/.codex" }
git clone https://github.com/korilla-w/hardware-design-skill.git "$codexDir/skills/hw"
```

**仅当前项目使用**　在项目根目录运行以下命令。若项目本身使用 Git，可将这个本地克隆加入项目的本地排除列表，避免误提交嵌套仓库。

```powershell
git clone https://github.com/korilla-w/hardware-design-skill.git .agents/skills/hw
```

**验证与更新**　确认 `hw/SKILL.md` 在技能目录下，重新打开 Codex 会话并调用 `$hw`。使用其他支持 Agent Skills 的工具时，按该工具的规则加载 [SKILL.md](SKILL.md)。在克隆的技能目录运行 `git pull --ff-only` 更新。多个项目共用同一份技能时，更新会影响所有引用它的项目。

**项目资料分开存放**　从项目内读取该版板卡的接口定义、板厂工艺和验收要求。将[任务单](assets/brief.md)或[反馈记录](assets/feedback.md)复制到项目后再填写。分类索引包含本机路径，网表和铜层快照包含设计数据，请将它们留在产品目录。调用脚本时，示例命令以技能根目录为基准，外部输入和输出建议用绝对路径。

## 设计与审查指南

| 要解决的问题 | 入口 |
|---|---|
| 混合附件、工程目录和压缩包怎么直接交给 AI | [资料分类、复核与后续处理](references/intake.md) |
| 只有需求，如何开始画电路、计算参数并比较方案 | [从需求推导电路](references/design.md) · [完整采样通道](examples/current-loop.md) |
| 去哪里查手册、应用图和推荐布局，缺资料时还能做什么 | [查手册与参考电路](references/sources.md) |
| 计算、仿真或样板超限，如何找原因、调值和复验 | [偏差分析与复验](references/engineering.md) · [任务单](assets/brief.md) · [反馈记录](assets/feedback.md) |
| 如何选器件、设计供电和启动逻辑、核对接口 | [架构、选型与接口](references/circuit.md) · [模拟信号链与误差预算](references/analog.md) |
| 原理图默认怎么画，怎么把关键约束带到 PCB | [短线接端口与原理图交接](references/schematic.md) · [任务单](assets/brief.md) |
| 排针排母和金手指能否配对，电源地怎么引出 | [插合、堆叠与扇出](references/connectors.md) |
| 弯插端子、Type-C 应伸出板边多少，怎样检查能否插到底 | [板边外置接口](references/connectors.md#板边外置接口) |
| 布局默认可编辑，怎样排查嘉立创器件选不中或拖不动 | [布局交接](references/pcb.md#交付前) · [选择与解锁](references/tools.md#选择与解锁布局对象) |
| 器件看起来挤在一起，如何核对本体、焊盘和丝印间距 | [密集器件与丝印](references/pcb.md#密集器件与丝印) |
| 怎样摆件、布线和检查回流、隔离及制造文件 | [PCB 设计](references/pcb.md) · [工程复核](references/engineering.md) |
| 每段都沿 45° 网格，为什么过孔处仍有尖角 | [转角与分支](references/pcb.md#转角与分支) · [试排和回读筛查](references/tools.md#转角与分支筛查) |
| 信号线能否靠近电源线，上下层走线何时适合正交 | [并行走线与层间串扰](references/pcb.md#并行走线与层间串扰) · [走线几何复算](references/tools.md#走线几何复算) |
| 如何用实装板 STEP 设计外壳、核对插拔空间和 3D 打印试装 | [外壳与装配](references/enclosure.md) |
| 怎样调用嘉立创、复算参数和核对网表 | [工具与命令示例](references/tools.md) |

## 怎么用

嘉立创 EDA 专业版已打开工程时，可以指定板名，通过已连接的 CLI 或 MCP 只读核对工程和板卡。使用 KiCad 时，按[工具说明](references/tools.md#kicad-和其他-eda)调用原生检查或导出所需数据。只做资料审查和示例计算时无需安装 EDA。

> `$hw` 把这批资料按板卡和版本分组，再找出电源反馈电阻对应的手册和实测记录。保留原件。

原理图默认用短线就近接输入、输出和双向端口。连接器两侧的端口分列对齐，多通道上下排列，反馈和保护回路直接画线。需要切换时，在请求里加上「沿用原图」「按这张样图画」或「这页用普通网标」。

只有附件时会先给分组清单、待确认的版本和缺失资料。需要文件夹时可以加一句“在旁边建一套分类副本”。默认按索引分组，不改原件。混合资料的脚本初筛、内容复核和分类副本示例见[接收资料](references/intake.md)。

| 你可以这样说 | 预期交付 |
|---|---|
| 根据这份手册和量程设计双通道采样前端，先给我看一条完整通道。 | 取值计算、容差下的幅相预算、示例图页与 PCB 敏感区要求 |
| 查这组卡座与插片的公差，列出每个电源和地触点的引出依据。 | 图纸来源、最坏尺寸余量、缺少的引出记录和待试装项 |
| 只读核对这两张图纸的板间接口，标出无法从 PDF 确认的脚。 | 逐脚证据、风险和缺失资料 |
| 在副本中整理电源页，保留电路和物料，别同步到 PCB。 | 整理后的图页、网表差异和属性复核 |
| 给两个摆件方案，保持板框与四孔位置，先别走线。 | 同一坐标下的方向、净空、公差和取舍 |
| 用双板 STEP 和插座图纸规划外壳，保留板框与孔位，检查金手指能否插到底。 | 装配基准、开孔依据、插拔行程、最差余量和试装清单 |
| 复核这版制板包，找出与装配图、BOM 或源工程不一致的地方。 | 问题对应的文件、版次与重导建议 |

项目没有现成设计记录时，可把[一页任务单](assets/brief.md)复制到项目内。资料分类索引中的用途和关联候选只用于组织阅读，必须回到正文核实。异常多轮调整时复制[反馈记录](assets/feedback.md)。流程按需求选用，不要求迁移已有目录。只看图无需安装 EDA，编辑、仿真和制造导出依赖各自的外部工具。

## 试一条实际设计路径

- **从零设计**　[4～20 mA 采样](examples/current-loop.md)从原厂图和电压预算推导 124 Ω，解释为什么 130 Ω 超限，再给出逐脚连接、固件换算和测点。改动输入预算可重新选值。
- **接手已有板**　[I²C 扩展模块](examples/i2c.md)比较主板独立与带模块两种工况。如果不能更改模块上的上拉，演示如何只改主板并复验两种装配。
- **调稳压反馈**　[反馈电阻筛选](references/tools.md)检查偏置和容差引起的设定误差。环路稳定性需按具体芯片另行核实。

查资料、识图和偏差分析由助手结合可用文件、检索工具及实测记录完成。附带脚本负责离线计算与数据检查，不会自动下载手册、改板或操作仪器。

## 外壳设计与 3D 打印

定板框前先确认壳体安装面、限高、开孔和插拔空间。摆件后将同版实装板 STEP 导入 SolidWorks 做参数化外壳与整机装配，用 AutoCAD 或兼容工具交接二维开孔和尺寸图。打样前复核极限公差和拆装路径，按工艺分件导出，首件断电试装。板或壳改版时回查受影响的尺寸。

详见[外壳与装配](references/enclosure.md)。可以沿用已有 CAD 工程。本包提供设计和复核方法，未内置商业 CAD 控制插件。

## 一分钟验证

在本目录运行以下命令，使用 Python 3.9+，无需联网、EDA 或第三方包。示例假设一组反序配对的四针连接器，主机 TX 应接模块 UART_RX。

```bash
python scripts/check_pins.py mate examples/host.csv J1 examples/module.csv P1 examples/pairs.csv
python scripts/check_pins.py mate examples/host.csv J1 examples/module-swapped.csv P1 examples/pairs.csv
python scripts/check_pins.py diff examples/module.csv examples/module-swapped.csv
```

第一条应显示 0 项差异。后两条故意交换收发信号，应分别指出 `P1.2`、`P1.3` 两处差异并返回退出码 1。退出码 2 表示输入或执行出错。

```bash
python scripts/check_connector.py examples/module.csv examples/card.json
python scripts/check_connector.py examples/host.csv examples/stack.json
python scripts/design_calc.py rc --r-ohm 1000 --c-nf 10 --r-pct 1 --c-pct 5 --hz 50 2500
python scripts/design_calc.py shunt --i-min-ma 4 --i-max-ma 20 --i-check-ma 24 --input-max-v 3.10 --burden-max-v 3.2 --power-max-mw 100 --span-min-v 1.9 --r-pct 0.1 --r-ohm 100 120 124 130 150
python scripts/design_calc.py feedback --fb-min-v 1.188 --fb-max-v 1.212 --out-min-v 3.234 --out-max-v 3.366 --bias-na 50 --bottom-ohm 10000 --r-pct 0.1 --top-ohm 16900 17400 17800
python -B -m unittest discover -s tests -v
```

示例中插片厚度上下余量均为 0.05 mm，叠板局部净距余量为 0.2 mm。RC 在 2.5 kHz 时，两通道容差引起的最大相差约 1.054°。采样与反馈示例应分别选出 124 Ω 和 17.4 kΩ。以上均为演示值。`design_calc.py` 另含 `i2c`、`divider` 和 `ldo`。装配工具只核算输入记录与网表覆盖情况，不解析实体几何或实际铜层。

嘉立创 EDA 已连接时优先由 CLI/MCP 读取项目数据。离线快照或跨版本复核可使用 JLCEDA `.enet` 2.0.0 和逐脚 CSV。其他 EDA 按可用 API 或原生格式读取，需离线逐脚比较时再转换为 CSV。比对结果无法证明物理插合、实物铜连通、信号质量或安全合规。详见[工具与网表核对](references/tools.md)。

## 参考来源与使用范围

以下版本用于核对接口、数据格式和方法。包内脚本和示例独立编写，不附带上游程序、第三方模型或实际板卡资料。新增设计方法的出处、许可及使用范围见[第三方说明](THIRD_PARTY_NOTICES.md)。

| 参考版本 | 上游许可 | 参考内容 |
|---|---|---|
| [EasyEDA CLI](https://github.com/easyeda/easyeda-cli-skill/tree/0bbcd31e0903db6b4ca2db35129d8a68fea27bb0) | Apache-2.0 | 操作前查询本机 API、区分画布与磁盘同步 |
| [EasyEDA Schematic Review](https://github.com/easyeda/easyeda-schematic-review-skill/tree/9158d0ee061f625abb6438081d93ace17ceb7297) | Apache-2.0 | 只读审查、JLCEDA 网表字段 |
| [EasyEDA eprj3](https://github.com/easyeda/easyeda-eprj3-skill/tree/acb1ed3a8c25cd4365cff95198885e46902b054d) | MIT | 库几何、局部改版和独立验证 |
| [EasyEDA SPICE](https://github.com/easyeda/spice-model-skill/tree/44b55c5eb094ad6cacd8db6fe1c40694464fd951) | Apache-2.0 | 模型适用条件和独立验证 |

另参考了[合宙 AirHardware](https://gitee.com/openLuat/airhardware) 的项目组织思路，该仓库标明内部共享，未引入其文件或代码。其他平台的工具资料见 [KiCad CLI](https://docs.kicad.org/10.0/en/cli/cli.html)。上游许可仅对应各自的项目。
