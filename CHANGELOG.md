# 变更记录

格式沿用 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## 0.1.0 - 2026-12-12

首个版本：契约层自身完整（判据、格式、机制、空模板、评估用例），**尚未由真实项目验证**。

- 三层职责与单向依赖
- 双判据准入（缺 `failure_mode` 或 `retirement_signal` 即拒收）
- `enforcer` 三方校验与项目层检查插件协议
- facts / ledger 分层与漂移检查
- 多 host 投影（`projection.hosts[]`），默认只投 `AGENTS.md`
- 删除测试（`retest`）与退役审计（`audit`）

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
- **默认加载点收敛为 `AGENTS.md` 一个**（原为 `.trae/rules/` + `AGENTS.md` 两份）。
  框架的约束没有作用域维度，两份投影只是把同一份内容放两处：
  会漂移，还双倍消耗平台的规则体积上限。
  移除 `.trae/knowledge` 投影（初版遗留，无平台读取证据）。
  决策见 `DECISIONS.md` D10，落地条件见 `ROADMAP.md` 欠账 C。
- `init` 完成后提示 Trae 用户打开「规则与记忆 > 导入设置」里的
  「将 AGENTS.md 包含在上下文中」——Trae 默认不导入 `AGENTS.md`，
  不开这个开关约束会静默失效。

### 修复

- 输出统一按 UTF-8 写出，修非 UTF-8 locale（如 Windows 英文环境的 cp1252）下打印中文崩溃。
- **带 UTF-8 BOM 的文件不再静默丢内容。** 按 `utf-8` 读会把 BOM 留成 `\ufeff`：
  规则文件首个标题若是约束本身（`## ARCH-01 ...`），标题识别失败，整条约束从门禁里消失，
  且不报错——只剩"结论：N 阻断"，没有任何一条说它被跳过。
  同样的读法影响抽取器（行首锚定的正则全部失配，抽取结果静默变空）、
  投影（`\ufeff` 被写进加载点正文）与 `selfcheck`（首行命中词漏检）。
  统一改为 `utf-8-sig`，对无 BOM 的文件行为不变。
- `init --help` 不再把 `--help` 当成目录名创建；`<子命令> --help` 只打印用法，不再透传。
- README 与代码不一致处：CI 片段改用 `installer.py` 的参数、命令表去掉 `agentc install`
  不支持的 `--no-path`、示例版本号改为实际存在的版本。

### 新增

- `CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`。
- `CHARTER.md` §1.3：各平台入口文件读取行为的事实表（2026-12 核实，附来源），
  与四条不随表变的判据——默认只投一个 host、加 host 的判据是"读不到"而非"有专属格式"、
  内容没有作用域维度时不投平台原生槽、体积预算按平台会读到的全部文件算。
  表会过期，判据不会。
- `DECISIONS.md` D10：两个加载点的职责划分、能力差异、为什么不生成 `CLAUDE.md`
  （Claude Code 有 `CLAUDE.md` 就不再读 `AGENTS.md`，且不报错）、三条触发条件。
- `ROADMAP.md` 欠账 C：平台原生规则槽与作用域，含"先给 schema 加 `scope`，
  再启用 host"的落地顺序。
- 约束里出现作用域字段（`scope` / `paths` / `globs` / `scene` 等）时，
  报错不再只说"未知字段"，而是指回已讨论的扩展点（D10 与欠账 C）——
  让时机到来时 agent 能自己发现该做这件事了。
- 评估用例 `BUDGET-01`：手工建的加载点必须计入体积预算（超限即阻断）。
- 评估用例 `GATE-04`：作用域字段必须拒收并指回 D10 与欠账 C。
- 评估用例 `BOM-01`：规则文件带 UTF-8 BOM 时门禁仍必须看到约束。
  评估器同步新增 `bom:<路径>` 伪步骤，用于把夹具重写成带 BOM 的形式——
  用例源码本身保持干净 UTF-8，否则"文件带 BOM"这件事就藏在夹具里，看不出在测什么。
