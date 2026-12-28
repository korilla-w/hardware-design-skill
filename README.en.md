![Hardware Design Skill · Four-pin UART mapping between host J1 and module P1](assets/hardware-design.svg)

[![Tests](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml) [![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-24749b)](https://www.python.org/downloads/) [![v0.4.3](https://img.shields.io/badge/version-v0.4.3-117764)](https://github.com/korilla-w/hardware-design-skill/tree/v0.4.3)

[简体中文](README.md) · **English**　|　[Install](#install) · [Try the example](#check-a-uart-connection) · [Guide in Chinese](GUIDE.md) · [Changelog](CHANGELOG.md)

# Circuit design and PCB review

Give `$hw` a design requirement or a folder of schematics, netlists, and datasheets. It identifies the board revision, traces the circuit, and reports findings against specific pins, traces, or component values. Each review separates calculated margins from measurements still needed on the bench.

> `$hw` Review J1 on the host and P1 on the module without editing either board. Pin 1 is at opposite ends of the two connectors. Check which pins mate and report any UART signals on the wrong pin.

[SKILL.md](SKILL.md) is the entry point for Codex and other tools that support Agent Skills. The six Python scripts also run independently with the standard library. The examples work offline without an EDA installation. The detailed guides and most command output are in Chinese.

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

Open a new Codex session in your project and invoke `$hw` with a task. To update, run `git pull --ff-only` in the cloned skill directory. Updating a shared installation affects every project using it.

## Check a UART connection

Run these commands from the skill directory with Python 3.9 or later. In the diagram, `J1.2 TX` mates with `P1.3 UART_RX` and `J1.3 RX` mates with `P1.2 UART_TX`. The [faulty fixture](examples/module-swapped.csv) swaps the two module signals.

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

## From requirements to bench tests

```mermaid
flowchart LR
    A[Check revisions] --> B[Calculate margins]
    B --> C[Review schematic and PCB]
    C --> D[Read back and test]
    D -- Out of spec --> B
```

Start at any step. With files alone, the skill prepares an inventory. A read-only review leaves the originals untouched. Edits require authorization and a check of the saved result.

| Design question | What to check | Worked example or guide |
|---|---|---|
| Which files belong together? | Match schematics, BOMs, netlists, and datasheets by board revision. Flag conflicting evidence. | [Intake](references/intake.md) |
| Which shunt fits a 4–20 mA input? | At 24 mA, the example permits 124 Ω but 130 Ω exceeds the 3.10 V input budget. | [Current loop](examples/current-loop.md) |
| Why does I²C work only with the module fitted? | Compare pull-ups, bus capacitance, and rise time in both assemblies. | [I²C pull-ups](examples/i2c.md) |
| Which routes need another pass? | Check branch angles, vias under two-pad parts, and return paths against the fabrication rules. | [PCB review](references/pcb.md) · [Scripts](references/tools.md#转角与分支筛查) |
| Why does the plug stop short? | Compare the connector drawing and assembled STEP model for clearance, tolerance, and insertion travel. | [Connectors](references/connectors.md) · [Enclosure](references/enclosure.md) |

## Tools and limits

- **EasyEDA Pro** supports board-specific queries through a connected CLI or MCP. Editing and readback depend on the installed version.
- **KiCad and other EDA tools** use native checks and exports. The pin checker reads the documented CSV layout and JLCEDA `.enet` 2.0.0. See the [input formats](references/tools.md#网表与装配核对).
- **Offline checks** run with `python -B -m unittest discover -s tests -v`. They verify script behavior. Physical continuity, signal integrity, and safety compliance require separate validation.

## Project data and licensing

Copy the [task brief](assets/brief.md) and [retest log](assets/feedback.md) into your project before filling them in. Keep local paths, netlists, copper snapshots, and design files out of public issues. Use a small synthetic example to reproduce a problem.

The original material in this repository has no open-source license at present. The licenses listed in the [reference notes](GUIDE.md#参考来源与使用范围) and [third-party notices](THIRD_PARTY_NOTICES.md) apply to their respective upstream works.
