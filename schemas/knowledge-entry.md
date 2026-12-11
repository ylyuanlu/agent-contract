# 知识格式（knowledge entry）

放置位置：项目层 `knowledge/*.md`。一个文件可含多条，用 `##` 分块。

机器可读规范：[knowledge-entry.schema.json](knowledge-entry.schema.json)。本文件讲怎么写，那份讲什么合法。

门禁：不进阻断门禁。`source` 可以是证据指针、事故单、提交号、外部链接或自由文本；
只有能判定为"确实失效"的指针（指向的文件/类已不存在）才告警。
字段不合规（取值越界、拼错字段名）也只告警——沉淀格式问题不该拦住沉淀。

**知识与约束的区别**：约束是"必须"，违反要被拦；知识是"可能有用"，读了少走弯路。
把经验写成约束，会挡住合理改动；把约束写成知识，等于没有。

## 字段

| 字段 | 必须 | 含义 |
|---|---|---|
| 标题 | 是 | `## <主题> <一句话结论>` |
| `claim` | 是 | 结论本身，一句话 |
| `trigger` | 是 | 什么任务类型下该加载这条。缺了它，agent 不知道该在何时读，等于没写 |
| `source` | 是 | 事实来源：证据指针、事故单、提交、外部文档 |
| `applicability` | 是 | 什么情况下适用。写清边界，防止被滥用 |
| `confidence` | 否 | `confirmed` / `likely` / `unverified`，缺省 `likely` |
| `expires` | 否 | 建议复核时间（YYYY-MM）。到期待复核，不自动删除 |
| `provenance` | 否 | 谁、什么时候、因为什么写下来 |

**没有其它字段。** 出现表外的字段会被报出来。
`confidence` 只能取那三个值，`expires` 必须是 `YYYY-MM` 格式。

## 为什么需要 `applicability`

没有边界标注的经验会被 agent 当成通则。
"这个模块不用缓存"在**这个模块**是知识，被泛化成"本项目不用缓存"就是灾难。

## 示例

```markdown
## 报表模块 导出走异步任务而非同步响应

claim:           报表导出统一创建异步任务，前端轮询任务状态取结果
trigger:         改动导出相关接口、或新增大批量数据下载时
source:          YourService#submit
applicability:   仅限报表模块；其它模块的单表导出仍走同步响应
confidence:      confirmed
expires:         2027-06
provenance:      2026-04 大数据量导出超时后改为异步
```

`trigger` 是加载条件，按**任务类型**写（改导出 / 新增分页 / 动表结构），不要按模块名写——
按模块名写等于要求 agent 先知道答案再来提问。

## 何时升级为约束

知识要变约束，必须补齐 `failure_mode` 与 `retirement_signal`，通过 `check/gate.py`。
补不齐，说明它确实只是经验，留在 `knowledge/`。
