# 工具与网表核对

根据现有工程选择工具。没有桌面客户端也能做资料审查与导出数据比对。外部程序或官方 Skill 仅在相关任务中按需使用，本包不安装它们。

## 嘉立创 EDA 专业版 / EasyEDA Pro

若当前工程使用嘉立创 EDA 专业版，优先从其已连接的 CLI/MCP 直接读取工程对象、原理图、PCB、网表和 DRC。根据任务只读访问所需对象，用户无需先手动导出文件。先从安装版本查询实际命令和接口。国内版使用 `lceda-pro`，国际版使用 `easyeda-pro`。Windows PowerShell 例如下列只读查询。

```powershell
lceda-pro doctor | Out-String
lceda-pro session list | Out-String
lceda-pro doc api --class-name DMT_Board --method-name getAllBoardsInfo | Out-String
lceda-pro doc api --search getNetlistFile | Out-String
lceda-pro doc api --search waitForDocumentReady | Out-String
```

- PowerShell 中保留管道 `| Out-String`，直接调用可能显示空白。核对 doctor 的 connected、versionMatch 和 resultChannel。按工程名选择存活会话，即使 path 为空也可查询工程树。将目标 sessionId 赋给 $sessionId 后执行以下只读命令，检查返回的 value 和目标板、图页、PCB 的对应关系。写入时只使用一条工具通路，仅关闭本次创建的会话。

```powershell
lceda-pro invoke --session $sessionId --code 'return await eda.dmt_Board.getAllBoardsInfo()' | Out-String
```

