# 退役审计清单

> 这是**流程**，不是脚本。`agentc audit` 只负责出清单与机器可判的候选，
> 判定与执行由人做（或由人确认 agent 的判断）。判据见 CHARTER.md §4；
> 闭环实现与设计见 [docs/retirement-loop.md](docs/retirement-loop.md)。

## 何时做

- 每次代码仓有**删除性变更**之后（删类、删方法、删模块）
- 每季度一次例行审计
- `cli.py check` 出现 `[evidence] 指针失效` 时
- `agentc audit` 列出退役候选时

## 步骤

### 1. 出清单

```bash
agentc audit
```

输出五类形式清单，并聚合机器可给依据的**退役候选**（写入 `ledger/retirement-candidates.json`）：

| 类别 | 含义 | 处理方向 |
|---|---|---|
| 缺 `failure_mode` | 不知道违反会怎样 | 补失效模式，补不出就退役 |
| 缺 `retirement_signal` | 永远删不掉 | 写清退役条件，写不出说明它可能只是偏好 |
| 无 `enforcer` | 没有物理执行器 | 连续两季无人违反即退役 |
| 缺 `trigger` | agent 不知道何时该读这条知识 | 补触发条件，否则等于没写 |
| 知识已过期 | `expires` 已过 | 复核：更新 `expires` 或删除 |

候选来源（`retirement-candidates.json`）：

| 候选原因 | 判定方式 |
|---|---|
| `evidence_invalid` | 最近一次 `check-report.json` 里的证据指针失效（阻断） |
| `no_enforce_2q` | `constraints.json` 中起始超过两季、有评估记录且 `enforce_total == 0` |
| `no_enforcer` | 无 `enforcer` 且满足上述两季条件 |
| `enforcer_unverified` | `selftest` 显示插件未通过负样例自检或声明未验证 |

`notes` 里的“数据不足”表示：尚无历史评估记录，或两季窗口内没有评估记录，
不能凭时间空白判候选。`retirement_signal` 命中与被更强约束覆盖仍归人工判断，
审计不会自动识别；由人通过 `agentc retire <ID> --trigger ...` 发起。

审计还输出以下辅助信息（写入同一 JSON，终端只打印摘要）：
- `knowledge_candidates`：已过期知识（`reason=knowledge_expired`），可用 `agentc retire <ID>` 退役并留记录；
- `enforce_stats`：`enforce_total > 0` 的约束命中统计；
- `escalation_rules`：写了 `escalation` 的约束及命中次数（提示人工复核例外是否该沉淀为新规则）；
- `missing_provenance`：缺 `provenance` 的约束（来源不明）；
- 重复检测：`failure_mode` / `statement` 归一化后完全相同的约束会标为
  `duplicate_failure_mode` / `duplicate_statement` 候选。

CI 与定时接入：

```bash
agentc audit --fail-on-candidates   # 有约束候选或过期知识候选时退出码 1
```

现成的 GitHub Actions 定时/手动模板见 [docs/audit-workflow.yml](docs/audit-workflow.yml)：
复制为项目的 `.github/workflows/audit.yml` 即可（每周一执行，产物上传
`ledger/retirement-candidates.json`）。其他 CI 保留同一条命令；安装与版本钉法见
[docs/versioning.md](docs/versioning.md)。

### 1.5 负样例自检（证明“物理执行”不是空壳）

```bash
agentc selftest
```

插件可在 `checks/` 模块里声明：

```python
SELFTEST = {
    "negative": "checks/fixtures/bad",   # 相对项目层配置目录；负样例必须触发目标约束的 fail
    "positive": "checks/fixtures/good",  # 可选：合规基线不得报 fail
    "constraint": "API-01",              # 多约束插件必须指定
    "options": {...},                    # 可选：覆盖 project.json 的 options
}
# 或者显式承认还没验证：
NO_SELFTEST = "原因"
```

判定：
- 提供 `SELFTEST` 且负样例触发目标约束 `fail`、正样例（如有）不误杀 → 通过；
- 提供 `NO_SELFTEST` 原因 → 记为“未验证”（不失败，但会进 `audit` 的 `enforcer_unverified`）；
- 两者都没有、负样例缺失/未触发/异常 → 失败（退出码 1）。

新写或修改的、带机器执行器的约束在 `check` 时必须通过负样例自检；
**插件文件内容变化也会触发自检要求**（插件哈希写入 `constraints.json` 的
`plugins` 段），未通过时 `pending_selftest` 保持挂起，不能靠再跑一次 `check` 绕过。
首跑基线（尚无 `constraints.json`）视为存量，不追溯拦截；误删后原样恢复的存量约束
不算修改，不会误触发自检。

### 2. 记录基线

```bash
agentc check --quiet | tail -1
```

