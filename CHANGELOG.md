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
- 体积预算改为按**平台真实读取口径**计算：目录递归统计，新增 `budget.host_files`
  计入"平台会读、但框架不生成"的加载点（用户手工建的 `CLAUDE.md` 等）。
  原口径只算框架自己生成的文件，会在真实额度已满时误报"还有富余"，
  然后被平台静默截断——被截断的约束等于不存在。
  超限时输出明细（哪几个文件各占多少），不再只报总数。

### 修复

- 输出统一按 UTF-8 写出，修非 UTF-8 locale（如 Windows 英文环境的 cp1252）下打印中文崩溃。
- `init --help` 不再把 `--help` 当成目录名创建；`<子命令> --help` 只打印用法，不再透传。
- README 与代码不一致处：CI 片段改用 `installer.py` 的参数、命令表去掉 `agentc install`
  不支持的 `--no-path`、示例版本号改为实际存在的 `2.0.0`。

### 新增

- `CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`。
- `CHARTER.md` §1.3：各平台入口文件读取行为的事实表（2026-12 核实，附来源），
  与三条不随表变的判据——默认只投两个 host、加 host 的判据是"读不到"而非"有专属格式"、
  体积预算按平台会读到的全部文件算。表会过期，判据不会。
- 评估用例 `BUDGET-01`：手工建的加载点必须计入体积预算（超限即阻断）。

## 2.0.0 - 2026-12-11

首个版本：契约层自身完整（判据、格式、机制、空模板、评估用例），尚未由真实项目验证。

- 三层职责与单向依赖
- 双判据准入（缺 `failure_mode` 或 `retirement_signal` 即拒收）
- `enforcer` 三方校验与项目层检查插件协议
- facts / ledger 分层与漂移检查
- 多 host 投影（`projection.hosts[]`）
- 删除测试（`retest`）与退役审计（`audit`）
