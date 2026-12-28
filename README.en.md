![Hardware Design Skill · Four-pin UART mapping between host J1 and module P1](assets/hardware-design.svg)

[![Tests](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml) [![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-24749b)](https://www.python.org/downloads/) [![v0.4.3](https://img.shields.io/badge/version-v0.4.3-117764)](https://github.com/korilla-w/hardware-design-skill/tree/v0.4.3)

[简体中文](README.md) · **English**　|　[Capabilities](#capabilities) · [Examples](#from-requirements-to-bench-tests) · [Install](#install) · [Try it offline](#check-a-uart-connection) · [Guide](GUIDE.md) · [Changelog](CHANGELOG.md)

# Circuit design and PCB review

**`$hw` gives AI assistants such as Codex a workflow for designing circuits, drawing schematics, laying out and routing PCBs, and debugging prototypes.**

Starting from a specification? Give it the supply limits, signal range, and design constraints. It checks manufacturer references, compares topologies, calculates component values, and maps the circuit pin by pin. For an existing board, give it design files, a BOM, or waveforms. It traces the signal path, explains what a change affects, and identifies the measurements that can confirm a fix.

| Starting point | Try asking |
|---|---|
| A specification | `$hw` Design one 4–20 mA input using an ADS1115 on a 3.3 V rail. It must still read 24 mA. Show component values, connections, and test points. |
| An open EasyEDA Pro project | `$hw` Review this board without editing it. Trace the high-frequency switching loop near the ADC input. Identify suspect nets, layers, and coordinates. |
| A failing prototype | `$hw` The main board only communicates when the expansion module is installed. Compare both BOMs and the waveforms. What should I measure first if I can only modify the main board? |

## Capabilities

Start at any stage. When files cover several builds, the assistant checks board identity, revision, and assembly options before comparing evidence. A PDF or screenshot supports a visual review. Hidden pins, global nets, and copper geometry require project data or matching exports.

| Task | What the assistant checks | What you get |
|---|---|---|
| [Project intake](references/intake.md) | Drawings, PCB files, BOMs, netlists, manuals, and test records in folders, ZIPs, or mixed attachments | A revision map with duplicates, conflicting labels, and missing files |
| [Part selection](references/sources.md) | Datasheets, errata, evaluation boards, and typical applications for the exact part, package, supply, and load | Page and figure references, connections to reuse, and values to recalculate |
| [Circuit design](references/design.md) | Topology, [power and startup](references/circuit.md), bus timing, [analog gain and phase](references/analog.md), tolerances, and dissipation | Pin connections, candidate parts, worst-case margins, and reasons for rejecting alternatives |
| [Schematics](references/schematic.md) | Sheet organization, port scope, feedback, protection, bypassing, pin direction, and fitted parts | A wiring plan, netlist differences, and constraints to carry into layout |
| [Placement and routing](references/pcb.md#布线前联合试排) | Whether power, sensitive traces, connector fan-out, and returns all fit the same layout | Clearance at the narrowest channel and alternatives for placement, orientation, or layer assignment |
| [Pre-fabrication review](references/pcb.md#交付前) | Branch angles, vias under parts, parallel runs, return paths, isolation, copper pours, and manufacturing layers | Findings by reference, net, layer, and coordinate, with native DRC results and open checks recorded separately |
| [Board mating](references/connectors.md) and [enclosures](references/enclosure.md) | Connector views, pin order, board stack, cutouts, and insertion travel against matching drawings and STEP models | A contact map, power fan-out checks, tolerance margins, and a fit-test plan |
| [Bring-up and revisions](references/engineering.md) | Where the measured signal first diverges from predictions, given the actual assembly and load | A measurement that distinguishes likely causes, the proposed change, and regression tests |

**Working in an EDA project.** With a connected EasyEDA Pro CLI or MCP, the assistant can read schematics, PCB objects, netlists, and DRC results by board name. With permission and a compatible API, it can draw, place, or route within the requested scope and check the saved design again. Read-only reviews leave the project untouched. KiCad uses [native checks and exports](references/tools.md#kicad-和其他-eda).

## From requirements to bench tests

### Design a current input that still reads 24 mA

[This example](examples/current-loop.md) uses a common ground and a low-side shunt. The goal is to maximize usable span among available parts. Although the ADS1115 range is set to ±4.096 V, the supply can fall to 3.20 V. Reserving 0.10 V leaves **3.10 V** for the input. The ADC range setting alone would overstate the usable pin voltage.

![At 20 mA the 124 Ω shunt and RC filter deliver an ideal 2.480 V to AIN0, corresponding to code 19840](assets/current-loop.svg)

The diagram shows the signal path only. At a steady 20 mA, the ideal voltage across R1 is 2.480 V. With a scale of 125 µV/LSB, the expected code is **19840** before component errors and dynamic loading.

| Decision | Calculation | What changes downstream |
|---|---|---|
| Choose R1 | At 24 mA and ±0.1% tolerance, 130 Ω can reach 3.123 V. A 124 Ω shunt peaks at 2.979 V. | Take separate sense and reference traces from the shunt terminals. Keep loop current out of the ADC reference return. |
| Increase C1 from 100 nF to 470 nF | R1 and R2 total 454 Ω. Including tolerance, the maximum 10 kHz amplitude ratio falls from 0.366 to 0.083, meeting the 0.10 limit. | The time constant grows by 4.7×. Recheck step response and ADC settling. |
| Plan the first measurements | At 4, 20, and 24 mA, expect nominal voltages of 0.496, 2.480, and 2.976 V. | Measure across R1, then U1.4 relative to U1.3, then compare the raw ADC code. |

```mermaid
flowchart TD
    A[Reading clips at high current] --> B{Correct voltage across R1?}
    B -->|No| C[Check current, fitted resistance and return]
    B -->|Yes| D{Correct voltage at ADC pins?}
    D -->|No| E[Check filter, loading and ground drop]
    D -->|Yes| F[Read back channel, range and raw code]
```

**What if the input budget drops to 2.90 V?** The same candidate list now favors 120 Ω. Even if every net name stays the same, revisit the BOM, filter, firmware scaling, calibration, and test expectations. [Reproduce the calculation and follow the wiring →](examples/current-loop.md#算-r1-并保留淘汰理由)

### Check routing feasibility and review the finished board

**Before routing**, suppose a 1.20 mm gap between pad rows has to carry three 0.20 mm traces, with 0.16 mm between traces and on each outer edge. The required width is `3 × 0.20 + 4 × 0.16 = 1.24 mm`. The channel is **0.04 mm too narrow**. Compare staggered fan-out with moving a component while preserving clearance.

**After DRC passes**, review signal paths. Given the endpoints and widths of two traces, the [geometry example](references/tools.md#走线几何复算) finds an **8 mm parallel run with a 0.3 mm copper gap**. To decide whether to reroute, identify the switching node and sensitive input, then inspect reference planes and return paths.

`$hw` uses the stackup to compare shortening the parallel run, changing the fan-out, or switching layers. After a reroute it checks [angles and branches](references/tools.md#转角与分支筛查) around new vias and looks for slots or gaps in the return plane. Geometry alone cannot establish crosstalk levels.

### Investigate I²C timeouts when the module is removed

In the [two-board example](examples/i2c.md), each board has 3.3 kΩ pull-ups. With the module fitted, the parallel resistance per line drops to 1.65 kΩ. Even though capacitance rises from 120 to 200 pF, the estimated slowest rise time falls **from 338.9 ns to 282.4 ns**. Only the combined assembly meets the 300 ns limit.

If the module must stay unchanged, the example selects **1.8 kΩ** on the main board with a 3.3 V ±5% supply. Estimated worst-case rise times are now 185 ns alone and 199 ns with the module. Both satisfy the assumed sink-current limits. Check SDA and SCL rise time and low level in both assemblies to confirm the cause on hardware.

## Install

Choose one location. If you already have an `hw` folder or directory link, check where it points before adding a second copy.

**For all projects** · Run this in PowerShell to install in the Codex user skills directory.

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$HOME/.codex" }
git clone https://github.com/korilla-w/hardware-design-skill.git "$codexDir/skills/hw"
Set-Location -LiteralPath "$codexDir/skills/hw"
```

**For one project** · Run this from the project root. If the parent project uses Git, keep this nested clone out of its commits.

```bash
git clone https://github.com/korilla-w/hardware-design-skill.git .agents/skills/hw
cd .agents/skills/hw
```

Open a new Codex session in your project and invoke `$hw` with a task. Other Agent Skills clients can load [SKILL.md](SKILL.md). The detailed guides and most script output are in Chinese. To update, run `git pull --ff-only` in the cloned skill directory. Updating a shared installation affects every project using it.

## Check a UART connection

Run these commands from the skill directory with Python 3.9 or later. In the banner diagram, `J1.2 TX` mates with `P1.3 UART_RX` and `J1.3 RX` mates with `P1.2 UART_TX`. The [faulty fixture](examples/module-swapped.csv) swaps the two module signals.

```bash
python scripts/check_pins.py mate examples/host.csv J1 examples/module-swapped.csv P1 examples/pairs.csv
```

```text
两侧网名对照，共 4 对声明的触点，发现 2 项差异
B/P1.2 预期 'UART_TX'，实际 'UART_RX'
B/P1.3 预期 'UART_RX'，实际 'UART_TX'
```

The checker finds two mismatches across four contact pairs. P1.2 carries RX where TX is expected, and P1.3 carries TX where RX is expected. The command exits with code `1`. Keep the [mating map](examples/pairs.csv) and switch to the [correct fixture](examples/module.csv).

```bash
python scripts/check_pins.py mate examples/host.csv J1 examples/module.csv P1 examples/pairs.csv
```

Expect **four contact pairs and zero mismatches**, with exit code `0`. Code `2` indicates an input or execution error. A match still requires checking the physical orientation and electrical limits.

<details>
<summary>Explore all six offline tools</summary>

The scripts use only the Python standard library. The assistant reads references, selects operating conditions, and interprets results. The scripts do not connect to an EDA editor, modify boards, or operate instruments.

| Tool | Inputs and results |
|---|---|
| [intake.py](scripts/intake.py) | Classify files, directories, and ZIP member names, with revision hints and items for manual review. |
| [design_calc.py](scripts/design_calc.py) | Calculate RC response, I²C pull-ups, loaded dividers, LDO headroom and dissipation, shunt and feedback values, and trace geometry. |
| [check_pins.py](scripts/check_pins.py) | Compare pin-level CSV or JLCEDA `.enet` 2.0.0 files across revisions, or check two connectors against a separate mating map. |
| [check_connector.py](scripts/check_connector.py) | Check dimensional margins and power-contact fan-out records against a netlist and JSON assembly data. |
| [check_corners.py](scripts/check_corners.py) | Flag acute angles, right-angle bends, off-grid directions, and overlaps on straight segments of the same net and layer. |
| [check_vias.py](scripts/check_vias.py) | Screen pin and via snapshots for vias between or touching rectangular pads on two-pad parts. Report references and nominal clearance. |

Run `python -B -m unittest discover -s tests -v` in the skill directory. More examples are in the [design guide](GUIDE.md).

</details>

## Project data and licensing

Copy the [task brief](assets/brief.md) and [retest log](assets/feedback.md) into your project before filling them in. Keep local paths, netlists, copper snapshots, and design files out of public issues. Use a small synthetic example to reproduce a problem.

The original material in this repository has no open-source license at present. The licenses listed in the [reference notes](GUIDE.md#参考来源与使用范围) and [third-party notices](THIRD_PARTY_NOTICES.md) apply to their respective upstream works.
