# 变更记录

格式沿用 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## 未发布

### 变更

- 安装与版本调度改为单一 Python 实现（`installer.py` + 薄壳），支持 Windows；
  `install.sh` / `install.cmd` 只是薄壳，逻辑不再分两份。
- 模板 `adapters` 默认为空：`init → project → check` 首次运行即通过，
  接入前先确认链路是通的。完整配置示例移到 `template/project.json` 的 `_adapter_example`。
- README 重排：新增「快速开始」，版本调度与卸载下沉到 `docs/versioning.md`；
  与 CHARTER 重复的判据改为链接。

### 修复

- 输出统一按 UTF-8 写出，修非 UTF-8 locale（如 Windows 英文环境的 cp1252）下打印中文崩溃。
- `init --help` 不再把 `--help` 当成目录名创建；`<子命令> --help` 只打印用法，不再透传。
- README 与代码不一致处：CI 片段改用 `installer.py` 的参数、命令表去掉 `agentc install`
  不支持的 `--no-path`、示例版本号改为实际存在的 `2.0.0`。

### 新增

- `CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`。

## 2.0.0 - 2026-12-11

首个版本：契约层自身完整（判据、格式、机制、空模板、评估用例），尚未由真实项目验证。

- 三层职责与单向依赖
- 双判据准入（缺 `failure_mode` 或 `retirement_signal` 即拒收）
- `enforcer` 三方校验与项目层检查插件协议
- facts / ledger 分层与漂移检查
- 多 host 投影（`projection.hosts[]`）
- 删除测试（`retest`）与退役审计（`audit`）
