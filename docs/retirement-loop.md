# 退役闭环实施说明

> **状态：机制已实现，并已在真实项目中完成一次完整退役验收（2026-12-29）。**
> 代码与 eval 用例已落地（RL-01～RL-20 全绿），随 0.4.0 发布。
> 判据来源仍是 [CHARTER.md](../CHARTER.md) §4，审计流程见 [AUDIT.md](../AUDIT.md)；
> 本文既是设计依据，也记录实现时的最终口径（与初稿的差异见各节）。
> 退役闭环之后继续补闭环治理的原始方案与剩余项见
> [docs/closed-loop-plan.md](closed-loop-plan.md)。

## 1. 现状与缺口

当前退役机制只有零件，没有闭环：

| 缺口 | 现状 | 后果 |
|---|---|---|
| 无历史 | `check` 每次覆盖 `ledger/check-report.json`（`cli.py` `_report_path`/`_write_report`） | CHARTER §4 第 3 条“连续两季无人违反”不可度量 |
| 判定只看当前一跑 | `retest` 的 `enforce` 判据来自本次 `check` 报告 | 有效约束平时合规、命中为 0，会被判“无退化”而误提退役 |
| 信号不可评估 | `retirement_signal` 只是自由文本，门禁只校验非空 | 命中无人发现、无人记录 |
| 无候选发现 | `audit` 只列缺字段、无 `enforcer`、知识过期等形式缺陷 | 不产出“退役候选” |
| 无单一入口与留痕 | 删除靠手改或 `retest --keep`，没有退役记录 | 无法区分“故意退役”与“误删/漏写” |
| 物理执行未验证 | 门禁只验 `enforcer` 指向一致，空壳插件（永远返回 ok）也能过 | “有物理执行”可能只是声明 |
| 闭环无验收 | `eval/cases/` 没有覆盖完整退役链路 | 无法证明机制可用；ROADMAP 首轮验证第 3 条未兑现 |

## 2. 目标与验收标准

**闭环定义：**

```
候选发现（历史数据/证据失效/人工判断）
  → 干跑删除测试（不动真源）
  → 人工确认（AI 只可提候选）
  → 单一入口执行退役（删除 + 写记录 + 重投影 + 终检，事务化）
  → 可审计、可回溯、不可静默删除
```

**验收标准（全部满足才算闭环落地）：**

1. 真实项目里至少有一条约束经 `agentc retire` 完成退役：先有候选/触发依据，
   有删除测试结果，有退役记录，有重新投影，终检通过；
2. 静默删除（规则块消失但无退役记录、无人工确认）会被 `check` 阻断；
3. 每条带机器执行器的约束都有负样例自检，或明确登记为“物理执行未验证”；
4. 新增的 eval 用例全部通过（见 §8）；
5. 文档表述与实际能力一致：未完成真实退役前，不得声称“退役闭环已验证”。

**非目标：**

- 不自动裁决所有 `retirement_signal`：语义判断仍归人，机器只负责可计算的候选与证据；
- 不做工作流平台、不做审批系统集成；
- 不推倒 `CHARTER` §4 的判据，只补实现与记录。

## 3. 借鉴的治理原则

来自 `~/Workspace/fde-minimal-loop` 的已验证做法（仅借鉴原则，不复制其交付物结构）：

1. **证据只追加、不改写历史**：复核另存，台账记事件，来源可双向追溯；
2. **双向回归门禁**：好样例不误杀、坏样例必抓；每条判据必须有负样例，否则视为“无法证明能抓错”；
3. **状态变更单一入口**：一个命令完成门禁、版本/台账、来源记录等全部副作用，不靠人记得补步骤；
4. **不变量硬编码、不可绕过**：覆盖率/必填项写进门禁，没有跳过开关；
5. **AI 起草、人裁决**：AI 可发现候选、跑干跑，正式状态变更需人工确认并留痕。

## 4. 数据模型

全部位于项目层 `.agent-contract/ledger/`，不进入契约层全局目录。

### 4.1 `constraints.json`（状态索引，机器维护）

作用：快速回答“当前有哪些约束、上次评估何时、是否曾拦过真实问题”，并用于识别静默删除。

```json
{
  "schema": 1,
  "updated_at": "2026-12-29T...",
  "constraints": {
    "API-03": {
      "file": "rules/api.md",
      "sha256": "<规则块或文件的哈希>",
      "first_seen": "2026-12-29T...",
      "last_evaluated": "2026-12-29T...",
      "evaluation_count": 12,
      "enforce_total": 0,
      "last_enforce_at": null,
      "status": "active",
      "retired_at": null
    }
  }
}
```

### 4.2 `check-history.jsonl`（只追加）