- 工程打开后等 `DMT_Project.waitForReady`。画布任务需打开相应文档，按版本确认激活状态及 `DMT_EditorControl.waitForDocumentReady` 的结果。原理图图页和整份原理图有不同的 ID。检查 `invoke` 返回的 `ok`、`value` 及实际图元。空列表或弹窗待确认时先回读，不重复写入。
- 写原理图 Source 后先 `await` 写入成功。读取网表或执行相关 DRC 前，激活原理图并确认 `SCH_Document.waitForAllDocsConsistent` 成功。要从磁盘读取本地文件夹工程时，另查 `SCH_SourceDocument.waitForPersistReady`。同步到画布和落盘各有自己的完成条件。
- PCB 检查前激活目标 PCB。自动布线结束后回读实际铜、未连接项和 DRC 明细。`INCOMPLETE_RESULT`、超时和接口不可用均为检查未完成。更换版本后重新核对接口签名与单位。
- 已有 CLI 工程对象或网表 API 时直接读取，并记录所用板、图页和读取状态。只有需要离线复核、CLI 无法提供全量数据，或进行跨版本独立比较时才另存导出快照。若需导出网表，选择 **JLCEDA** 类型的 `.enet`。需要分析原理图拓扑时可额外使用[官方原理图审查工具](https://github.com/easyeda/easyeda-schematic-review-skill)。它的规则检查与下面的改版差异检查用途不同。

[官方 CLI 指南](https://prodocs.lceda.cn/docs/cli-for-ai.md) · [画布同步说明](https://prodocs.lceda.cn/cn/api/reference/pro-api.sch_document.waitforalldocsconsistent.html) · [DRC 结果说明](https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_drc.checkdetailed.html)

### 原理图网络端口

嘉立创专业版绘制[短线接端口](schematic.md)时，先用 `lceda-pro doc api --class-name SCH_PrimitiveComponent --method-name createNetPort | Out-String` 核对本机签名。有绘图授权时调用 `await eda.sch_PrimitiveComponent.createNetPort(direction, net, x, y, rotation, mirror)`，方向取 `IN`、`OUT` 或 `BI`。普通网标和文本无法代替端口图元。模拟地可用 `createNetFlag` 的 `AnalogGround` 类型，传入实际网名。

用返回对象的 `getState_Name()` 回读端口名，`await port.getAllPins()` 核实旋转、镜像后的引脚位置。以画布就绪后的逐脚网表核对连通性，`getState_Net()` 可能只反映暂存值。其他 EDA 选择作用域相符的原生端口或等效符号，避免为了外观扩大网络作用域。

### 选择与解锁布局对象

嘉立创专业版中，先确认目标板、PCB 文档、编辑权限和所在层。按症状检查，保留用户的选择过滤偏好。

| 现象 | 处理 |
|---|---|
| 鼠标点不到器件 | 右侧「过滤」中勾选器件类型，允许拾取已锁定对象，检查显示状态及重叠选择。选中器件本体后从右侧「属性」核对位号和锁定项。 |
| 能选中但拖不动 | 按授权将该器件的锁定设为否，另查「图层」中对应层的锁。只涉及移件时保留封装内部焊盘的相对位置。 |
| 能选整件，想单独编辑内部线条或焊盘 | 先确认任务包含封装编辑，再用「属性 → 封装内图元」的锁图标控制。 |

**只读检查。** 确认目标 PCB 已就绪，用 `await eda.pcb_PrimitiveComponent.getAll()` 按位号匹配唯一器件，记录文档 UUID、图元 ID、层、坐标、角度和 `getState_PrimitiveLock()`。图层锁从 `await eda.pcb_Layer.getAllLayers()` 的对应层读取 `locked`。

1. 读取 `await eda.pcb_Document.getCurrentFilterConfiguration()`。鼠标拾取器件需要 `COMPONENT` 开启，已锁器件还需 `LOCKED`，未锁器件还需 `UNLOCKED`。缺少接口、配置或对应字段时标为待核。发现过滤限制时说明右侧「过滤」中应勾选的项，保留用户偏好。
2. 用 `await eda.pcb_Document.getPrimitiveAtPoint(x, y)` 在器件本体多个位置抽查，对照返回的图元 ID。原点可能落在空白、焊盘或其他图元上，单次未命中时另选位置。将坐标拾取结果与用户实际拖动、解锁弹窗的验证分别记录。
3. 需要在画布定位时先记下原选中集，用 `await eda.pcb_SelectControl.doSelectPrimitives([id])` 选择目标，检查返回值及 `getAllSelectedPrimitives_PrimitiveId()` 返回的 ID。按 ID 选中仅验证程序化选择。

**定向解锁。** 仅在授权范围内处理目标。再次核对活动文档，按 ID 用 `await eda.pcb_PrimitiveComponent.get(id)` 取得目标并核对位号。对锁定的器件依次执行 `const edit = item.toAsync()`、`edit.setState_PrimitiveLock(false)`、`await edit.done()`。按原 ID 重新获取，核实锁为 false 且位置、角度和层保持原值。只处理指定 ID，避免把其他已选对象一起解锁。图层解锁影响整层，只有明确要求该层时才调用 `await eda.pcb_Layer.unlockLayer(layerId)`，省略参数会作用于全部图层。临时调整的选中集、过滤和锁定按原状态恢复，用户要求永久解锁的目标保留可编辑。身份不符或回读异常时停在当前项，列出已完成和待查对象。

参考 [过滤拾取](https://prodocs.lceda.cn/cn/pcb/side-panel-right-filter/)、[图层锁定](https://prodocs.lceda.cn/cn/pcb/side-panel-right-layer/)、[封装内图元](https://prodocs.lceda.cn/cn/pcb/side-panel-right-footprint-primitive/)和[元素无法移动](https://prodocs.lceda.cn/cn/faq/pcb/#移动l)。

## KiCad 和其他 EDA

用当前安装版本的原生检查和导出命令。如使用 [KiCad CLI](https://docs.kicad.org/10.0/en/cli/cli.html)，可先查询 `kicad-cli sch erc --help`、`kicad-cli pcb drc --help`、`kicad-cli sch export netlist --help`，核对输出路径、告警范围和退出码。工程文件的修改仍由目标 EDA 完成。

本包不直接解析 KiCad 原生项目。用项目现有导出流程将每个实际引脚归一为下述 CSV。记录导出时是否包含未连接脚、隐藏电源脚和层级实例。对照原生引脚清单抽核总数和关键引脚；无法确认覆盖范围时只报告已导出的子集。

## 离线参数计算

下列命令从技能目录运行，使用 Python 3.9+ 标准库。数字用参数名所示单位，`--r-pct 1` 表示 ±1%。示例只用于复算。换用实际输入、手册保证值和最差工况，保留输入来源与未覆盖条件。

```bash
python scripts/design_calc.py rc --r-ohm 1000 --c-nf 10 --r-pct 1 --c-pct 5 --hz 50 2500
python scripts/design_calc.py i2c --vcc-v 3.3 --vol-v 0.4 --iol-ma 3 --cb-pf 200 --tr-ns 300 --pull-ohm 3300 3300 --r-pct 1
python scripts/design_calc.py divider --vin-v 5 --top-ohm 10000 --bottom-ohm 10000 --load-ohm 10000 --r-pct 1
python scripts/design_calc.py ldo --vin-min-v 3.5 --vin-max-v 5.25 --vout-v 3.3 --dropout-v 0.2 --load-ma 200 --iq-ma 1
```

| 命令 | 计算范围与复算基准 | 另需核实 |
|---|---|---|
| `rc` | `x = 2πfRC`，幅值比 `1/√(1+x²)`、相位 `−atan(x)`。两通道取正负容差极限，2.5 kHz 相差约 1.054°。加 `--gain-bounds` 查看容差下的幅值比上下限 | 理想源与高阻负载，未含 ADC 动态、寄生、源阻抗、温漂和相对采样延迟 |
| `i2c` | [TI SLVA689A 第 5 页](https://www.ti.com/lit/an/slva689a/slva689a.pdf)示例。`Rmin=(VCC−VOLmax)/IOL`、`Rmax=tr/(0.8473×Cb)`，范围约 967 至 1770 Ω。两个 3300 Ω 并联为 1650 Ω，改用单个 4700 Ω 应报超限 | 同一供电域的无源上拉，30% 至 70% 上升时间。电容包含引脚、线束与探头。电源容差需分工况运行，未指定电阻容差时仅查标称 |
| `divider` | 正输入、固定对地电阻负载。下臂等效电阻为下臂与负载并联，两臂容差反向取极值。示例输出约 1.667 V | 负载容差、输入偏置、漏电和采样建立时间。省略负载表示开路 |
| `ldo` | 最小输入算压差余量，最大输入算稳态耗散。示例压差余量为零，耗散约 395.25 mW | `--vin-min-v` 为到达稳压器引脚的电压。输出误差、启动、瞬态、静态电流工况、热阻和结温另查 |

`0` 表示按所列条件完成计算，`1` 表示 I²C 无可行窗口、候选电阻越界或 LDO 压差不足，`2` 表示输入错误。RC、分压和未指定候选电阻的 I²C 计算仍需与项目指标逐项比较。

## 走线几何复算

先按[并行走线与层间串扰](pcb.md#并行走线与层间串扰)选择要复核的网络。优先由助手从 EDA 读取图元。嘉立创专业版可在目标 PCB 就绪后按网络调用 `eda.pcb_PrimitiveLine.getAll(net)`，读取图元 ID、层、起止 XY 和线宽。用 `eda.pcb_Layer.getStackup()` 核实物理层序及介质厚度，另查实际覆铜和开窗。按安装版本核对单位，统一换算为同一板坐标系的毫米值，保留底层的板坐标方向。

```bash
python scripts/design_calc.py trace-pair --a-mm 0 0 12 0 --b-mm 10 0.6 2 0.6 --widths-mm 0.2 0.4
```

每段按中心线起点 X、Y 和终点 X、Y 输入，最后依次给 A、B 线宽。示例中两段方向相反，夹角按 0° 计，平行部分长 8 mm，铜边间距为 0.3 mm。

按恒宽、圆头直线计算。仅平行段给出中心线投影的公共长度，斜交段另看沿线间距变化。XY 投影相触或覆盖时报告 0，跨层的垂直距离另取叠层数据。圆弧、焊盘、过孔及铜皮按实际轮廓另查。退出码 0 表示几何计算完成，2 表示输入错误。串扰判定还需结合网络功能、回流和适用限值。

## 转角与分支筛查

按[转角与分支](pcb.md#转角与分支)对每块板分别运行。先查包含既有线的联合试排，写入后重铺、保存重开，从 EDA 重新读取实际走线再查。审图直接使用当前版。上面的 `trace-pair` 用于量并行与投影，其 0～90° 方向夹角会把 45° 和 135° 两种内角归为一类。

```bash
python -B scripts/check_corners.py --plan 路径/试排.json
python -B scripts/check_corners.py 路径/板名前缀.cu.json
```

- 试排文件用毫米，`wires` 每行为 `[网名, 层号, 起点X, 起点Y, 终点X, 终点Y, 线宽]`，`vias` 每行为 `[网名, X, Y]`。分支及换层保留每条原始线段。
- 嘉立创沿用[过孔检查](#双焊盘器件过孔筛查)的 `.cu.json`，参数也可只给公共路径前缀。用 mil，按板层表从 `eda.pcb_PrimitiveLine.getAll()` 取所有信号铜层直线，按上面相同字段顺序写入 `lines`，末尾可追加锁定状态和图元 ID。顶层 1、底层 2、内层 15～46，剔除板框及丝印。用 `holes` 的前三列标记同网孔心。核对快照与 EDA 的层别、线段数和单位，保留原精度。缺孔表时只查线段，孔心标记另核。
- 脚本按同网同层检查有限线段的端点、端点落在另一段中部、内部交叉及重线。输出 XY 为输入原点下的毫米坐标，图元缺 ID 时用数组下标定位。试排原点和 EDA 原点有偏移时先对齐基准。坐标合并容差 0.0002 mm，角度容差 0.01°，用于吸收导出舍入。勿为减少告警扩大容差。
- 退出码 1 表示存在锐角、两段直角、非八方向或共线重叠，2 表示输入无效或未完成。0 表示已查中心线未命中这四类。另列同网同层未接入其他直线、端点圆头可能相触且外向夹角不大于 90° 的近接提示，须叠看实铜。逐项处理或说明依据，重复检查并与原生 DRC、制造层结果一起记录。
- 脚本只读直线中心线。圆弧、折线图元、铜皮边缘、盘内连接、孔环接入、空网及异网短接须另核。无快照时直接按相同方法在 EDA 查看，缺少几何时标为待查。

## 双焊盘器件过孔筛查

已有同版嘉立创 PCB 快照时，在技能目录运行 `python -B scripts/check_vias.py 路径/板名前缀`。参数为同目录下 `板名前缀.pins.json` 和 `板名前缀.cu.json` 共有的路径部分。没有文件时可按下列字段直接在 EDA 只读核对。先确认两份数据来自同一板次、同一坐标系，单位为 mil，普通贯通孔连接顶底两层。脚本不访问编辑器。

默认按 R、Rf、C 后接数字的位号筛查贴片阻容。按 BOM 确认器件类型。其他命名、TVS 等器件复核时追加 `--all-pairs`。对保护器件分别查接地回路与无关信号借道，不能因地孔落在本体投影下就删除它。

- 引脚文件以位号为键，值为 PCB 器件 `getAllPins()` 的逐脚数组。每脚顺序为 `[脚号, x, y, 网络, 层, 旋转角度, 形状, 钻孔, …]`。顶层 1、底层 2、通孔 12。直角矩形形状为 `["RECT", 宽, 高, 0]`，贴片钻孔填 null。XY 为板坐标，宽高为旋转前尺寸，角度按逆时针度数计。
- 铜层文件取 `holes` 数组，每个过孔按 `[网络, x, y, 钻孔直径, 外径, …]` 记录。坐标和长度保留原始精度，网名为空时用空字符串。
- 按两焊盘中心连线和焊盘横向投影筛查中间孔，另查钻孔、铜环是否触及焊盘。输出器件面、位号、网名、原坐标和名义铜边净距，接触或重叠时净距记零。退出码 0 表示已查范围内无候选，1 表示有候选待复核，2 表示输入无效或无法完成。只查同面双矩形贴片器件，其他封装和非贯通孔需单独核查。

候选逐项叠看最大本体、钻孔、阻焊开窗和成品铜形。同网孔照查。导出坐标可能经过舍入，间距以同版制造层复算为准。实际违规须能指出适用的规则或工艺依据。

## 从候选用料中选值

这两个子命令都逐个比较候选，列表内的值互为备选。原 `i2c --pull-ohm` 仍表示同一条线同时存在的并联上拉。退出码 `0` 表示至少一个候选通过初算，`1` 表示全部候选被排除，`2` 表示输入错误。按未格式化的值比较，等于边界时允许但没有额外裕量。计算结果不写入工程。

### 低端电流采样

```bash
python scripts/design_calc.py shunt --i-min-ma 4 --i-max-ma 20 --i-check-ma 24 --input-max-v 3.10 --burden-max-v 3.2 --power-max-mw 100 --span-min-v 1.9 --r-pct 0.1 --r-ohm 100 120 124 130 150
```

用 `--i-min-ma`、`--i-max-ma` 定义正常量程，`--i-check-ma` 是必须仍可读的最高持续电流，不能小于量程上端。`--input-max-v` 是扣除余量后的允许输入，`--burden-max-v` 是回路分给采样电阻的压降，`--power-max-mw` 是降额后允许的连续耗散。`--span-min-v` 是正常量程所需最小电压跨度，允许明确填 0。电阻初始容差 `--r-pct` 按百分数填写。

按合格候选的最大跨度选值。仅适用于正向、共地、无增益的理想低端分流。降额、线损及其他支路需要先分配预算，不能拿标称供电直接当输入上限。计算与复测见[采样例题](../examples/current-loop.md)。

### 正基准反馈稳压

```bash
python scripts/design_calc.py feedback --fb-min-v 1.188 --fb-max-v 1.212 --out-min-v 3.234 --out-max-v 3.366 --bias-na 50 --bottom-ohm 10000 --r-pct 0.1 --top-ohm 16900 17400 17800
```

用 `--fb-min-v`、`--fb-max-v` 给出受控 FB 电压保证范围，`--out-min-v`、`--out-max-v` 为分给设定误差的输出范围。`--bias-na` 为 FB 偏置电流绝对值上限，取正负两端。固定 `--bottom-ohm`，对每个 `--top-ohm` 按上下臂各自 ±`--r-pct` 容差取极值。按上下限中较小的剩余电压余量最大者选取，并列时取首个。模型条件见[反馈分压](design.md)。

虚构算例中，3.3 V ±2% 即 3.234～3.366 V。两臂用 ±1% 时三个候选均越界，命令应退出 1。改为上例的 ±0.1% 后，17.4 kΩ 配 10 kΩ 的估算输出约 3.25012～3.32597 V，最小余量约 16.12 mV。若其他误差还未分配，需先收紧此处的允许范围再验。该结果未校核器件可调范围、分压电流、负载调整率、稳定性和热条件。

## 网表与装配核对

使用 Python 3.9+ 标准库，在 Skill 根目录运行。`diff` 和 `mate` 允许混用以下两种输入。

- JLCEDA `.enet` 2.0.0，读取 `components` 内的 `props.Designator` 及 `pinInfoMap` 的字符串脚号和 `net`。未提供 `number` 时读取映射键。没有引脚的对象不参与比较。
- UTF-8 CSV，表头严格为 `ref,pin,net`。一行代表一个脚，保留 `01`、`1`、`A1` 的区别。每份文件使用唯一的位号与脚号组合。空网名仅表示导出字段为空，无法判断是否明确标注了 NC。网名比较区分大小写，自动生成的网名变化也会报告。重复、缺列和无法读取的输入会阻止正常比较。

```bash
python scripts/check_pins.py diff before.enet after.enet
python scripts/check_pins.py mate examples/host.csv J1 examples/module.csv P1 examples/pairs.csv
```

`diff` 按两份引脚集合的并集列出新增、移除和网名变化。位号重编号或自动网名变化应结合原始数据复核，不能直接断定电气拓扑改变。此工具不比较型号、阻容值、器件来源、封装、DNP 或 PCB 铜。纯排版另查相关属性和原生图面。

`mate` 需要独立确认的触点表，表头为 `pin_a,net_a,pin_b,net_b`。两侧引脚均须一一列全，不能用待检查网表反推「正确答案」。例如 `2,TX,3,UART_RX` 表示 A 的 2 脚应为 TX，B 的 3 脚应为 UART_RX，这对触点的物理配合由图纸确定。脚号和网名都允许两边不同。分支线束需要另行建模。

退出码 `0` 表示比较范围内未发现差异，`1` 表示有差异，`2` 表示检查无法完成。两侧共同遗漏的脚、错误的配对表、方向或电平冲突、插合和实物导通都不能由网名比较证明。

有装配图及引出记录时，再按[板间连接器检查](connectors.md)运行 `scripts/check_connector.py`。沿用上述检查退出码。脚本不访问 EDA，也不替代封装、铺铜或三维检查。
