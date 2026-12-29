# AGENTS.md

> 本仓库是 **agent-contract 的契约层本体**（外部工程契约层工具）。本仓**不应用自举**：没有 `.agent-contract/` 项目层，本文件是**人工维护**的入口索引，不是投影层生成物，不参与任何门禁。
> 目标项目里的 `AGENTS.md` 才是 `cli.py project` 生成的投影产物、禁止手改——两者含义不同，不要混淆。

本文件只做入口与红线索引：**不复制规则正文**，具体判据、流程一律以对应文档为唯一来源。

## 文档地图

| 想了解 | 看 |
|---|---|
| 装、跑通、日常命令 | [README.md](README.md) |
| 判据、格式、禁止事项的**唯一来源** | [CHARTER.md](CHARTER.md) |
| 怎么改、改完跑什么、文档分工 | [CONTRIBUTING.md](CONTRIBUTING.md) |
| 为什么这样选 | [DECISIONS.md](DECISIONS.md) |
| 后续路线与已知欠账 | [ROADMAP.md](ROADMAP.md) |
| 退役审计流程 | [AUDIT.md](AUDIT.md) |
| 操作细节（版本调度、退役闭环等） | [docs/](docs/) |
| 字段与格式的 schema | [schemas/](schemas/) |
| 判据用例写法 | [eval/cases/README.md](eval/cases/README.md) |

改动涉及判据时：**先改 `CHARTER.md`，再让代码与 `README.md` 跟着改**，不要反过来。

## 红线

- **契约层不得出现项目名、技术栈标识、领域概念**（`core/` `check/` `projectors/` `schemas/` `cli.py`）；`python cli.py selfcheck` 会机械校验，命中即失败。
- **不得伪造 `failure_mode`**，也不得为让某个项目通过而**放宽双判据**——两条都是让门禁变成形式，而这套框架的全部价值就在于门禁不是形式。
- **改判据 / 检查模块 / schema**（`check/` `core/` `schemas/`）必须**同提交**在 `eval/cases/` 加对应用例，否则不合并（CHARTER §8）。
- **改安装器或版本调度**（`installer.py` `shell/`）必须**同提交**在 `eval/install_cases.py` 加用例。
- **依赖方向单向**：投影层 ← 项目层 ← 契约层。机制层不认识任何具体项目或平台。
- **抽取器**（`extractors/`）只认技术栈、不认项目，项目相关的全部走 `ctx.opt()`；**投影器**（`projectors/`）只暴露 `NAME` 与 `outputs(ctx, opts)`，写盘与记账交给 `core/project.py`。
- **版本号只写在 `core/context.py` 的 `CONTRACT_VERSION` 一处**。发布时 git tag 必须与它完全一致，不一致安装器会拒绝安装，这是故意的。
- 本仓内手工维护的事实层 / 投影层产物（针对目标项目时）禁止手改，一律由 `extract` / `project` 生成。

## 本仓专属注意

- **本仓内一律用 `python cli.py <子命令>`**（POSIX `python3`，Windows `py -3`）。`agentc` 执行的是已安装的版本快照，看不到工作区改动，用它验证本仓改动是假绿。
- 改完必须三条都过（CI 在 3.8 / 3.12、Ubuntu / macOS / Windows 上各跑一遍）：

```bash
python cli.py selfcheck          # 契约层自身：无技术栈标识、无领域概念
python eval/run.py               # 判据用例
python eval/install_cases.py     # 安装与版本调度用例
```

- 不要把「跑一遍全量 check」当仪式：不需要编译/验证文档或规则以外的改动时，按上面对应入口验证即可。

## 提交与发布

- 提交信息沿用仓库风格：`docs:` / `feat:` / `fix:` / `chore:` / `ci:`，一句话说清**做了什么**，正文写**为什么**；不要一个提交混入无关改动。
- 发布新版本：改 `core/context.py` 的 `CONTRACT_VERSION` → 更新 [CHANGELOG.md](CHANGELOG.md) → `git tag v<版本> && git push --tags`。
