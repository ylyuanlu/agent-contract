# 评估用例（eval cases）

这里是**框架自身的回归夹具**。

每个用例造一个最小项目层，触发一个机制，然后断言结果。
它们不测任何具体项目的业务逻辑，只测"框架的判据是否真的成立"。

## 为什么需要它

方案的判据之一是"用评估来触发层的新增，而不是用架构图来触发"。
这条判据要能执行，框架自己就得先有一套能跑的评估。

没有它的话，任何"我加了一个新检查模块"的说法都无法验证——
只能靠人肉看输出。有一套装备，每次改动跑一遍，
新模块有没有效、旧的判据有没有被改坏，都是数据说了算。

## 用例怎么写

一个用例是一个目录：

```
cases/<case-id>/
├── case.json          # 用例定义
├── project.json       # 项目层配置（可选，默认用最小配置）
├── rules/             # 规则文件
├── knowledge/         # 知识文件
├── checks/            # 检查插件
└── src/               # 被检查的代码（供插件扫）
```

`case.json` 的字段：

| 字段 | 含义 |
|---|---|
| `id` | 用例标识 |
| `desc` | 这个用例在验证什么 |
| `steps` | 依次执行的 cli 子命令，如 `["extract", "project", "check"]`；也可写伪命令 `"tamper:<相对路径>"` 手工篡改文件、`"bom:<相对路径>"` 造带 BOM 的文件、`"via-symlink:<子命令>"` 经由软链入口调用 |
| `expect` | 期望结果 |
| `files` | 额外要写的文件（相对项目根） |

伪命令说明：

- `tamper:<相对路径>` —— 往文件末尾追加一行，用于制造"手改事实"的场景
- `bom:<相对路径>` —— 把文件重写成带 UTF-8 BOM 的形式（Windows 记事本与部分编辑器的默认写法）。
  按 `utf-8` 读会把 BOM 留成 `\ufeff`：规则首行若是约束标题，标题识别失败，
  **整条约束从门禁里消失且不报错**。用例源码本身保持干净 UTF-8，
  由这个伪命令在跑之前加上 BOM——否则"带 BOM"就藏在夹具里，看不出在测什么。
- `via-symlink:<子命令>` —— 把 `cli.py` 软链到临时目录再从那里调用。安装后的
  `agentc` 是软链形态，这个伪命令锁住"入口必须用 `realpath` 解析自身"，
  否则会找不到 `check/` `core/`。
  **Windows 建软链要管理员或开发者模式**，建不出来时该用例判**跳过**——
  是本机环境限制，不是机制坏了。
- `via-cp1252:<子命令>` —— 在非 UTF-8 的 locale 下调用（`-X utf8=0` +
  `PYTHONIOENCODING=cp1252`）。stdout 是管道时 Python 按系统 locale 编码，
  打印中文会抛 `UnicodeEncodeError`——命令不是失败，是根本没跑完。
  这个伪命令把 CI 的 Windows 环境逼出来，让"输出编码"这条判据在每个平台上
  都被验证，而不是只在恰好默认 UTF-8 的机器上通过。

`steps` 只支持带参数的完整命令序列；`init` 需要目标目录，不适合放进用例，
项目层骨架由 runner 按 `project.json` + 上述目录直接铺好。

`expect` 支持：

```json
{
  "exit": 1,                          // 最后一步的退出码
  "stdout_contains": ["拒收"],        // 最后一步输出包含
  "stdout_not_contains": ["退化"],    // 最后一步输出不包含
  "stdout_regex": ["^\\d+\\.\\d+"],   // 最后一步输出匹配正则（任一不匹配即失败）
  "report": {                         // 结构化校验报告
    "fail": 1,
    "warn": 0,
    "constraints": {"BAD-01": "fail"},// 某条约束归因到的问题级别，null 表示不该有问题
    "accepted": ["GOOD-01"]           // 这些约束必须被接受（无 fail 级问题）
  },
  "files_present": [".trae/rules/x.md"],
  "files_absent": [".agent-contract/facts/x.json"],
  "files_contain": {"AGENTS.md": "某段文本"}
}
```

`constraints` 是最重要的一项：它断言"哪个约束、什么问题、什么级别"，
不靠匹配文本。

## 运行

```bash
python3 eval/run.py            # 跑全部用例
python3 eval/run.py --list     # 列出用例
python3 eval/run.py BAD-01     # 只跑某个用例

python3 eval/install_cases.py  # 安装与版本调度（装到临时目录，较慢）
```

> Windows 上把 `python3` 换成 `python`（或 `py -3`）。

退出码非 0 表示有用例失败——CI 里应当直接拦住。
**跳过（SKIP）不算失败**：某条用例在本机环境跑不了时判跳过，
比如 Windows 建不了软链。把环境限制记成"机制坏了"是错的。

`eval/run.py` 测的是"判据是否成立"；`eval/install_cases.py` 测的是
"装起来之后能不能用"（版本解析、硬失败、幂等）。两者分开，因为后者要真实落盘。

## 写新用例的判据

**一个用例必须能失败。** 先确认它在机制没生效时是红的，再确认修好后是绿的。
一个永远绿的用例不比没有用例更安全，它只是占位。
