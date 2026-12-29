# agent-contract 契约宪章

> 本文件是本仓唯一的宪法。所有目录、所有判据、所有格式，都以本文件为准。
> 本文件不描述任何具体项目。出现项目名即为越界。

## 0. 这个仓是什么

**不是 agent，不是 harness，不是 prompt 库。**

它是 agent 之外的**工程契约层**：让 agent 每次开场拿到的东西，都可重算、可拒收、可退役。

四个问题，四个答案：

| 问题 | 契约层的答案 |
|---|---|
| agent 说的"这个类有 9 个字段"凭什么信？ | 事实由脚本从源码算出，`facts/` 只有脚本能写 |
| 这条规矩凭什么要遵守，什么时候能删？ | 每条约束必须自带 `failure_mode` 与 `retirement_signal`，缺一拒收 |
| 规则引用的代码早被删了怎么办？ | 证据指针失效即约束失效，门禁报错 |
| **谁来真的拦着不让人违反它？** | `enforcer` 指向一个真实的检查插件，两边对不上就阻断 |

换 agent（Trae / Claude Code / Cursor）不变；换项目只换项目层；换技术栈只加抽取器。

---

## 1. 三层职责

```
投影层  <项目>/.trae/rules、AGENTS.md …      生成物，不手写，可随时删
  ▲ 生成
项目层  <项目>/.agent-contract/              事实 / 台账 / 约束 / 知识 / 插件
  ▲ 被解释
契约层  agent-contract（本仓）                判据 / 格式 / 机制 / 空模板
```

| 层 | 装什么 | 换项目 | 换 agent | 换技术栈 |
|---|---|---|---|---|
| 契约层 | 判据、字段格式、机制代码、空模板、评估用例 | 不变 | 不变 | 不变 |
| 项目层 | `facts/`（脚本产）、`ledger/`（台账）、`rules/`（约束）、`knowledge/`（经验）、`checks/`（插件） | **重写** | 不变 | 不变 |
| 投影层 | `.trae/rules/`、`AGENTS.md` 等加载点 | 重生成 | **换加载点** | 不变 |

**依赖方向单向**：投影层 ← 项目层 ← 契约层。契约层不得出现任何项目名、目录名、技术栈标识、领域概念。

**归属判据（唯一一条）**：

> 换一个项目，这个文件会变吗？会 → 项目层。不会 → 契约层。

判断不了就问第二个问题：换技术栈会变吗？会 → 抽取器（`extractors/`）；不会 → 机制（`core/`、`check/`、`projectors/`）。

### 1.1 六类内容，六个去向

| 内容 | 归属 | 谁能改 | 例子 |
|---|---|---|---|
| 关于代码的**事实** | 项目层 `facts/` | 只有抽取器 | 有数千条路由、某基类有 9 个字段 |
| 运行留下的**台账** | 项目层 `ledger/` | 只有脚本 | 比对不一致清单、投影清单、验收证据 |
| 必须遵守的**约束** | 项目层 `rules/` | agent 或人 | 新增 CRUD 必须继承某统一服务基类 |
| 可能有用但不必遵守的**知识** | 项目层 `knowledge/` | agent 或人 | 某模块历史上为什么绕开缓存 |
| **做成什么样算对** | 项目层 `project.json` 的 `validation` | agent 或人 | 测试、lint 必须绿，结果落 `ledger/evidence/` |
| **哪些地方不许动** | 项目层 `project.json` 的 `protected` | agent 或人 | 第三方代码只读；迁移脚本改动要补说明 |

**这张表划的是权限，不是作者。** 除 `facts/` `ledger/` 外，其余四类都可以由 agent 写、
由人确认，也可以由人写、由 agent 执行。**框架不要求"必须是人写的"**——
它要求的是"写出来的东西必须过同一道门禁"。

前两类是"不许做错"，后四类分别是"必须遵守""读了少走弯路""做对了吗""越界了吗"。
少一类，门禁就只覆盖一半——只有约束没有验证，会出现"所有规则都遵守、测试全红"却照样放行的情况。

**`facts/` 与 `ledger/` 必须分开**：前者是**可重算的**（重跑抽取器必须得到同样结果），
后者是**运行留下的痕迹**（每次跑都可能不同）。混在一起，漂移检查就分不清
"事实变了"与"台账更新了"。