`check` 每次运行追加一行，记录本次运行摘要与命中 `enforce` 的约束 ID，
不重写旧行：

```json
{"at":"2026-12-29T...","fail":0,"warn":1,"enforce":[],"contract":"0.4.0"}
```

用途：审计回溯、计算“连续两季无 `enforce`”、证明退役时点的前后状态。
`check-report.json` 继续保留作为最近一次结构化报告（兼容 `retest` 与现有工具），
但不再是唯一历史。

### 4.3 `retirements.jsonl`（只追加，只能由 `retire` 写入）

一条退役记录 = 一次不可变事件：

```json
{
  "id": "API-03",
  "at": "2026-12-29T...",
  "trigger": "evidence_invalid|signal_hit|no_enforce_2q|covered_by|human",
  "trigger_detail": "evidence 指向 src/app/x.py 已不存在",
  "approved_by": "human:yuanlu",
  "rule_file": "rules/api.md",
  "rule_sha256": "<删除前哈希>",
  "removed_content": "<被删除块原文，便于回溯与恢复>",
  "before": {"fail": 2, "warn": 1},
  "after": {"fail": 2, "warn": 1},
  "negative_fixture": "pass|missing|n/a",
  "report_ref": "ledger/check-report.json"
}
```

约束：`trigger`、`approved_by`、`before/after`、`rule_sha256`、`at` 必填；
无人工确认的记录不被接受。是否纳入 git 跟踪：`constraints.json`、
`retirements.jsonl` 建议随项目提交；`check-history.jsonl` 默认提交（体积大时可裁剪，
但保留 `enforce` 命中记录与退役时点附近的记录）。

### 4.4 `retirement-candidates.json`（`audit` 产物，可重建）

派生文件，允许覆盖，不入提交基线要求。字段见 §5.3。

### 4.5 `knowledge.json` / `knowledge-changes.jsonl`（知识台账）

- `knowledge.json`：知识状态索引（`status: active|missing|retired`、`first_seen`、
  `last_evaluated`、`evaluation_count`、`sha256`、`expires`），机器维护；
- `knowledge-changes.jsonl`：知识新增/修改/恢复事件（含 `provenance`），只追加；
- `check` 对照上一版状态索引与 `retirements.jsonl`：知识条目消失但没有
  `"target": "knowledge"` 的退役记录 → 阻断（未走退役流程）；首跑仅建基线；
- 知识不度量读取次数：当前架构无法可靠观测 agent 直接读文件（见 ROADMAP 欠账 J）。

## 5. 命令与流程

### 5.1 `agentc check`

在现有检查完成后追加：

1. 向 `check-history.jsonl` 追加一行运行摘要与 `enforce` 约束列表；
2. 更新 `constraints.json`：首次出现的约束记 `first_seen`；已有约束更新
   `last_evaluated`、`evaluation_count`、`enforce_total`、`last_enforce_at`；
3. **静默删除检测**：比较上一次的 active 约束集合与当前集合；若有约束消失，
   但 `retirements.jsonl` 中没有对应 ID 的退役记录（或文件被整体删除），
   记一条 `kind=defect` 的阻断（或按既有等级约定阻断），提示
   “未走退役流程”。若存在记录，则把状态标为 `retired`。
   已有项目首跑此版本时：仅建档，不追溯报错；从第二次 check 起生效。
4. 同步知识台账（`knowledge.json`、`knowledge-changes.jsonl`）：同样的静默删除检测
   （按 `"target": "knowledge"` 的退役记录匹配）与新增/修改/恢复留痕；
   首跑仅建基线。

### 5.2 负样例与 `agentc selftest`（补“物理执行未验证”）

给每条带机器执行器的约束提供**负样例夹具**：一个最小项目目录/上下文，
使该 `enforcer` 插件必然报出 `fail`；同时要求既有正样例（合规基线）不报错。

声明方式（实现采用插件文件声明，即原方案 B）：

```python
SELFTEST = {
    "negative": "checks/fixtures/bad",   # 相对项目层配置目录；必须触发目标约束的 fail
    "positive": "checks/fixtures/good",  # 可选：合规基线不得报 fail
    "constraint": "API-01",              # 多约束插件必须指定；单约束可省略
    "options": {...},                    # 可选：覆盖 project.json 的 options
}
# 或显式承认未验证：
NO_SELFTEST = "<原因>"
```

负样例目录被当作一个最小 project_root 传给插件；自检会把 `config_dir`
换成与夹具不重叠的占位路径，避免“跳过配置目录”的插件扫不到夹具。

`agentc selftest` 行为：

