# agent-contract

给 agent 用的**工程契约层**。不是 agent，不是 harness。

它解决四件事：agent 读到的事实凭什么可信、约束凭什么要遵守、谁来真的拦着违规、规则什么时候该删。

> 判据与格式的唯一来源是 [CHARTER.md](CHARTER.md)。本文件只讲怎么用。
> 后续路线与已知欠账见 [ROADMAP.md](ROADMAP.md)；为什么这样选见 [DECISIONS.md](DECISIONS.md)。

## 怎么用

```bash
# 1. 在项目里生成项目层骨架
python3 ~/Workspace/agent-contract/cli.py init .agent-contract

# 2. 填 .agent-contract/project.json：adapters 指向真实代码区，checks 登记你的检查插件

# 3. 抽取事实 → 投影到加载点 → 校验
python3 cli.py extract
python3 cli.py project
python3 cli.py check
```

**`root` 指向项目根**，相对配置文件所在目录。项目层放在 `.agent-contract/` 下时填 `..`，
就地放在项目根时填 `.`。加载点按 `root` 解析——填错的话加载点会落进项目层里，
agent 读不到。

路径基准的完整规则见 [CHARTER.md §2](CHARTER.md)。

## 九个命令

| 命令 | 作用 |
|---|---|
| `init <dir>` | 从 `template/` 生成空项目层 |
| `extract` | 调度抽取器，产出 `facts/`（事实的唯一写入路径） |
| `check` | 门禁：漂移 / 双判据 / 执行指向 / 证据 / 知识 / 契约 / 投影 / 受保护路径 / 体积 / 验收 |
| `project` | 真源 → agent 加载点（可同时喂多个 agent） |
| `query <子命令>` | 按需查事实，不把数千条路由读进上下文 |
| `audit` | 退役审计清单（流程见 [AUDIT.md](AUDIT.md)） |
| `retest <ID>` | 删除测试：摘掉一条约束，跑 check 看是否退化 |
| `protect` | 记录受保护路径基线 |
| `selfcheck` | 自检契约层自身：是否出现技术栈标识或领域概念 |

`check` 可加 `--skip a,b` 跳过指定检查模块（`retest` 内部用它在删除测试时跳过投影比对）。

## 三层

```
投影层  .trae/rules、AGENTS.md …     生成物，可随时删
项目层  .agent-contract/             事实 / 台账 / 约束 / 知识 / 插件
契约层  本仓                          判据 / 格式 / 机制 / 空模板
```

依赖单向：投影层 ← 项目层 ← 契约层。契约层不含任何项目名，也不含领域概念。

## 门禁的两半

只验"有没有违反规则"是不够的——所有规则都遵守，测试照样可以全红。

| 半边 | 配置 | 回答 |
|---|---|---|
| 约束 | `rules/` + `check/gate.py` | 有没有做不该做的事 |
| 验收 | `validation.commands` | 做出来的东西对不对 |
| 越界 | `protected.paths` | 有没有动不该动的地方 |

`validation` 跑项目自己的命令（测试 / lint / 类型检查），把退出码与输出尾部落到
`ledger/evidence/validation.json`。`protected` 先由 `cli.py protect` 记一次基线，
之后任何改动都会被报出来：`mode=readonly` 阻断，`mode=evidence` 警告但要求补证据。

两者都在项目层 `project.json` 里声明，契约层只执行、不判断。

## 约束怎么被真的执行

一条约束光有文字没人管，等于没有。每条约束的 `enforcer` 指向一个**项目层检查插件**，
门禁会校验这个指向是真的：

```markdown
## ARCH-03 控制器不得直接访问数据访问层

statement:          控制器只调服务层，不直接访问数据访问层
failure_mode:       绕过服务层校验，写入未经校验的数据
enforcer:           layer_guard（阻断）
retirement_signal:  持久层支持在调用点声明校验后，本约束转为知识
```

插件放在项目层 `checks/` 下，在 `project.json` 的 `checks` 数组登记：