混装是失败的开始。把事实写进 `rules/`，约束就永远对不上代码；把知识写成约束，门禁就会挡住合理改动。

### 1.2 决策给人和 agent，校验只给机器

上表的"谁能改"容易被读成"人写的才算数"。**恰恰相反**——分工是：

- 机器能验证"你写清楚了没有"——字段全不全、指针灵不灵、违规拦不拦得住
- 机器验证不了"你说的这个失败模式是不是真的发生过"——那是判断，写进 `provenance`

**这条分工是本框架能同时被 agent 和人使用的前提。** 若要求"必须人写"，
agent 就永远无法自己沉淀约束，框架退化成"人写、agent 读"的单向文档系统——
那正是它要取代的东西。

### 1.3 加载点：各平台读哪些文件

**这一节是事实记录，不是判据。** 平台行为会变，变了就改这张表。
判据在表下面——判据不随表变。

核实日期：2026-12。来源见每行链接。

| 平台 | 读哪些入口文件 | 备注 |
|---|---|---|
| Trae | `.trae/rules/`（递归，**至多 3 层**）、`AGENTS.md`、`CLAUDE.md`、`CLAUDE.local.md` | 「导入 AGENTS.md」开关（`AI.rules.importAgentsMd`）**当前版本默认已开**，旧版默认关；关掉不报错，只是约束静默失效。原生规则支持四种生效方式，由 frontmatter 决定：`alwaysApply`（每轮都进）/ `globs`（只在匹配文件被触碰时进）/ `description`（由模型判断相关性）/ `scene`（平台专有场景）。**frontmatter 必须空格分隔**——平台的解析器按空格切分键值对，换行分隔会被读成只剩第一个键（`alwaysApply:false\nglobs:x` → 模式退化成 Manual，规则永不激活）。**体积上限**：官方文档写"所有规则合计不超过 32K 字节"；但 2026-12 反编译客户端未找到该常量，实际实现是 `MultiRuleService.getRulesDetails` 里 **1.5 MB** 的累加池，超限置 `isComplete=false` 后**静默丢弃后续规则**。两处说法冲突，**32K 疑为旧版"合并成单个 project_rules.md"时的口径**——未核实，不要当作只约束 `AGENTS.md` 的依据 |
| Claude Code | `CLAUDE.md`、`.claude/CLAUDE.md`、`.claude/rules/*.md` | **只有当工作目录及其所有上级目录都没有 `CLAUDE.md` 时，才回退去读 `AGENTS.md`**（v2.1.277+） |
| Cursor | `.cursor/rules/*.mdc`、`.cursor/rules/*.md`、`.cursorrules` | 同时读根目录 `AGENTS.md` 与 `CLAUDE.md`；规则分 Team / Project / User 三级 |
| GitHub Copilot | `.github/copilot-instructions.md` **或** `AGENTS.md` | 二选一；路径级规则用 `.github/instructions/**/*.instructions.md` |
| Codex | `AGENTS.md` | 沿工作目录路径向上查找 |
| Gemini CLI | `GEMINI.md`，也支持 `AGENTS.md` | |
| VS Code / Copilot CLI | `.github/copilot-instructions.md`、`AGENTS.md` 或 `CLAUDE.md` | 三选一 |