`check` 每次会向 `ledger/check-history.jsonl` 追加一行，并更新
`ledger/constraints.json`（每条约束的评估次数、enforce 次数、最近命中时间）。

### 3. 逐条判定

对每条候选，只问一个问题：

> **这条约束消失后，agent 会不会立刻写错？**

- 会 → 它不是候选，补 `failure_mode` 留用
- 不会 → 退役

不确定时按“退役”处理。留着的不确定性会随着条数增长变成噪音。

### 3.5 删除测试（把判定变成机械动作）

“这条删了会不会变差”不要靠想，跑一遍：

```bash
agentc retest API-03                                # 只读干跑：不改真源、不写台账
agentc retire API-03                                # 同样干跑，同时输出负样例状态与退役命令提示
agentc retire API-03 --apply --approved-by 张三 \
  --trigger signal_hit --detail "..."               # 人工确认后真正执行
```

`--apply` 必须提供 `--approved-by <确认人>`；交互终端还会要求确认，非交互环境
必须同时给 `--yes`。`retest --keep` 保留为兼容写法，内部委托给 `retire --apply`，不再裸删。

判据有两条，任一成立就判“退化”，不可退役：

| 判据 | 含义 |
|---|---|
| **它在拦真实问题** | 本次 `check` 中它的 `enforcer` 确实拦下了东西 |
| **别人依赖它** | 摘掉它之后，别处的阻断/警告变多 |

只有“既不产生信号、也没人依赖”才是退役候选。

注意：

- `kind=enforce` 才算“它在工作”；`kind=defect`（约束自身缺陷）不算；
- 删除测试内部**跳过投影比对与漂移检查**，并在临时副本上执行，不改真源；
- 历史曾拦过问题（`constraints.json` 的 `enforce_total > 0`）不会被当成
  “现在没人依赖”的退役理由，只作为价值提示；
- 判据基于结构化报告与台账，不解析终端文本。

### 4. 执行（单一入口）

```bash
agentc retire API-03 --apply --approved-by 张三 --trigger signal_hit --detail "触发依据"
```

`--trigger` 取值：`evidence_invalid` / `signal_hit` / `no_enforce_2q` / `covered_by` / `human`。

`retire --apply` 是事务化的，任一步失败就回滚：

1. 重跑删除测试，退化则拒绝；
2. 若约束由机器插件执行，自动从插件 `ENFORCES = [...]` 列表字面量里移除该 ID
   （无法安全解析则拒绝，要求先手工处理）；
3. 删除约束块；若规则文件已无剩余约束块，整个文件删除；
4. 向 `ledger/retirements.jsonl` 追加一条退役记录（触发依据、确认人、前后计数、
   规则 sha256、删除内容、负样例状态、关联插件改动）；
5. 重新投影加载点；
6. 跑最终 `check`（`--skip drift`）：**终检必须退出码 0**，且不再出现该约束的问题；
   否则恢复规则文件、插件、台账与加载点，返回失败。

终检要求门禁是绿的：若项目本身已有阻断，先修绿再退役，避免把已存在的问题
算到退役头上。

### 5. 收尾与静默删除检测

- 若删掉的是某条约束的唯一内容，文件一并删除；
- `check` 会对照 `constraints.json` 与 `retirements.jsonl`：
  已知 active 约束消失但没有退役记录 → 阻断（“未走退役流程”）；
- 退役记录写入后，该约束状态变为 `retired`，此后不再重复报错；
- 知识条目也可用 `agentc retire <ID|主题>` 退役：记录带 `"target": "knowledge"`，
  同样事务化删除、重投影、终检，失败回滚；`check` 对 `expires` 已过期的知识告警；
- 知识台账与约束台账同构：`ledger/knowledge.json` 维护条目状态与评估次数，
  `ledger/knowledge-changes.jsonl` 记录新增/修改/恢复；已知知识条目消失但没有
  `"target": "knowledge"` 退役记录 → 阻断（未走退役流程），首跑仅建基线；
- 不要手改规则或知识删除绕开 `retire`：那会被上述检测直接拦下。

## 常见错误

| 错误 | 后果 |
|---|---|
| 手工删规则、不走 `retire` | 下次 `check` 报“未走退役流程”并阻断 |
| 只删规则不重投影 | `retire --apply` 会自动重投影；手工改则加载点残留死规则 |
| 保留“以防万一”的约束 | 上下文被稀释，真约束被淹没 |
| 用“以后可能会用”作为保留理由 | 这是负债，不是资产 |
| 只声明 `NO_SELFTEST` 却不补负样例 | `selftest` 记为未验证并进 `audit`，物理执行仍未被证明 |
| 为让 `check` 通过伪造 `failure_mode` | 那会让门禁变成形式 |