1. 对每个有 `enforcer` 的约束运行对应负样例，要求目标约束出现 `fail`；
2. 对正样例（干净基线）运行，要求全部通过（无 `enforce`）；
3. 插件未提供负样例且未声明原因 → 判失败（“无法证明能抓错”）；
4. 输出每条约束的验证状态，供 `audit` 与退役判定使用；
5. 新写/修改的约束必须先通过 `selftest`；**插件内容变化同样触发**（插件哈希存入
   `constraints.json` 的 `plugins` 段）；未通过时 `pending_selftest` 挂起，后续
   `check` 继续阻断，直到自检通过；误删后原样恢复的存量约束不触发；
   存量约束按 §7 过渡，不一次性阻断；
6. `retire` 联动修改插件 `ENFORCES` 时会把新哈希记为已接受（人工确认过的退役动作）。

这一机制同时解决两个老问题：

- 规则“有没有用”不再依赖当前仓库刚好有人违规，负样例随时可重放；
- 空壳插件无法通过负样例，物理执行从“指向一致”升级为“确实会拦”。

### 5.3 `agentc audit`

在现有五类形式清单之外，聚合生成 `retirement-candidates.json`：

| 候选来源 | 判定方式 |
|---|---|
| 证据指针失效 | 来自最近一次 `check-report.json` 的 `[evidence]` 发现 |
| 连续两季无 `enforce` | `constraints.json` 中 `first_seen` 距今 ≥ 两个季度且 `enforce_total == 0`；期间无评估记录则标“数据不足” |
| 无 `enforcer`（失效预防） | 沿用现有清单，并要求满足上述季度条件才进候选 |
| 物理执行未验证 | 来自 `selftest`：未提供负样例或负样例未抓住 |
| `retirement_signal` 命中 | **不自动判定**；由人/agent 观察后通过 `agentc retire <ID> --trigger signal_hit --detail ...` 发起，`audit` 只列“可人工判断”提示 |
| 被更强约束覆盖 | 仍归人工判断；`audit` 不做语义检测 |

`audit` 依旧**只出清单、不修改规则文件**（只写派生文件
`ledger/retirement-candidates.json`）。后期扩展的审计字段：
`knowledge_candidates`（过期知识）、`enforce_stats`（命中统计）、
`escalation_rules`（例外汇总）、`missing_provenance`（缺来源）、
重复 `statement` / `failure_mode` 候选；`--fail-on-candidates` 供 CI，
有约束候选或过期知识候选时退出码 1。

### 5.4 `retest` 改造

实现版本：

1. **只读干跑**：在临时目录复制 `rules/` 后删除目标块，用副本跑校验；
   不改真源规则、不写台账、不覆盖 `check-report.json`；
2. 内部跳过 `projection` 与 `drift`（删除测试与二者无关，且 `drift` 有写事实层的副作用）；
3. 判据沿用“正在拦真实问题（本次 `enforce > 0`）”与“摘掉后别处阻断/警告变多”；
   输出“退化”或“退役候选”；
4. `retest --keep` 保留为兼容别名，内部委托给 `retire --apply`（需人工确认），不再直接裸删。

### 5.5 `agentc retire <ID>`

实现口径（与初稿的差异已标注）：

```
1. 默认干跑：只读删除测试 + 负样例状态 + 触发依据，不改任何文件
2. --apply 前置条件：
   - 删除测试不得判退化；
   - 必须提供 --approved-by <确认人>；非交互环境还必须加 --yes；
   - 触发类型合法：evidence_invalid | signal_hit | no_enforce_2q | covered_by | human
3. 机器执行器的联动清理：
   - 若约束由插件执行，自动从其 ENFORCES = [...] 列表字面量移除该 ID；
   - 无法安全解析列表字面量时拒绝退役，要求先手工处理（不猜着改坏插件）
4. 事务：快照规则文件、插件文件、台账与报告 → 删除约束块/空文件 →
   追加 retirements.jsonl 记录 → 重新投影 → 跑最终 check（--skip drift）
   - 终检要求退出码 0，且报告中不再出现该约束的问题——门禁须为绿；
   - 任一步失败：恢复全部快照并再次重投影，返回非零
5. 成功后由 check 的台账同步把 constraints.json 中该约束标为 retired；
   直接 retire（此前没有基线）也会补一条 retired 记录
```

退役记录最终字段：`id`、`at`、`trigger`、`trigger_detail`、`approved_by`、
`rule_file`、`rule_sha256`、`removed_content`、`removed_file`、`before`、`after`、
`negative_fixture`（`pass|missing|n/a`）、`report_ref`、`related_changes`。

`retire --apply` 是唯一的规则删除写盘入口；手工删除会被 §5.1 检测。
终检要求门禁全绿是最终取舍：项目本身已有阻断时先修绿再退役，避免把
既有问题算到退役头上。

