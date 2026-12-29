# 闭环治理实施计划（原始方案与状态）

> 本文保存退役闭环之后的补全方案与完成状态，避免只存在于对话里。
> 判据见 [CHARTER.md](../CHARTER.md)，退役闭环见 [retirement-loop.md](retirement-loop.md)，
> 路线与欠账见 [ROADMAP.md](../ROADMAP.md)。

## 原始方案

- **P0（机械可补，影响退役闭环可信度）**
  1. selftest 绑定插件哈希：插件变更 = 未验证，`check`/`audit` 自动发现；
  2. `audit` 进入 CI / 定时：提供 `audit --fail-on-candidates`；
  3. 知识生命周期最小闭环：`expires` 到期告警或阻断、知识退役记录；
  4. 锁住“误删恢复不触发 selftest”的 eval。
- **P1（治理补齐）**
  5. 新增 / 修改约束的审批或作者留痕（`approved_by` / `provenance`）；
  6. `escalation` 例外统计与提示；
  7. 重复 / 覆盖机械辅助与 `enforce` 统计。
- **P2（已有欠账）**
  8. F / G / H 一起修：检查只读、快、默认轻；再谈事前拦截（A）与真正架构测试（B）。

## 完成状态

| 项 | 状态 | 已落地 | 缺口 |
|---|---|---|---|
| P0-1 selftest 绑定插件哈希 | ✅ | 插件哈希变更触发自检，`pending_selftest` 持续阻断；`retire` 保留挂起；RL-11/12 | `SELFTEST.positive` 仍可选 |
| P0-2 audit 进入 CI / 定时 | ✅ | `audit --fail-on-candidates`；AUDIT.md；`docs/audit-workflow.yml` | — |
| P0-3 知识生命周期最小闭环 | 🟡 | 过期告警；知识 `retire` 留痕；RL-14/15；`knowledge.json` / `knowledge-changes.jsonl` 状态索引、静默删除阻断与变更留痕（RL-17～19）、重复 ID 告警（RL-20） | 宿主直读文件的自动采集（架构限制）；**“90 天引用数”无法可靠观测，暂不作自动判据（见 ROADMAP 欠账 J）** |
| P0-4 恢复误删不触发自检 | ✅ | RL-12 | — |
| P1-5 审批 / 作者留痕 | 🟡 | `constraint-changes.jsonl` 记录 provenance；audit 统计缺失 | 无 `approved_by` 强制或审批阻断 |
| P1-6 escalation 统计与提示 | 🟡 | audit 输出 `escalation_rules` | 无例外事件记录，无法统计常写例外 |
| P1-7 重复 / 覆盖辅助 | 🟡 | 完全重复的 `statement`/`failure_mode` 提示；`enforce_stats` | 无相似度与 `covered_by` 辅助 |
| P2-G 检查不写回事实层 | ✅ | drift 临时目录重算；DRIFT-01 断言 | — |
| P2-H `check` 默认轻量 | 🟡 | validation 默认跳过，`--validate` 才跑；RL-16 / VAL-01 | drift 缓存、插件扫描哈希缓存未做 |
| P2-F protected git 语义 | ⏳ | ROADMAP 已记录 | 待决定契约层是否认识 git |
| P2-A/B 事前拦截 / 架构测试 | ⏳ | — | 按 ROADMAP 后续阶段推进 |

## 剩余项

- [x] 真实项目完成一次完整退役（候选 → 删除测试 → 人工确认 → `retire --apply` → 记录 → 重投影 → 终检），已于 2026-12-29 完成，随 0.4.0 发布；
- [ ] 正样例强制与存量迁移策略；
- [x] audit 的 CI / 定时接入模板（`docs/audit-workflow.yml`）；
- [x] 知识状态历史、静默删除检测、变更留痕（`ledger/knowledge.json`、`ledger/knowledge-changes.jsonl`）；
- [ ] 宿主直读文件的自动采集（与欠账 J 同源，待宿主级读取观测能力）；
- [ ] 新增/修改约束是否强制 `approved_by`；例外事件闭环；相似度/覆盖辅助；
- [ ] 欠账 J：知识“写了没人用”无法可靠观测；暂不承诺自动度量，等宿主级读取观测
      能力（受控 hook / 项目内统一入口）具备后再定口径实现；不实现伪遥测；
- [ ] 欠账 F 语义决定、H 剩余缓存、欠账 A/B。

## 保留边界

- `retirement_signal` 命中与 `covered_by` 仍由人工判断（`retire --trigger` 发起）；
- 语义类判断不自动做；
- 知识条目是项目资产，必须留在 `.agent-contract/knowledge/`；当前架构无法保证读取被观测，
  知识“写了没人用”仅作人工评审事项，不提供伪遥测。
