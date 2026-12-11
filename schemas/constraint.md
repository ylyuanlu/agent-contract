# 约束格式（constraint）

放置位置：项目层 `rules/*.md`。一个文件可含多条约束，用 `##` 分块。

机器可读规范：[constraint.schema.json](constraint.schema.json)。本文件讲怎么写，那份讲什么合法。

门禁：`check/gate.py`。缺 `failure_mode` 或 `retirement_signal` → **拒收**（阻断，不是警告）。
字段拼错、类型错、取值越界 → 同样拒收（按 schema 校验）。

## 字段

| 字段 | 必须 | 含义 |
|---|---|---|
| 标题 | 是 | `## <ID> <一句话主张>`，ID 建议 `域-序号`，如 `API-03` |
| `statement` | 是 | 必须做什么 / 不得做什么。可执行、无歧义 |
| `failure_mode` | **是** | 违反后**具体**会发生什么。写现象，不写"不规范" |
| `retirement_signal` | **是** | 出现什么信号就该删掉这条 |
| `evidence` | 否 | 指针，三种合法写法见 `evidence.md`。缺了只告警 |
| `enforcer` | 否 | 谁检查它：`<插件名>（阻断）` / `<插件名>（警告）` / `人工` |
| `escalation` | 否 | 无法遵守时怎么办 |
| `provenance` | 否 | 来源：事故复盘 / 架构决策 / 上游规范 |

**没有其它字段。** 出现表外的字段会被拒收——字段拼错等于没写。

## `enforcer` 是一份可校验的指向

`enforcer` 写的插件名必须在项目层 `project.json` 的 `checks` 数组里登记，
门禁会校验三件事（见 `check/enforcer.py`）：

1. 约束写的插件**确实存在**；
2. 插件的 `ENFORCES` 列表**确实包含**这条约束的 ID；
3. 插件归因的约束 ID **确实存在**。

任何一条对不上就阻断。原因是：如果 `enforcer` 只是文字，那"约束有物理执行"
这个主张就是假的——agent 读到那行会以为有检查在跑，实际没有。

`人工` 表示**这条约束没有物理执行器**——没有插件在检查它，只能靠读者自觉遵守。
此时门禁不会要求插件对得上，这类约束在删除测试里永远判"无退化"，退役要靠判断。

`enforcer` 说的是**怎么执行**，不是**谁写的**。一条由 agent 提出的约束可以标 `人工`，
一条由人写的约束也可以标插件名。

## 写法要求

- `failure_mode` 必须能被验证。写"会导致错误"不算，写"同一接口返回了其它用户的数据"才算。
- `retirement_signal` 必须是**可观察的事实**，不是愿望。写"以后不需要"不算，写"基类支持声明式过滤后"才算。
- 一条约束只表达一个主张。`statement` 里出现"并且"通常意味着该拆。
- 约束不是事实。凡是能从源码直接算出来的（字段列表、路由清单），属于 `facts/`，不属于 `rules/`。
- `evidence` 缺了会告警但不拒收：流程性约束（"提交信息必须写清动机"）本就没有代码指针可指，
  强行要求会把它挡在门外。有指针就写——它是"约束已失效"的发现机制。
- `enforcer` 建议写插件名而不是路径。写 `checks/foo.py` 也能解析（取最后一段去后缀），
  但插件名更接近"契约引用"，路径变了引用不该失效。

## 示例

```markdown
## API-01 新增业务接口必须走统一返回包装

statement:           Controller 方法返回统一包装对象，不直接返回裸对象
failure_mode:        客户端统一取包装体内的 status 判定成功，裸对象会让判定恒为假，页面静默不刷新
enforcer:           custom_sql（警告）
escalation:         流式导出等无法包装的场景，在方法上标注例外注解并在此处登记
retirement_signal:  客户端改为按 HTTP 状态码判定成功
evidence:           YourHandler#list
provenance:         2025-11 联调问题复盘
```

## 反例（会被拒收）

```markdown
## API-02 接口要规范

statement:   接口命名要规范
```

三个问题全中：不知道要遵守什么、不知道违反会怎样、永远删不掉。门禁报：

```
FAIL  [gate] rules/api.md / API-02 缺少 failure_mode（不知道违反会出什么事，无法判断该不该遵守） —— 拒收
```

字段拼错同样拒收：

```markdown
## API-03 接口要规范

statement:          新增接口必须走统一返回包装
failure_mode:       客户端判定恒为假，页面静默不刷新
retirement_signla:  客户端改为按 HTTP 状态码判定成功
```

```
FAIL  [gate] rules/api.md / API-03 未知字段 retirement_signla —— 拒收
```
