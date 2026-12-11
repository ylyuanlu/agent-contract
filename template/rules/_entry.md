# 工作区总则

> 本项目的 agent 入口规则。只放"不看就一定写错"的内容，不放大段背景。

命令一律用 `agentc`（框架装在 PATH 上，版本由本项目 `project.json` 的
`contract_version` 自动决定）。若本机没有 `agentc`，见框架 README 的安装一节。

## 四条硬规则

1. **事实只能由脚本产出。** 需要"这个类有几个字段""有哪些路由"时，运行
   `agentc query`，不要凭记忆或读旧文档回答。
2. **约束必须自带失效模式与退役条件。** 新增约束按 `schemas/constraint.md` 写；
   写不出 `failure_mode` 就别写这条约束。
3. **加载点是生成物。** 不要手工编辑 `.trae/rules/` 下的文件，改真源后重新投影。
4. **改完东西要重跑对应的命令。** 见下表。

## 改完什么，跑什么

| 你改了什么 | 跑 |
|---|---|
| `src/` 下的业务代码 | `agentc extract` |
| `rules/` `knowledge/` 下的文件、`project.json` | `agentc project` |
| `extractors/` 下的抽取器 | `agentc extract` |
| `checks/` 下的插件 | `agentc check` |
| 任何东西 | `agentc check` |

改了事实或投影之后，**和源码一起提交**——`facts/` 与加载点都在 git 里。

**漏跑不会被放过。** 门禁会直接报出来：

```
FAIL  [drift] 事实漂移 1 处（需重新提交事实层）：内容变化 backend-routes.json
FAIL  [projection] trae：加载点与真源不一致 1 处（运行 cli.py project）：.trae/rules/xxx.md
```

看到 `drift` 就把 `facts/` 的改动一起提交；看到 `projection` 就跑一次 `project`。
判断错了不要紧，`check` 会替你发现漏了什么。

## 本项目的约束

见同目录其余文件。每条约束都带 `evidence` 指针，指针失效即约束失效。

## 本项目的知识

边界性经验（"这个模块为什么这样做"），读前先看 `applicability`。

## 需要事实时

事实按种类查询，不整份读进上下文。

| 想知道 | 命令 |
|---|---|
| 有哪些事实种类 | `agentc query kinds` |
| 某类事实的全部条目 | `agentc query items <kind> [scope]` |
| 在某类事实里找 | `agentc query find <kind> <片段>` |
| 全文检索事实层 | `agentc query grep <关键词>` |
| 两组事实的不一致清单 | `agentc query mismatch` |