## 6. 硬不变量（写进代码，不做配置开关）

1. 每条约束必须有非空 `retirement_signal`（沿用现有门禁）；
2. 每条带机器执行器的约束必须有负样例，或显式登记“未验证”并进入 `audit` 清单；
3. 任何约束或知识从状态索引的 active 集合消失，必须有对应的
   `retirements.jsonl` 记录（知识记录带 `"target": "knowledge"`），否则 `check` 阻断；
4. 退役记录必须包含触发依据、人工确认人、前后计数、规则哈希与删除内容；
5. `retire --apply` 必须完成“删规则 + 写记录 + 重投影 + 终检”全部动作，
   不允许只删文件不投影；失败必须回滚。

## 7. 迁移与兼容

- **存量项目**：升级后第一次 `check` 仅建立 `constraints.json` 与历史基线，
  不因历史无记录报错；从下一次 check 起启用静默删除检测；
- **存量负样例缺失**：不一次性阻断，先进入 `audit` 的“物理执行未验证”清单；
  新写或修改约束时必须补齐；待第二个项目验证后，再决定是否对存量强制阻断；
- **`retest --keep`**：保留命令与提示，转调 `retire --apply`；
- **历史不可回填**：“连续两季”从升级时开始累计，不假装有过去的记录；
- **版本与文档**：能力落地时按语义化版本升 minor 并更新 CHANGELOG、ROADMAP、
  AUDIT、CHARTER §4 的引用说明；facts 格式不变。

## 8. Eval 用例清单（已全部补齐）

实施状态：RL-01～RL-20 已落地并通过；全套 eval 覆盖（详见 CHANGELOG）。

| 用例 | 断言 |
|---|---|
| RL-01 | `check` 追加 `check-history.jsonl` 并正确更新 `constraints.json` 计数与时间 |
| RL-02 | 手工删除约束（无退役记录）→ `check` 阻断；有合法退役记录 → 不阻断 |
| RL-03 | `retest` 全程不改真源文件（哈希前后一致），输出与改造前相同的退化判定 |
| RL-04 | 当前有 `enforce` 的约束调用 `retire --apply` 被拒绝并留说明 |
| RL-05 | `retire --apply --approved-by ...` 成功：规则删除、记录追加、加载点重投影、终检通过、状态变 retired |
| RL-06 | 终检失败（例如其他约束依赖/投影残留）时事务回滚，规则与台账恢复原位 |
| RL-07 | 历史构造满两季且 `enforce_total=0` → `audit` 列出候选；未满两季不列；无评估记录标“数据不足” |
| RL-08 | 有负样例且插件会报 fail → `selftest` 通过；空壳插件（永远 ok）→ `selftest` 失败 |
| RL-09 | 未提供负样例且未声明原因 → `selftest` 失败；声明原因 → 记录为未验证并进入 `audit` |
| RL-10 | `retire` 默认干跑不写任何文件、不改投影 |
| RL-11 | 插件内容变化触发 selftest 门禁，且未通过时 `pending_selftest` 连续阻断 |
| RL-12 | 误删后原样恢复的存量机器约束不触发 selftest 门禁 |
| RL-13 | `audit --fail-on-candidates` 存在候选时退出码 1 |
| RL-14 | 知识 `expires` 过期在 `check` 告警 |
| RL-15 | 过期知识可经 `retire` 退役并写入 `"target":"knowledge"` 记录 |
| RL-16 | validation 默认跳过，显式 `--validate` 才运行 |
| RL-17 | `check` 建立 `knowledge.json` 状态索引并累计评估次数；首跑基线不写变更记录 |
| RL-18 | 手工删除知识（无退役记录）→ `check` 阻断，状态标 `missing` |
| RL-19 | 知识条目修改写入 `knowledge-changes.jsonl` |
| RL-20 | 多条知识重复使用同一 ID 时 `check` 告警（不阻断） |

## 9. 实施拆分与顺序

实施进度：

1. **台账与静默删除检测**：已完成（`core/ledger.py`、`cli.py check`）；
2. **负样例协议与 `selftest`**：已完成（`core/selftest.py`、插件 `SELFTEST`/`NO_SELFTEST`、新约束自检门禁）；
3. **`audit` 候选清单**：已完成（`ledger/retirement-candidates.json`）；
4. **`retest` 只读化 + `retire` 单入口**：已完成（事务、确认、退役记录、回滚、插件 ENFORCES 联动清理）；
5. **eval 用例**：RL-01～RL-20 已完成；真实项目完整退役验收已完成（2026-12-29）；
6. **文档收尾**：CHARTER §4、AUDIT、ROADMAP、CHANGELOG、README 已同步；
   版本号已按语义化版本升 minor（0.4.0）。