`AGENTS.md` 已是事实标准（[agents.md](https://agents.md/) 列出 30+ 个兼容工具：
Codex、Cursor、Jules、Junie、Copilot、Windsurf、Gemini CLI、VS Code、Zed、Aider、
goose、opencode、Warp、Devin、Factory 等）。

**由此得出四条判据：**

**一、默认只投一个 host。** 单文件型（`AGENTS.md`）。
理由是上表：`AGENTS.md` 已被绝大多数平台读取，为每个平台各投一份，
只会让同一份内容在多处漂移。

**二、加 host 的判据是"读不到"，不是"有专属格式"。**
只有当某个平台**确实不读 `AGENTS.md` 且没有 `AGENTS.md` 的等价入口**时，
才为它单独投影。平台有专属格式（`.mdc` 带 frontmatter）不等于要单独投——
先确认它读不到通用入口。

**三、内容没有作用域维度时，不投平台原生规则槽；有了才投。**
平台原生槽（`.trae/rules/` 之类）的价值在于表达作用域与激活条件
（`globs` / `alwaysApply` / `scene`）。**0.3.0 起约束自带 `scope` 字段**，
所以这条判据的前提已经具备：可以按域投平台原生槽，让"只在改某块代码时才相关"
的约束不必挤进每次都全量注入的合并型入口。**顺序仍是先有内容，再有通道**——
作用域字段先落地，通道后开。

**四、体积预算按"平台会读到的全部文件"算，且按加载点分池。**

平台对规则有总量限制，超了**截断**——被截断的部分不是"没生效"，
是"agent 以为没有这条约束"。所以预算必须包含：

| 计入 | 不计入 |
|---|---|
| `budget.limits[].paths` 里的目录（**递归**）——平台读规则目录是递归的 | `ledger/`——台账不是规则 |
| `budget.limits[].paths` 里的合并型加载点（`AGENTS.md` 之类） | `facts/`——事实按需查，不全量加载 |
| `budget.limits[].paths` 里**平台会读、但框架不生成**的文件（用户手工建的） | `knowledge/`——按 `trigger` 按需查 |

**上限必须按加载点分设，不能一个标量管全部。** 合并型入口一次全量注入，
目录型规则槽只在相关文件被触碰时才带进来，两者额度本来就不同。
一个标量会让小的那个挤死、大的那个放过小的。所以：

```json
"budget": { "limits": [ { "name": "...", "paths": [...], "limit_bytes": N } ] }
```

**每个投影目标都必须被某个 `limits` 条目覆盖**，否则 `check` 阻断。
这条防的是假绿：改了 `projection.target` 却没同步预算，预算就会漏算那个文件、
报"还有富余"，然后平台截断。

**每条参与门禁的约束都必须被至少一个 host 选中**，否则 `check` 阻断。
多 host 分域之后这是最危险的一类静默失效：约束不在任何加载点里，agent 看不到，
而门禁（只管约束本身合不合规）与投影比对（只管投出去的和真源一不一致）都不会报错。

`host-files` 那一类"平台会读、但框架不生成"的文件同样占额度：框架只生成
`AGENTS.md`，但用户可能手工建了 `CLAUDE.md`。它不在投影清单里、不进投影比对，
不把它算进来，预算同样会误报。**不投 ≠ 不计。**

**这些路径与上限都是配置项，不是代码里的常量。** 哪个平台读哪些文件、上限多少
是平台的事实，写死在机制层就等于让机制层认识具体平台——那是 §6 禁止的污染。

判据三的展开（两个加载点的能力差异、触发条件）见
[DECISIONS.md](DECISIONS.md) D10、D11，落地条件见 [ROADMAP.md](ROADMAP.md) 欠账 C。

---

## 2. 路径基准

配置写在项目层的 `project.json`（`cli.py init` 生成）。**路径基准只有两条**：

| 配置项 | 相对谁 |
|---|---|
| `facts_dir` `rules_dir` `knowledge_dir` `ledger_dir` `validation.evidence_dir` `protected.baseline` | **配置文件所在目录**（项目层自己的地盘） |
| `adapters[].root` `projection.targets[].target` `budget.limits[].paths` `validation.commands[].cwd` `protected.paths` | **项目根**（`root` 字段，默认 `.`） |

这样项目层可以整体搬进 `.agent-contract/` 而不影响代码路径，也可以就地放在项目根——机制不用改。

**`contract_version`**：项目层声明它依赖的契约层版本。版本对不上时 `check` 告警——
契约层演进不该静默弄坏已有项目层，版本号是让迁移有地方落脚的锚。

---

## 3. 准入判据：双判据

**一条约束想进门，必须同时回答两个问题。**

```markdown
## ARCH-03 控制器不得直接访问数据访问层

statement:          控制器只调服务层，不直接访问数据访问层
failure_mode:       绕过服务层的校验，写入未经校验的数据；同类校验要在多处重复，漏改一处就出错
enforcer:           layer_guard（阻断）
escalation:         无法用服务层表达时，先在服务层加方法，不改调用方向
retirement_signal:  持久层支持在调用点声明校验后，本约束转为知识
evidence:           src/app/handlers.py#list
provenance:         2026-03 缺陷复盘
```

| 字段 | 必须 | 缺失的后果 |
|---|---|---|
| `statement` | 是 | 不知道要遵守什么 |
| `failure_mode` | **是** | 不知道违反会出什么事 → 无法判断该不该遵守 → **拒收** |
| `retirement_signal` | **是** | 永远删不掉 → 规则只增不减 → **拒收** |
| `evidence` | 否 | 指针失效无人发现 → **告警**，不拒收 |
| `enforcer` | 否 | 缺省视为"人工遵守"（弱，但**无物理执行**） |
| `escalation` | 否 | 缺省视为"不允许例外" |
| `provenance` | 否 | 无法追溯来源 |

**拒收不是警告。** 缺 `failure_mode` 或 `retirement_signal` 的约束，门禁直接失败，
不允许"先合进去以后补"。

理由：没有 `failure_mode` 的约束是偏好，偏好不该占用 agent 的上下文；
没有 `retirement_signal` 的约束是负债，负债会随着时间复利。

`evidence` 不拒收：流程性约束（"提交信息必须写清动机"）没有代码指针可指，
强行要求会把它挡在门外。有指针就写——它是"约束已失效"的发现机制。

**字段名、类型、取值范围以 `schemas/constraint.schema.json` 为准。**
门禁按那份规范校验（`core/schema.py`，零第三方依赖），
所以字段拼错、取值越界都会被拒收——拼错的字段等于没写。

### 3.1 `enforcer`：让"约束有物理执行"这句话为真

一条约束说"必须做什么"，但谁在检查？答案是 `enforcer` 字段指向的一个**项目层检查插件**。

**这不是装饰性文字，门禁会校验它**（`check/enforcer.py`）：

| 检查 | 判定的偏离 | 后果 |
|---|---|---|
| 约束的 `enforcer` 指向的插件**已登记** | 约束声称有人管，实际没人管 | **阻断** |
| 插件的 `ENFORCES` **包含**这条约束 ID | 两边指向不一致，约束实际无人执行 | **阻断** |
| 插件归因的约束 ID **存在** | 插件在报告一件已经没有约束的事 | **阻断** |

**为什么这条必须阻断**：整个框架的价值主张是"约束有物理执行，违反会被拦"。
如果 `enforcer` 可以随便写而不被校验，那这句话就是假的——agent 读到
`enforcer: check/xxx.py` 会以为有检查在跑，实际没有。

`enforcer: 人工` 表示**这条约束没有物理执行器**——门禁不要求插件对得上，
它只能靠"读到这条约束的人或 agent 自觉遵守"。代价是它在删除测试里永远判"无退化"，
退役只能靠判断。这是诚实的选择：物理执行不了，就别假装有。

注意"人工"说的是**有没有机器检查**，不是**这条约束是谁写的**。
一条由 agent 提出的约束照样可以标 `人工`（表示没写插件），
一条由人写的约束也可以标一个插件名（有机器兜底）。
`enforcer` 描述的是执行方式，不是作者。

### 3.2 插件协议

项目层 `checks/` 下的一个 .py 文件，在 `project.json` 的 `checks` 数组里登记：

```python
NAME = "custom_sql"              # 约束的 enforcer 字段引用它
ENFORCES = ["CRUD-03"]           # 本插件负责执行哪些约束

def run(ctx, options):
    """返回 [(level, message)] 或 [(level, message, constraint_id)]。

    level ∈ {"fail", "warn", "ok"}。
    第三个元素（约束 ID）表示这条发现归因于该约束——
    门禁据此验证"谁在管这件事"，删除测试据此判断这条约束是否还在拦真实问题。
    """
```

**归因是可选的，但强烈建议给**：不归因的发现无法回答"这条约束还有用吗"，
删除测试就只能靠数问题总数——那会把框架自己的记账当成退化。

---

## 4. 退役判据

一条约束在以下任一情况出现时**必须**退役，不允许"留着也不碍事"：

1. **`retirement_signal` 命中** —— 写约束时就约好的条件成立
2. **证据指针失效** —— `evidence` 指向的类/成员/文件已不存在
3. **失效预防** —— 没有 `enforcer` 的约束连续两个季度无人违反且无人引用
4. **被更强约束覆盖** —— 同一 `failure_mode` 已有更严格的约束

退役动作由单一入口 `agentc retire <ID> --apply` 执行（流程见 `AUDIT.md`，
实现依据见 `docs/retirement-loop.md`）：它必须完成删除规则、写退役记录、
重投影加载点与终检；任一步失败就回滚。不得只删文档不验证，
那会让门禁失去意义。`check` 会检测“约束或知识消失但没有退役记录”的静默删除并阻断。

**删除测试（`cli.py retest <ID>` / `agentc retire <ID>` 干跑）是退役判定的机械执行。**
它在临时副本上摘掉约束，不改真源；判据是两条：

| 判据 | 含义 |
|---|---|
| **它在拦真实问题** | 本次 `check` 中它的 `enforcer` 确实拦下了东西 → **退化，不可退役** |
| **别人依赖它** | 摘掉它之后，别处的阻断/警告变多 → **退化，不可退役** |

只有"既不产生信号、也没人依赖"才是退役候选。
注意只认 `kind=enforce` 的发现（有人违反了它），不认 `kind=defect`（它自己写得不好）——
一条自己字段写错的约束，不该因为"摘掉它报错变少"而被判成有用。

**物理执行的真伪由负样例自检（`agentc selftest`）证明。** 带机器执行器的约束
必须提供 `SELFTEST` 负样例（目标约束在该夹具上必须报 `fail`）；无法提供时
须用 `NO_SELFTEST` 写明原因，计入 `audit` 的“物理执行未验证”。新写或修改的
机器执行约束在 `check` 时必须通过自检（首跑基线视为存量，不追溯拦截）；
**插件内容变化同样触发自检要求**，未通过时保持挂起，不能靠重复 `check` 绕过。

**知识条目的 `expires` 过期在 `check` 中告警**，不再只出现在审计清单；
过期知识可用 `agentc retire <ID|主题>` 退役并写入同一份退役记录
（`"target": "knowledge"`）。知识台账（`ledger/knowledge.json`、
`ledger/knowledge-changes.jsonl`）记录状态与变更，并对无退役记录的消失阻断；
不度量知识读取次数（无法可靠观测）。

**退役记录只追加、不可改写**（`ledger/retirements.jsonl`）：每条记录包含触发依据、
人工确认人、删除前后计数、规则哈希与删除内容；`check` 每次向
`ledger/check-history.jsonl` 追加评估摘要，并在 `ledger/constraints.json`
维护评估次数与命中历史，使“连续两季无人违反”可被实际度量。

---

## 5. 沉淀格式

五类内容，四份机器可读规范，都在 `schemas/`：

| 内容 | 机器可读规范 | 人读的说明 | 校验 |
|---|---|---|---|
| 约束 | `schemas/constraint.schema.json` | `schemas/constraint.md` | `check/gate.py`，拒收 |
| 知识 | `schemas/knowledge-entry.schema.json` | `schemas/knowledge-entry.md` | `check/knowledge.py`，告警 |
| 验收命令 | `schemas/validation-command.schema.json` | — | `check/validation.py`，拒收 |
| 证据记录 | `schemas/evidence-record.schema.json` | — | `check/validation.py`，拒收 |
| 证据指针 | — | `schemas/evidence.md` | `check/evidence.py` 解析 |

**为什么沉淀格式用 Markdown 而不是 YAML/JSON**：沉淀是给人看、给 agent 读的，
不是给程序存库的。Markdown 加固定的字段行，机器能解析，人也能直接读，且 diff 可读。

**为什么同时有 JSON Schema**：Markdown 说的是"怎么写"，JSON Schema 说的是"合法的是什么"。
前者让人写得下去，后者让机器判得准。两者都要——
只有 Markdown，字段拼错只能靠人发现；只有 JSON Schema，"写一条规则"会从 30 秒变成 5 分钟，
结果是没人写。

**校验器是内置的**（`core/schema.py`），不引第三方依赖：契约层多一个依赖
就多一处版本冲突与供应链风险。只实现用到的子集，新增关键字是显式、可审的。

---

## 6. 禁止事项

| 禁止 | 原因 |
|---|---|
| 手写 `facts/` 里的内容 | 手写事实必然漂移，门禁会长期报错 |
| 契约层出现项目名 / 技术栈标识 | 一旦出现，换项目就得改机制层，分层即失效 |
| 修改被当作事实来源的代码仓 | 框架只读项目。发现项目缺陷只记录、不擅自修 |
| 为"让某个项目通过"而放宽双判据 | 那是项目层该解决的问题 |
| 把事实写进 `rules/` | 事实会随代码变，约束不会。混装导致门禁永远红 |
| 规则只增不删 | 见 §4 |
| `enforcer` 写一个不存在的插件 | 声称有人管实际没人管，`enforcer` 沦为装饰 |
| 把台账写进 `facts/` | 台账每次跑都变，混进去漂移检查就分不清"事实变了"与"台账更新了" |
| 手工改框架生成的加载点 | 加载点是生成物，手改后下一次 `check` 必然报"与真源不一致"，改了也留不住 |
| 在 `budget` 里漏报平台会读的加载点 | 漏报会让预算报"还有富余"，然后平台按真实额度静默截断——被截断的约束等于不存在 |

**这条禁令哪部分是机械检查的**，必须说清，否则它就是口号：

| 范围 | 检查方式 |
|---|---|
| `core/` `check/` `projectors/` `schemas/` 里的技术栈标识 | `cli.py selfcheck`，命中即退出码 1 |
| `core/` `check/` `projectors/` 里的**领域概念**（前端/后端、路由、接口字面量） | `cli.py selfcheck`，命中即退出码 1 |
| `enforcer` 指向的插件是否存在、两边是否一致 | `check/enforcer.py`，命中即阻断 |
| 字段是否合法（拼错、类型错、取值越界） | `check/gate.py` + `check/knowledge.py`，按 schema 拒收 |
| 项目名 | 无法通用检查（机制层不知道任何项目叫什么），靠评审与 `init` 时的目视 |
| `extractors/` | 豁免。它的本职就是认识某个技术栈，没有栈名反而写不出来 |
| `template/` | 豁免。它必须按名字引用抽取器（`"name": "java_spring"`） |

文档也豁免：README 需要列出有哪些抽取器，名字必须出现。代码不能沾栈，文档可以。

**为什么连领域概念也要禁**：机制层一旦内置"前端调用对应后端路由"这类判断，
换一种技术形态就得改核心代码——这正是"契约层不依赖任何项目"的反面。
领域知识只能出现在三处：抽取器（认识技术栈）、项目层配置（声明项目事实）、
项目层插件（项目自己的检查）。

---

## 7. 目录地图

```
agent-contract/
├── CHARTER.md              本文件：判据与格式的唯一来源
├── AUDIT.md                退役审计清单（流程，非脚本）
├── README.md               怎么用
├── ROADMAP.md              实施路线、已知欠账、要跟踪的外部信号（不是判据）
├── DECISIONS.md            架构决策记录：为什么这样选（不是判据）
├── cli.py                  唯一入口，十个子命令：
│                               init / extract / check / project / query
│                               audit / retest / protect / selfcheck / version
├── console.py              输出编码：把 stdout/stderr 切成 UTF-8（跨平台运行时基础设施）
├── installer.py            安装：快照到 <安装根>/versions/<版本>，配 PATH（幂等）
├── install.sh              安装的 POSIX 薄壳（sh）——逻辑全在 installer.py
├── install.cmd             安装的 Windows 薄壳（cmd）——逻辑全在 installer.py
├── shell/                  版本调度入口
│   ├── agentc.py           唯一实现：按项目 contract_version 选版本，再透传 cli.py
│   ├── kit.py              安装与调度共用的零件（复制/版本/克隆/PATH/状态文件）
│   ├── agentc              POSIX 薄壳（sh）
│   └── agentc.cmd          Windows 薄壳（cmd）
├── core/                   机制：不认项目、不认技术栈、不认领域
│   ├── context.py          上下文、报告、事实加载、文件清单规则、约束索引
│   ├── extract.py          调度抽取器，产出统一事实
│   ├── plugins.py          项目层检查插件的加载与归因
│   ├── project.py          投影的写盘、比对、清理、记账
│   ├── query.py            按需取事实，不灌上下文（按 kind 查）
│   └── schema.py           内置 JSON Schema 校验器（零依赖）
├── extractors/             技术栈 → 事实（横切，不独立成层）
├── projectors/             真源 → 各 agent 加载点（薄、可丢弃）
│   ├── registry.py         按配置挑选，可同时多个 host
│   ├── trae.py             目录型：每个源文件一个加载点
│   └── single_file.py      单文件型：多个源合并一个加载点
├── check/                  gate / enforcer / evidence / knowledge / drift /
│                           contract / projection / protected / budget /
│                           validation / selfcheck
├── schemas/                四份机器可读规范 + 三份人读说明
├── eval/                   框架自身的回归用例（cases/ + run.py）
├── template/               空项目骨架（不含任何具体项目内容）
```

**安装与版本调度不属于契约层判据**，它只是让框架能被多个项目共用：
`installer.py` 把一份 clone（某个 tag / 分支 / 提交）快照成不可变版本目录，
`shell/agentc.py` 按项目声明的 `contract_version` 选版本。版本号只写在
`core/context.py` 的 `CONTRACT_VERSION` 一处，由 `cli.py version` 输出，
安装器与 `agentc` 都读它——**不允许 tag / 文档 / 代码三处各写一份**。

**安装与调度的逻辑只有一份，平台差异只在薄壳里。** `install.sh`（sh）与
`install.cmd`（cmd）都是薄壳，`shell/agentc` 与 `shell/agentc.cmd` 也是——
壳里不许有逻辑，否则 Windows 上没有 `/bin/sh`，那份逻辑就等于不存在。
路径基准也统一：事实与投影里的相对路径一律用 `/`，与平台无关。

**输出基准也统一：所有入口的 stdout/stderr 一律 UTF-8。** stdout 是管道时
Python 按**系统 locale 编码**输出（Windows 英文环境是 cp1252），打印中文会抛
`UnicodeEncodeError`——命令不是失败，是根本没跑完。`console.py` 把这件事
收在一处：每个入口在任何 print 之前调用它，且它同时设 `PYTHONIOENCODING`，
让子进程（新解释器，各自按 locale 重新决定编码）也用 UTF-8。

**版本目录名必须等于该份代码声明的版本。** `versions/0.2.0` 这个名字的全部意义是
"这份代码的行为就是 0.2.0"；tag 与 `CONTRACT_VERSION` 对不上时，安装器直接拒绝。
用户界面上只有版本号（`agentc install 0.2.0`），远端地址在首次安装时记入
`~/.agent-contract/config`，不要求每次输入。

**`extractors/` 不是一层。** 它只是"事实的唯一产出口"。
新接一个技术栈 = 加一个文件，契约层其它地方一行不改。
项目自己需要的抽取器可以放在项目层，在 `project.json` 的 `extractors` 数组里登记——
项目语义属于项目层。

**机制层不认识具体事实的种类。** `query` 按 kind 查，不认 `routes`/`api_literals` 这类具体名字；
事实比对由项目层配置声明用哪两组、字段叫什么。领域知识只能出现在抽取器与项目层配置里。

**`facts/` 只有抽取器能写，人不能写。** 其余产物一律进 `ledger/`：
比对不一致台账、投影清单、受保护基线、验收证据、校验报告。
漂移检查只认"带 adapter 与 schema_version 的那批"是重算事实。

**`eval/` 是本层的回归夹具。** 每加一个检查模块或改一条判据，
都要有一个用例证明它成立——用例写在 `eval/cases/`，`python3 eval/run.py` 跑全部。
没有用例的改动等于没被验证过。

---

## 8. 本层如何演进

契约层变更条件，只有两条：

1. 某个判据在**两个以上无关项目**上被证明有害
2. 沉淀格式导致**写了没人用**（当前架构无法可靠观测知识读取/使用，暂不作为自动判据，仅作人工评审事项；待具备宿主级读取观测后再定义度量口径）

变更要求：写明旧判据错在哪、新判据解决什么、对项目层是否产生迁移负担。

**不允许**因为"某个项目不好办"而修改本层。项目不好办，是项目层配置不够，或该退役。

**每一条新判据必须先有一个评估用例证明它成立**（`eval/cases/`）。
用例必须能失败——先确认它在机制没生效时是红的，再确认修好后是绿的。
一个永远绿的用例不比没有用例更安全，它只是占位。
