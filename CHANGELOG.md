# 更新记录 · Changelog

[简体中文](README.md) · [English](README.en.md) · [自动测试](https://github.com/korilla-w/hardware-design-skill/actions/workflows/tests.yml)

## 主分支 · Unreleased

- 加入中英文首页、串口配对图、可复现的错接示例和[设计指南](GUIDE.md)。
- 在 Windows 与 Linux 上自动运行离线测试，保持 `$hw` 入口、脚本参数和数据格式不变。

The bilingual overview includes a UART diagram and a reproducible wiring error. GitHub Actions runs the offline suite on Windows and Linux. The skill name, command-line arguments, and input formats are unchanged.

## [v0.4.3](https://github.com/korilla-w/hardware-design-skill/tree/v0.4.3) · 2026-12-28

- 首个 Git 标签，包含资料接收、电路计算、逐脚核对、装配、转角和过孔检查工具。
- 将模块名识别改为通用规则，保留原有分类字段，加入模块识别回归测试。
- 提供按用户或项目安装的方法，将产品资料和通用模板分开。

The first tagged version includes six offline tools, general module-name matching, and separate installation options for a single project or all projects.
