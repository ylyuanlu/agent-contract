# 参与贡献

> 判据与格式的唯一来源是 [CHARTER.md](CHARTER.md)。本文件只讲怎么改、怎么验证。

## 环境

只需要 Python ≥ 3.8。框架**零第三方依赖**，不用 `pip install` 任何东西。

```bash
git clone git@github.com:ylyuanlu/agent-contract.git
cd agent-contract
```

## 改完必须跑

```bash
python cli.py selfcheck          # 契约层自身：不得出现技术栈标识或领域概念
python eval/run.py               # 判据用例
python eval/install_cases.py     # 安装与版本调度用例
```

三条都要过，CI 会在 3.8 / 3.12、Ubuntu / macOS / Windows 上各跑一遍。
Windows 上把 `python` 换成 `py -3`，POSIX 上换成 `python3`。

## 加东西时的规矩

| 改了什么 | 必须同时做的事 |
|---|---|
| 判据、检查模块（`check/` `core/` `schemas/`） | 在 `eval/cases/` 加对应用例，否则不合并（CHARTER §8） |
| 安装器或版本调度（`installer.py` `shell/`） | 在 `eval/install_cases.py` 加用例 |
| 抽取器（`extractors/`） | 只认技术栈、不认项目；项目相关的全部走 `ctx.opt()` |
| 投影器（`projectors/`） | 只暴露 `NAME` 与 `outputs(ctx, opts)`，写盘与记账交给 `core/project.py` |

**不要为了过门禁伪造 `failure_mode`，也不要为让某个项目通过而放宽双判据。**
两者都让门禁变成形式，而这套框架的全部价值就在于门禁不是形式。

## 文档分工

| 文件 | 写什么 |
|---|---|
| `README.md` | 落地页：装、跑通、日常用什么命令 |
| `CHARTER.md` | 判据、格式、禁止事项（唯一来源） |
| `DECISIONS.md` | 为什么这样选 |
| `ROADMAP.md` | 后续路线与已知欠账 |
| `AUDIT.md` | 退役审计流程 |
| `docs/` | README 放不下的操作细节（如版本调度） |

改动涉及判据时，先改 `CHARTER.md`，再让代码与 `README.md` 跟着改——不要反过来。

## 提交信息

沿用仓库现有风格：`docs:` / `feat:` / `fix:` / `chore:` / `ci:`，
一句话说清**做了什么**，正文写**为什么**。不要一个提交里混入无关改动。

## 发布新版本

1. 改 [core/context.py](core/context.py) 的 `CONTRACT_VERSION`（版本号只写在这一处）；
2. 更新 [CHANGELOG.md](CHANGELOG.md)；
3. 打 tag 并推送：`git tag v<版本> && git push --tags`。

tag 与 `CONTRACT_VERSION` 不一致时安装器会拒绝安装，这是故意的——
`versions/<版本>` 这个目录名的全部意义就是"这份代码的行为就是那个版本"。