```python
NAME = "layer_guard"
ENFORCES = ["ARCH-03"]           # 本插件负责执行哪些约束

def run(ctx, options):
    """返回 [(level, message)] 或 [(level, message, constraint_id)]。"""
    return [("fail", "控制器直接访问了数据访问层", "ARCH-03")]
```

门禁会阻断三种情况：约束的 `enforcer` 指向未登记的插件、插件没在 `ENFORCES` 声明这条约束、
插件归因到一条不存在的约束。**任一出现，都说明"约束声称有人管，实际没人管"。**

`enforcer: 人工` 表示这条靠人自觉，门禁不要求插件对得上——但也意味着它在删除测试里
永远判"无退化"，退役只能靠人工判断。

## 事实比对

两组事实之间的一致性检查，用配置声明用哪两组、字段叫什么：

```json
"comparisons": [{
  "name": "client-server-routes",
  "left":  { "kind": "api_literals", "scope": "frontend", "path_field": "url" },
  "right": { "kind": "routes", "scope": "backend", "path_field": "path",
             "group_field": "module" },
  "prefix": "api/"
}]
```

机制不内置任何领域知识——换一组事实、换一个领域，机制一行不改。
不一致不阻断，但会落盘成 `ledger/contract-mismatch.json` 台账。

## 投影到多个 agent

真源只有一份，喂给几个 agent 由配置决定：

```json
"projection": {
  "hosts": [
    { "projector": "trae", "sources": [...], "entry_map": {...} },
    { "projector": "single_file", "target": "AGENTS.md", "sources": [...] }
  ]
}
```

每个 host 一份清单，互不干扰。投影器只清理**自己上次写过**的文件，
不会误删加载点目录里其它工具托管的内容。

### 加一个新平台

在 `projectors/` 放一个模块，暴露一个函数：

```python
NAME = "your_platform"

def outputs(ctx, opts):
    """返回 [(加载点绝对路径, 内容), ...]。"""
    return [(dst_path, "内容")]
```

写盘、比对、清理、记账由 `core/project.py` 统一处理——接口越窄，投影层越薄。

### 加一个新技术栈

在 `extractors/` 加一个文件（契约层内置）或项目层放一个（在 `project.json` 的
`extractors` 数组登记）：

```python
NAME = "your_stack"

def extract(ctx):
    """ctx 提供 path()/scope_path()/read()/walk()/rel()/opt()/warn()。
    返回事实文档列表，kind 由你定义，字段名自定。
    """
    return [{"kind": "your_kind", "scope": "backend", "items": [...]}]
```

约束：抽取器只认识技术栈，不认识项目。目录布局全部来自 `ctx.opt()`。

## 事实查询

事实按种类查，不整份读进上下文：

```bash
cli.py query kinds                    # 有哪些事实种类
cli.py query items <kind> [scope]     # 某类事实的全部条目
cli.py query find <kind> <片段>       # 在某类事实里找
cli.py query grep <关键词>            # 全文检索事实层
cli.py query mismatch                 # 两组事实的不一致清单
```

## 沉淀格式

字段的机器可读规范在 `schemas/*.schema.json`，人读的说明在 `schemas/*.md`。
两者都要——Markdown 让人写得下去，JSON Schema 让机器判得准。

校验器是内置的（`core/schema.py`），零第三方依赖。

## 评估

框架自身的回归用例在 `eval/`：

```bash
python3 eval/run.py           # 跑全部用例
python3 eval/run.py --list    # 列出用例
```

每个用例造一个最小项目层，触发一个机制，然后断言结果——断言基于**结构化校验报告**
（`ledger/check-report.json`），不匹配终端文本。

改了判据或加了检查模块，必须有对应用例。见 [eval/cases/README.md](eval/cases/README.md)。

## 已实证的两处坑

写抽取器时踩过，别重犯：

1. **解析前必须去注释。** 否则会把注释掉的代码抽成事实（一次抽出过上百条假条目）。
2. **契约比对必须归一化路径。** 不补前导斜杠会让所有调用被静默跳过，
   然后误报"完全一致"。
