# agent-contract

给 agent 用的**工程契约层**。不是 agent，不是 harness。

它解决四件事：agent 读到的事实凭什么可信、约束凭什么要遵守、谁来真的拦着违规、规则什么时候该删。

[![check](https://github.com/ylyuanlu/agent-contract/actions/workflows/check.yml/badge.svg)](https://github.com/ylyuanlu/agent-contract/actions/workflows/check.yml)
[![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey.svg)](#前置要求)
[![python](https://img.shields.io/badge/python-3.8%2B-blue.svg)](#前置要求)
[![shell](https://img.shields.io/badge/shell-bash%203.2%2B%20%7C%20PowerShell%205.1%2B-blue.svg)](#前置要求)
[![license](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> **状态**：契约层自身完整，已在真实项目中验证。`facts` 格式与检查报告可能随小版本变化，
> 升级前按[升级与回滚](docs/versioning.md#升级与回滚)逐个项目确认。详见 [ROADMAP.md](ROADMAP.md)「已经做完的」。
> 退役闭环机制已实现并通过 eval，已在真实项目中完成一次完整退役验收（见 ROADMAP 欠账 I）；版本号待发布升 minor。

> 判据与格式的唯一来源是 [CHARTER.md](CHARTER.md)。本文件只讲怎么用。
> 后续路线与已知欠账见 [ROADMAP.md](ROADMAP.md)；为什么这样选见 [DECISIONS.md](DECISIONS.md)；
> 退役闭环的设计与实现口径见 [docs/retirement-loop.md](docs/retirement-loop.md)；
> 后续闭环治理的原始方案、完成状态与剩余项见
> [docs/closed-loop-plan.md](docs/closed-loop-plan.md)。

**下文命令一律写作 `agentc <子命令>`**——装好之后它在 PATH 上。
没装的话，**项目命令**（`init` `extract` `check` `project` `query` `audit` `retest` `selftest` `retire` `protect` `selfcheck`）
可以用 `python <框架路径>/cli.py <子命令>` 等价替代（Windows 上是 `python`，POSIX 上是 `python3`，
两个名字都认）；**安装与版本命令**（`install` `ls` `use` `ls-remote` `doctor` `which` `current` `remote`）
只有 `agentc` 有，`cli.py` 里没有对应实现。

**目录**：[前置要求](#前置要求) · [安装](#安装) · [快速开始](#快速开始) ·
[心智模型](#先建立心智模型) · [走一遍](#走一遍一个新项目怎么用) ·
[什么时候跑哪个命令](#什么时候跑哪个命令) · [命令](#命令) ·
[约束怎么被真的执行](#约束怎么被真的执行) · [三层](#三层) ·
[门禁的三件事](#门禁的三件事) · [事实比对](#事实比对) ·
[投影到多个 agent](#投影到多个-agent) · [各平台读哪些文件](#各平台读哪些文件) ·
[体积预算](#体积预算) · [事实查询](#事实查询) ·
[沉淀格式](#沉淀格式) · [评估](#评估) · [已实证的四处坑](#已实证的四处坑) ·
[常见问题](#常见问题) · [贡献与安全](#贡献与安全) · [许可证](#许可证)

## 安装

框架是外部工具，**不 clone 进项目**。装成系统命令，之后所有项目都用同一个 `agentc`。

### 前置要求

| 依赖 | 要求 | 说明 |
|---|---|---|
| Python | ≥ 3.8 | 框架零第三方依赖；版本不够会在安装开始前报错退出 |
| git | 近期版本 | 安装要 clone 仓库、读 tag |
| POSIX | bash 3.2+ | macOS 自带的 3.2 即可，Linux 任意版本 |
| Windows | PowerShell 5.1+ 或 cmd | PATH 写用户级环境变量，不写 rc 文件 |

不满足时安装直接报错（`需要 python >= 3.8，当前 x.y.z`），不会留下半装状态。

**第一步必须先拿到仓库**——安装脚本和 `agentc` 都在仓库里，
没有仓库就没有可执行的安装脚本，这一步绕不开。

### macOS / Linux

```bash
git clone git@github.com:ylyuanlu/agent-contract.git ~/dev/agent-contract
cd ~/dev/agent-contract && ./install.sh
```

### Windows（PowerShell）

```powershell
git clone git@github.com:ylyuanlu/agent-contract.git $HOME\dev\agent-contract
cd $HOME\dev\agent-contract
.\install.cmd
```

### 不分平台的做法

三个入口指向**同一份实现**（`installer.py`），薄壳里没有逻辑：

| 入口 | 平台 | 说明 |
|---|---|---|
| `install.sh` | macOS / Linux | sh 薄壳 |
| `install.cmd` | Windows | cmd 薄壳 |
| `python installer.py` | 任意 | 实现本身 |

安装做四件事：检查 python ≥ 3.8、把当前这份代码快照到 `~/.agent-contract/versions/<版本>/`、
把入口装到 `~/.agent-contract/bin/`、把 PATH 配好。

PATH 的配法按平台走：POSIX 幂等追加到你**已有的** shell 配置文件
（`~/.zshrc` / `~/.bashrc` / fish 的 `config.fish`）；Windows 写**用户级 PATH 环境变量**
（Windows 没有 rc 文件，PATH 就是环境变量）。两种配法都幂等，重复安装不会写第二遍。

新开终端后验证：

```bash
agentc doctor        # 检查安装状态与当前项目会选哪个版本
agentc ls            # 已安装版本
```

> Windows 上若提示找不到命令，是当前终端还没拿到新的 PATH——**新开一个终端**即可。

### 装好之后

仓库地址已记住，之后升级不用再敲地址：

| 场景 | 命令 |
|---|---|
| 升级到最新 | `agentc install` |
| 切回旧版本 | `agentc use <版本>`（旧版本不自动删） |
| 这个项目会用哪个版本 | `agentc which` |
| 装出问题了 | `agentc doctor` |

版本是什么、怎么选（`AC_CONTRACT_VERSION` > 项目 `contract_version` > `current`）、
CI 里怎么钉版本、卸载步骤、为什么不用 submodule / pip——见 [docs/versioning.md](docs/versioning.md)。

---

## 快速开始

装好之后先确认链路是通的——**这一步不用改任何配置，应当全绿**：

```bash
cd /path/to/your-project
agentc init .agent-contract   # 生成项目层骨架（框架本体不进项目）
agentc project                # 真源 → agent 加载点
agentc check                  # 门禁：0 阻断，0 警告
```

此时项目层是空的：`adapters` 为空表示"还没声明要抽哪块代码"，`rules/` 里只有示例。
**绿只说明结构正确，不说明已经接入。**

接入从[走一遍](#走一遍一个新项目怎么用)第 2 步开始：填 `project.json`、写第一条真约束、
写让约束真能拦人的插件。三样写完，`check` 才真正开始替你干活。

> 已经接好的项目跳过这节，直接看[什么时候跑哪个命令](#什么时候跑哪个命令)。

## 先建立心智模型

**一句话：agent 之外的工程契约层。** 它不执行 agent，不替 agent 做认知决策，
只规定"在这个项目里，什么算对、什么被禁止、做成什么样必须留下证据"。

它**不是**一个生成器。生成目录只是安装时的一次性动作，真正的价值在后面每天跑的检查。

### 框架不进你的项目

它是**外部工具**，通过命令调用。你不会 clone 它进项目里。

```
你的项目/                       ← 你的代码，一行不动
├── .agent-contract/            ← 项目层：跟着项目走，进 git
│   ├── project.json            ← 这个项目怎么接框架
│   ├── rules/                  ← 这个项目的约束（必须遵守）
│   ├── knowledge/              ← 这个项目的经验（读了少走弯路）
│   ├── facts/                  ← 脚本从源码算出的事实
│   ├── checks/                 ← 这个项目自己的检查插件
│   ├── extractors/             ← 这个项目自己的抽取器
│   └── ledger/                 ← 运行痕迹，每次跑都变
├── AGENTS.md                   ← 投影层：agent 真正读到的东西
└── src/                        ← 你的代码
```

**只有 `.agent-contract/` 进你的仓库。** 它可以整体搬走，框架不知道也不关心它在哪。
框架本体装在别处，通过 `agentc` 命令调用。

### 五类目录，五种性质

这是整套机制的地基。把它们混为一谈，门禁就会常年报错，最后没人再看它。

| 目录 | 是什么 | 谁能改 | 改了会怎样 |
|---|---|---|---|
| `facts/` | **事实**：脚本从源码算出的真相 | 只有抽取器 | 漂移检查报错 |
| `rules/` `knowledge/` | **约束与知识**：项目自己的决策 | agent 或你 | 可以，改完重投影 |
| `checks/` `extractors/` | **执行器**：让约束真的能拦人 | agent 或你 | 可以 |
| `ledger/` | **台账**：每次跑的痕迹 | 只有脚本 | 会被覆盖 |
| `AGENTS.md` | **投影**：agent 真正读到的 | 只有 `cli.py project` | 会被检出 |

一句话区分：

- **facts 必然过期**——代码一变它就错。所以它由脚本算，漂移检查负责告诉你它错没错。
- **rules 不该过期**——它靠 `retirement_signal` 主动退役，不靠谁记得删。
- **投影随时可重建**——它只是渲染结果，删了跑一次 `cli.py project` 就回来。

### 决策给谁，校验给谁

**决策归人（或 agent 提议、你确认），校验只归机器。** 机器能验证"你写清楚了没有"——
字段全不全、指针灵不灵、违规拦不拦得住；验证不了"这个失败模式是不是真的发生过"，
那是判断，写进 `provenance`。

所以别把"谁写"当权限边界：**能不能改**由目录性质决定，**改完过不过**由门禁决定，
与作者是谁无关。一个 agent 完全可以自己提约束、自己写插件、自己沉淀知识，门禁照样审它。
判据见 [CHARTER.md](CHARTER.md) §1.2。

### 它给项目的两种能力

**一、换 agent 不丢知识。**

`AGENTS.md` 是生成物。Trae 不用了、换成别的 agent，改一行 `projection.hosts` 就行，
`rules/` `knowledge/` `facts/` 一个字不动。**agent 产品的范式变化影响的是投影器，
不是你的项目资产。**

**二、规则会自己死掉，而不是无限堆积。**

这是普通 lint 做不到的。`cli.py retest` 会**真的把一条约束摘掉、跑一遍门禁、再自动恢复**，
然后回答：摘掉之后世界变差了吗？

- 变差了 → 这条约束在干活，**不许退役**
- 没变 → 这条约束是负债，是**退役候选**

绝大多数团队的项目规则文件最后都会变成没人看的垃圾堆——因为没人敢删。
这里"敢删"是一个**有数据支撑的机械动作**。

### 顺带解决的：agent 凭什么信它读到的东西

- agent 问"这个类有几个字段" → `facts/` 里是**脚本从源码算的**，不是文档里抄来的
- agent 问"这条约束还在管用吗" → 指针是否失效是**机器校验的**

**它读到的东西不用信，只用验。** 这就是"让 agent 在框架下稳定高效闭环运行"的具体含义。

---

## 走一遍：一个新项目怎么用

假设你有个 Java/Spring 多模块项目，模块在 `modules/` 下，每个模块里有 `*Controller.java`。六步。

### 1. 生成项目层

```bash
cd /path/to/your-project
agentc init .agent-contract
```

得到 `.agent-contract/` 骨架。框架本体不进来。

### 2. 填 `project.json` 的几处

```json
{
  "root": "..",
  "adapters": [
    {
      "name": "java_spring",
      "scope": "backend",
      "root": ".",
      "options": {
        "module_roots": [{ "dir": "modules" }]
      }
    }
  ]
}
```

- `root` 指向**项目根**，相对配置文件所在目录。项目层在 `.agent-contract/` 下就填 `..`。
- `adapters` 声明用哪个抽取器、扫哪块代码。`java_spring` 是**内置**的，直接按名字引用，
  额外只填 `module_roots`——技术栈相关的配置全在 `options` 里，抽取器不认识你的项目。
- `module_roots` 下的每个子目录算一个模块，模块名会进事实的 `module` 字段。
- 换技术栈（比如 Python）：在 `.agent-contract/extractors/` 写一个抽取器，
  在 `extractors` 数组登记 `{ "name": "py_api", "module": "extractors/py_api.py" }`，
  再把 `adapters[].name` 指向它。`cli.py init` 会建好这个目录。
- 全部可选键与完整示例见 `template/project.json` 的 `_adapter_example`
  （机制不读取它；要用时复制进 `adapters`）。

### 3. 写一条真约束

放在 `.agent-contract/rules/architecture.md`：

```markdown
## ARCH-01 controller 不得直接访问数据访问层

statement:          controller 只调 service，不 import 数据访问包
failure_mode:       controller 绕过 service 层的校验直接读写数据，校验逻辑散落多处，漏一处就出错
retirement_signal:  数据访问层支持在调用点声明校验后，本约束转为知识
evidence:           modules/items/ItemController.java
enforcer:           layer_guard（阻断）
escalation:         service 表达不了的查询，先在 service 加方法，不改 controller 的调用方向
provenance:         2026-03 缺陷复盘
```

两条必填字段缺一即**拒收**（阻断，不是警告）：

- `failure_mode` —— 违反会**具体**出什么事。写"不规范"不算，写"校验逻辑散落多处"才算。
- `retirement_signal` —— 什么信号出现时删掉它。写"以后不需要"不算。

`evidence` 指针会自动校验：上面那个 `ItemController.java` 被删了，门禁立刻报"指针失效"。
想精确到成员（`ItemController#listItems`）也可以，但该类要先在 `adapters[].options.base_classes`
里登记，否则只做文件级校验、并给一条"无法校验"的警告。

### 4. 写让约束真能拦人的插件

`enforcer: layer_guard` 只是声明。真正拦住违规的是 `.agent-contract/checks/layer_guard.py`：

```python
import os
import re

NAME = "layer_guard"
ENFORCES = ["ARCH-01"]           # 本插件负责执行哪些约束


def run(ctx, options):
    """返回 [(level, message)] 或 [(level, message, constraint_id)]。"""
    roots = options.get("roots") or ["."]
    rx = re.compile(options.get("pattern") or r"import\s+[\w.]*repository\.")
    hits = []
    for rel_root in roots:
        base = os.path.join(ctx["project_root"], rel_root)
        for dirpath, dirnames, files in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in (".git", "target")]
            for fn in sorted(files):
                if not fn.endswith("Controller.java"):
                    continue
                path = os.path.join(dirpath, fn)
                with open(path, encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, 1):
                        if rx.search(line):
                            rel = os.path.relpath(path, ctx["project_root"])
                            hits.append("%s:%d" % (rel.replace("\\", "/"), i))
    if not hits:
        return [("ok", "controller 未直接引用数据访问包")]
    return [("fail", "直接访问数据层：" + "、".join(hits), "ARCH-01")]
```

在 `project.json` 的 `checks` 数组登记它：

```json
"checks": [
  {
    "name": "layer_guard",
    "module": "checks/layer_guard.py",
    "options": {
      "roots": ["modules"],
      "pattern": "import com\\.example\\.repository\\."
    }
  }
]
```

`ctx` 是字典，`ctx["project_root"]` 是项目根绝对路径。插件的完整示例见
`template/checks/example.py`。

**两边必须对得上**：约束写的插件要在 `checks` 里登记，插件的 `ENFORCES` 要包含这条约束的 ID。
任一不对上就阻断——因为那意味着"约束声称有人管，实际没人管"。

### 5. 抽取事实，投影到加载点

```bash
agentc extract   # 事实：脚本从源码算
agentc project   # 投影：真源 → agent 加载点
```

`extract` 会列出契约层内置的全部抽取器（本版是 Java/Spring 与 Next.js），
但只有 `project.json` 的 `adapters` 里登记过的才会执行。内置的没被引用，就是没被用。

`extract` 产出 `facts/backend-routes.json`——**路由是算出来的，不是文档里手写的**：

```json
{
  "adapter": "java_spring",
  "items": [
    {
      "file": "modules/items/ItemController.java",
      "method": "GET",
      "module": "items",
      "path": "/items/list"
    },
    {
      "file": "modules/items/ItemController.java",
      "method": "GET",
      "module": "items",
      "path": "/items/{id}"
    }
  ],
  "kind": "routes",
  "schema_version": "1.0",
  "scope": "backend",
  "stats": {
    "by_method": { "GET": 2 },
    "by_module": { "items": 2 },
    "path_tail_is_param": 1,
    "path_tail_is_verb": 0,
    "total": 2
  }
}
```

> 上面是**落盘格式**：键按字典序、每个字段单独一行、缩进 2 空格。
> `extract` 每次都按这个格式重写，所以同一份代码在 Windows 和 macOS 上产出同一个文件。
>
> 路径取自注解里的字符串字面量：`@GetMapping("/list")` 能抽出，
> 不带路径的 `@GetMapping` 不会（它映射到类级路径，抽取器不替它猜）。

`project` 把 `rules/` `knowledge/` 渲染成 `AGENTS.md`——**这是 agent 真正读到的内容**。
投影层可以随时删掉重建。

### 6. 跑门禁

```bash
agentc check
```

```
  OK    [drift] 事实层与源码一致（3 份）
  OK    [gate] 1 条约束全部满足双判据
  OK    [enforcer] 1 条约束的执行指向一致
  OK    [evidence] 约束 1 个指针全部有效
  OK    [projection] single_file：加载点与真源一致
  OK    [projection] 1 个 host 全部同步
  OK    [budget] 加载点体积 3043 B / 32768 B
  FAIL  [plugin:layer_guard] ARCH-01 —— modules/items/src/main/java/com/example/items/ItemController.java:4 出现 'import com.example.data'
  SKIP  知识目录为空，或无参与校验的文件：.agent-contract/knowledge
  SKIP  [contract] client-server-routes 缺少 api_literals 或 routes 事实，跳过
  SKIP  [protected] protected.paths 为空，跳过
  SKIP  [validation] validation.commands 为空，跳过验收
========================================================================
结论：1 阻断，0 警告
```

**它真的拦住了，而且归因到了 `ARCH-01` 名下。** 退出码非 0，CI 里可以直接拦住。
事实份数、体积数字随你的项目与约束内容变，不用对上。

### 完整走一遍的代价

一个项目接进这套框架，**要写的只有三样**：`project.json` 的几行配置、
`rules/` 里的真约束、`checks/` 里的检查插件。其余全是命令。

---

## 什么时候跑哪个命令

上一节是**第一次接入**的顺序。日常开发里更要紧的是：**改了什么，该跑什么。**

### 一张表：改动 → 命令

| 你改了什么 | 该跑 | 说明 |
|---|---|---|
| `src/` 下的业务代码 | `extract` | 事实是代码算出来的，代码变了事实就过期 |
| `rules/` `knowledge/` 下的文件 | `project` | 真源变了，加载点必须重新投影 |
| `project.json` | `project` | 改了投影配置，加载点位置/内容会变 |
| `checks/` 下的插件 | `check` | 插件改了就该重新执行一遍 |
| `extractors/` 下的抽取器 | `extract` | 抽取逻辑变了，事实要重算 |
| 任何东西 | `check` | 门禁，永远可以跑 |

**没有"一劳永逸"**。投影层是生成物，真源每次变都要重投影；事实层是算出来的，
代码每次变都要重算。

改了事实或投影之后，**记得和源码一起提交**——`facts/` 和加载点都在 git 里。

### 但漏跑会被抓住

这是关键——**你不必自己记住每个时机，门禁会报**：

```
FAIL  [drift] 事实漂移 1 处（需重新提交事实层）：内容变化 backend-routes.json
FAIL  [projection] single_file：加载点与真源不一致 1 处（运行 cli.py project）：AGENTS.md
```

两条报错都指出了下一步：`drift` 要你重新提交事实层，`projection` 要你跑 `cli.py project`。
所以**漏跑不会静默通过**，会被下一条命令的报错拦住。

### `check` 的一个反直觉行为

**`check` 自己会重跑抽取器，并把结果写盘。** 所以改了源码之后直接跑 `check`：

```
第 1 次：FAIL  [drift] 事实漂移 1 处（需重新提交事实层）：内容变化 backend-routes.json
第 2 次：OK    [drift] 事实层与源码一致（2 份）
```

第一次它先快照落盘的事实，再跑抽取，发现两者不同就报漂移；**但此时 `facts/`
已经被改写了**，所以第二次自然就一致了。

**这个"绿"是假象，别被骗。** 它只说明磁盘上的事实追上了源码，不代表你提交了它们。
在干净检出的 CI 里，同一份代码仍会报漂移。

正确做法：

```bash
agentc extract                    # 先显式更新事实
agentc check                      # 再校验
git add .agent-contract/facts     # 和源码一起提交
```

漂移检查的用途是**在提交和 CI 里发现"事实层忘了更新"**，它不负责替你记住这件事。

### 日常循环长什么样

**改业务代码：**

```bash
agentc extract     # 事实跟着代码更新
agentc check       # 门禁
```

投影不用重跑——`rules/` 没变，加载点就不会变。

**改约束或知识：**

```bash
agentc project     # 真源变了，必须重投影
agentc check       # 门禁
```

**加一条新约束：**

```bash
# 写 .agent-contract/rules/xxx.md
# 在 project.json 的 checks 登记插件（如果这条约束要有物理执行）
agentc project
agentc check
```

### 交给 agent 跑

日常开发里这些命令**可以让 agent 自己判断跑哪些**——判据很明确：

> 改了 `src/` 就跑 `extract`；改了 `rules/` `knowledge/` `project.json` 就跑 `project`；
> 改完都跑 `check`。

agent 判断错了也不要紧——**漏跑会被门禁报出来**，`check` 会指出缺了什么。

### 什么时候跑一次就够

| 命令 | 什么时候跑 |
|---|---|
| `init` | 只有一次。目标目录非空会拒绝覆盖 |
| `protect` | 改了 `protected.paths` 或第一次配置受保护路径时。记一次基线，之后 `check` 自动比对 |
| `audit` | 定期做（建议季度）或 `check` 报证据失效时。只出清单，不改文件 |
| `retest` | 想退役某条约束时。这是审计动作，不是每次提交都跑 |
| `query` | 要查事实时，随时 |
| `selfcheck` | 改的是**契约层**（本仓）时，不是改项目时 |

### 一条容易忘的

`retest --keep` 删掉约束后会**自动重新投影**。
但如果你手动删了 `rules/` 里的文件，记得自己跑一次 `project`——
否则加载点里还留着已退役的规则，agent 会继续遵守一条已经不存在的约束。

---

## 命令

`agentc help`（或任意子命令加 `--help`）打印完整用法。
命令分两组：**项目命令**由契约层当前版本执行，**安装与版本命令**由 `agentc` 自己处理。

### 项目命令

| 命令 | 作用 |
|---|---|
| `init <dir>` | 从 `template/` 生成空项目层 |
| `extract` | 调度抽取器，产出 `facts/`（事实的唯一写入路径） |
| `check` | 门禁：漂移 / 双判据 / 执行指向 / 证据 / 知识 / 契约 / 投影 / 受保护路径 / 体积（validation 默认跳过，`--validate` 显式运行） |
| `project` | 真源 → agent 加载点（可同时喂多个 agent） |
| `query <子命令>` | 按需查事实，不把数千条路由读进上下文 |
| `audit` | 退役审计清单 + 机器可判候选（`--fail-on-candidates` 供 CI；写 `ledger/retirement-candidates.json`，流程见 [AUDIT.md](AUDIT.md)） |
| `retest <ID>` | 只读删除测试：在临时副本上摘掉一条约束，看是否退化；`--keep` 委托给 `retire --apply` |
| `selftest` | 负样例自检：证明每条机器执行约束的插件真的会拦（`SELFTEST` / `NO_SELFTEST`） |
| `retire <ID>` | 退役单一入口（约束或知识）：默认干跑；`--apply --approved-by <人> --yes` 事务化删除 + 记录 + 重投影 + 终检，失败回滚 |
| `protect` | 记录受保护路径基线 |
| `selfcheck` | 自检契约层自身：是否出现技术栈标识或领域概念 |

`check` 可加 `--skip a,b` 跳过指定检查模块（`retest` / `retire` 干跑内部用它跳过投影、漂移与验收）。
`check` 默认**跳过 validation 验收命令**（避免每次检查都编译后端）；需要时显式加 `--validate`。
`check` 同时维护 `ledger/constraints.json`（状态与插件哈希索引）与 `ledger/check-history.jsonl`（只追加历史），
并阻断“约束消失但没有 `ledger/retirements.jsonl` 退役记录”的静默删除；`expires` 过期的知识会告警。

### 安装与版本命令

| 命令 | 作用 |
|---|---|
| `install [版本]` | 装某个版本，不给版本则装最新；`--local` 装当前工作区；`--force` 覆盖已存在版本 |
| `ls-remote` | 列远端可安装版本 |
| `ls` | 列已安装版本 |
| `use <版本>` | 切全局默认版本。没装的话会先把它装上 |
| `current` | 打印全局默认版本 |
| `which` | 打印本项目会用哪个版本、以及为什么 |
| `version` / `help` | 版本号 / 用法 |

仓库地址**不用管**：安装时自动记下（当前仓的 `origin`），之后 `install` / `ls-remote` 直接用。

### 出问题时

| 命令 | 作用 |
|---|---|
| `doctor` | 看安装状态：装了什么、当前用哪个、远端地址 |
| `remote` | 看记住的仓库地址 |
| `remote set <地址>` | 改仓库地址（远端搬家、或装自没有 `origin` 的目录时） |

`--prefix` / `--no-path` / `--from-git` / `--ref` 是 `installer.py` 的参数（首次安装与 CI 用），
`agentc install` 不接受它们。

---

## 约束怎么被真的执行

一条约束光有文字没人执行，等于没有。每条约束的 `enforcer` 指向一个**项目层检查插件**，
门禁会校验这个指向是真的，并阻断三种情况：

| 情况 | 含义 |
|---|---|
| 约束的 `enforcer` 指向**未登记**的插件 | 约束声称有人管，实际没人管 |
| 插件的 `ENFORCES` **不含**这条约束 ID | 两边指向不一致，约束实际无人执行 |
| 插件归因到一个**不存在**的约束 ID | 插件在报告一件已经没有约束的事 |

任一出现，都说明"约束声称有人管，实际没人管"——这时 `enforcer` 只是一句装饰文字，
整个框架"约束有物理执行"的主张就是假的。

插件返回的发现可以带上约束 ID 做归因（`[(level, message, constraint_id)]`）。
归因后的级别由**约束自己**声明的模式决定——约束写 `enforcer: xxx（阻断）` 就阻断，
写 `（警告）` 就只告警。插件只负责如实报告"发现了什么"，这条约束有多重由约束自己说。

`enforcer: 人工` 表示**这条约束没有物理执行器**——没有插件在检查它，
只能靠读者自觉遵守。它在删除测试里永远判"无退化"，退役只能靠判断。

`enforcer` 说的是**怎么执行**，不是**谁写的**。一条由 agent 提出的约束可以标 `人工`，
一条由人写的约束也可以标插件名。

---

## 三层

```
投影层  AGENTS.md 等                  生成物，可随时删
项目层  .agent-contract/              事实 / 台账 / 约束 / 知识 / 插件
契约层  本仓                          判据 / 格式 / 机制 / 空模板
```

依赖单向：投影层 ← 项目层 ← 契约层。契约层不含任何项目名，也不含领域概念。
归属判据（"换一个项目，这个文件会变吗"）与禁止事项见 [CHARTER.md](CHARTER.md) §1、§6。

## 门禁的三件事

只验"有没有违反规则"是不够的——所有规则都遵守，测试照样可以全红。

| 问题 | 配置 | 回答 |
|---|---|---|
| 有没有做不该做的 | `rules/` + `check/gate.py` | 违反了约束吗 |
| 做出来的对不对 | `validation.commands` | 测试 / lint / 类型检查过了吗 |
| 有没有动不该动的 | `protected.paths` | 越界了吗 |

`validation` 跑项目自己的命令（测试 / lint / 类型检查），把退出码与输出尾部落到
`ledger/evidence/validation.json`；默认跳过，需要时显式 `agentc check --validate`。
`protected` 先由 `cli.py protect` 记一次基线，
之后任何改动都会被报出来：`mode=readonly` 阻断，`mode=evidence` 警告但要求补证据。

后两者都在项目层 `project.json` 里声明，契约层只执行、不判断。

## 事实比对

两组事实之间的一致性检查，用配置声明用哪两组、字段叫什么：

```json
"comparisons": [
  {
    "name": "client-server-routes",
    "left": {
      "kind": "api_literals",
      "scope": "frontend",
      "path_field": "url"
    },
    "right": {
      "kind": "routes",
      "scope": "backend",
      "path_field": "path",
      "group_field": "module"
    },
    "prefix": "api/"
  }
]
```

机制不内置任何领域知识——换一组事实、换一个领域，机制一行不改。
不一致不阻断，但会落盘成 `ledger/contract-mismatch.json` 台账。

## 投影到多个 agent

真源只有一份，喂给几个 agent 由配置决定：

```json
"projection": {
  "hosts": [
    {
      "projector": "single_file",
      "target": "AGENTS.md",
      "sources": [
        { "dir": "rules", "ext": ".md" }
      ]
    }
  ]
}
```

每个 host 一份清单，互不干扰。投影器只清理**自己上次写过**的文件，
不会误删加载点目录里其它工具托管的内容。

默认只投一个 host。要加第二个，先看下面那节——**不是每个平台都值得单独投一份**。

### 各平台读哪些文件

默认只投一个 host：单文件型（`AGENTS.md`）。
这不是拍脑袋——是按各平台的实际读取行为定的：

| 平台 | 读哪些入口文件 | 备注 |
|---|---|---|
| Trae | `.trae/rules/`（递归，至多 3 层）、`AGENTS.md`、`CLAUDE.md`、`CLAUDE.local.md` | 根目录三个文件需在「规则与记忆 > 导入设置」里打开开关。原生规则支持四种生效方式（frontmatter）：`alwaysApply` 每轮都进 / `globs` 只在匹配文件被触碰时进 / `description` 由模型判断 / `scene` 平台专有场景。体积上限官方文档写"所有规则合计不超过 32K 字节"，但客户端实现是 1.5 MB 的规则池且**超限静默丢弃**——两处冲突，32K 疑为旧版单文件模式的遗留口径 |
| Claude Code | `CLAUDE.md`、`.claude/CLAUDE.md`、`.claude/rules/*.md` | **没有 `CLAUDE.md` 时才回退去读 `AGENTS.md`** |
| Cursor | `.cursor/rules/*.mdc`、`.cursor/rules/*.md`、`.cursorrules` | 同时读根目录 `AGENTS.md` 与 `CLAUDE.md` |
| GitHub Copilot | `.github/copilot-instructions.md` **或** `AGENTS.md` | 二选一 |
| Codex | `AGENTS.md` | 沿工作目录路径向上查找 |
| Gemini CLI | `GEMINI.md`，也支持 `AGENTS.md` | |
| VS Code / Copilot CLI | `.github/copilot-instructions.md`、`AGENTS.md` 或 `CLAUDE.md` | 三选一 |

`AGENTS.md` 已是事实标准（[agents.md](https://agents.md/) 列 30+ 个兼容工具）。
完整记录与来源见 [CHARTER.md §1.3](CHARTER.md#13-加载点各平台读哪些文件)——
那张表会随平台行为更新，判据不会。

> **用 Trae 的话，确认一下这个开关**：设置 > 规则与记忆 > 导入设置 >
> 「将 AGENTS.md 包含在上下文中」（配置项 `AI.rules.importAgentsMd`）。
> 2026-12 核实：当前版本**默认已开启**；旧版本默认关闭。
> 关闭时不报错，约束只是静默失效——所以值得看一眼。

**加 host 的判据是"读不到"，不是"有专属格式"。**
只有某平台确实不读 `AGENTS.md`、且没有等价入口时，才为它单独投影。
平台有专属格式（`.mdc` 带 frontmatter）不等于要单独投——
先确认它读不到通用入口。

**有作用域维度时，可以投平台原生规则槽。**
平台原生槽（`.trae/rules/`）的价值在于表达作用域与激活条件
（`globs` / `alwaysApply` / `scene`）。0.3.0 起约束自带 `scope` 字段，
所以"只在改某块代码时才相关"的约束可以走原生槽，不必挤进每次都全量注入的合并型入口。
**顺序仍是先有内容再有通道**——先开通道再补字段，投出去的规则会全部退化成
"全项目适用"，等于白投一遍还多一份会漂移的副本。

判据见 [DECISIONS.md D10 / D11](DECISIONS.md)，落地记录见 [ROADMAP.md 欠账 C](ROADMAP.md)。

### 体积预算

平台对规则有总量限制，超了**截断**——被截断的部分不是"没生效"，
是"agent 以为没有这条约束"。所以预算按**平台会读到的全部文件**算，
并且**按加载点分池**：合并型入口一次全量注入，目录型规则槽只在相关文件被触碰时
才带进来，两者额度本来就不同；一个标量管全部会让小的那个挤死、大的放过小的。

```json
"budget": {
  "limits": [
    { "name": "agents-md",  "paths": ["AGENTS.md"],  "limit_bytes": 32768 },
    { "name": "trae-rules", "paths": [".trae/rules"], "limit_bytes": 1572864 },
    { "name": "host-files", "paths": ["CLAUDE.md", "CLAUDE.local.md"], "limit_bytes": 32768 }
  ]
}
```

| 计入 | 不计入 |
|---|---|
| `paths` 里的目录（**递归**）——平台读规则目录是递归的 | `ledger/`——台账不是规则 |
| `paths` 里的合并型加载点 | `facts/`——事实按需查，不全量加载 |
| `paths` 里**平台会读、但框架不生成**的文件（手工建的） | `knowledge/`——按 `trigger` 按需查 |

`host-files` 这类条目是最容易漏的：框架只生成 `AGENTS.md`，但你手工建的 `CLAUDE.md`
平台同样读、同样占配额。**不投 ≠ 不计。** 不算进来，预算会报"还有富余"，
然后平台静默截断。

**每个投影目标都必须被某个 `limits` 条目覆盖**，否则 `check` 阻断。
这条防的是假绿：改了 `projection.target` 却没同步预算，预算就会漏算那个文件。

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
agentc query kinds                # 有哪些事实种类
agentc query items <kind> [scope] # 某类事实的全部条目
agentc query find <kind> <片段>   # 在某类事实里找
agentc query grep <关键词>        # 全文检索事实层
agentc query mismatch             # 两组事实的不一致清单
```

## 沉淀格式

字段的机器可读规范在 `schemas/*.schema.json`，人读的说明在 `schemas/*.md`。
两者都要——Markdown 让人写得下去，JSON Schema 让机器判得准。

校验器是内置的（`core/schema.py`），零第三方依赖。

## 评估

框架自身的回归用例在 `eval/`：

```bash
python3 eval/run.py             # 判据用例（快速）
python3 eval/run.py --list      # 列出用例
python3 eval/install_cases.py   # 安装与版本调度（装到临时目录，较慢）
```

> Windows 上把 `python3` 换成 `python`（或 `py -3`）。

`run.py` 的每个用例造一个最小项目层，触发一个机制，然后断言结果——断言基于
**结构化校验报告**（`ledger/check-report.json`），不匹配终端文本。
`install_cases.py` 测的是"装起来之后能不能用"：版本解析、未装版本硬失败、重复安装幂等。

改了判据或加了检查模块，必须有对应用例。见 [eval/cases/README.md](eval/cases/README.md)。

## 已实证的四处坑

写抽取器时踩过，别重犯：

1. **解析前必须去注释。** 否则会把注释掉的代码抽成事实（一次抽出过上百条假条目）。
2. **契约比对必须归一化路径。** 不补前导斜杠会让所有调用被静默跳过，
   然后误报"完全一致"。
3. **事实里的路径必须用 `/`。** 事实层是要提交进 git 的：用系统分隔符，
   同一份代码在 Windows 上是 `src\api.py`、在 macOS 上是 `src/api.py`，
   两份事实会让漂移检查误报"内容变化"。
4. **输出必须显式设成 UTF-8。** stdout 是管道时 Python 按系统 locale 编码
   （Windows 英文环境是 cp1252），打印中文会抛 `UnicodeEncodeError`——
   命令不是失败，是根本没跑完。`console.py` 收口这件事，每个入口都调它。

## 常见问题

**`agentc: command not found`（Windows 上是"找不到命令"）**
当前终端还没拿到新的 PATH。新开一个终端；仍然不行就跑 `agentc doctor`，看安装根是否在 PATH 里。

**`本项目声明 contract_version X，但该版本未安装`**
这是刻意不回退。`agentc install X`，或把 `project.json` 改成已安装的版本（`agentc ls` 看有哪些）。

**`check` 第一次报 drift、第二次就绿了**
`check` 自己会重跑抽取器并写盘，绿只说明磁盘上的事实追上了源码，不代表已提交。
正确做法见 [上文](#check-的一个反直觉行为)。

**`enforcer` 指向的插件不存在，或 `ENFORCES` 不含这条约束**
约束里写了插件名，就必须在 `project.json` 的 `checks` 里登记；插件的 `ENFORCES` 也要包含这条 ID。
任一不对上都会阻断，见[约束怎么被真的执行](#约束怎么被真的执行)。

**`evidence` 指针报失效**
被指向的文件/成员真的没了。改指针，或按 `retirement_signal` 退役这条约束——两条路都合法，
唯一不合法的是让指针继续烂着。

**中文输出抛 `UnicodeEncodeError`**
入口没走 `console.py`。stdout 是管道时 Python 按系统 locale 编码（Windows 英文环境是 cp1252），
打中文会直接崩。这是框架侧的问题，别在业务代码里绕过。

**agent 在 Trae 里读不到约束**
去「设置 > 规则与记忆 > 导入设置」确认「将 AGENTS.md 包含在上下文中」是开的
（配置项 `AI.rules.importAgentsMd`，2026-12 核实当前版本默认已开启）。
**关掉不会报错**，只是约束静默失效。

**别手工建 `CLAUDE.md`**
Claude Code **只有在不存在 `CLAUDE.md` 时才回退去读 `AGENTS.md`**。
一旦仓库里有了 `CLAUDE.md`（比如 `claude /init` 生成的），
Claude Code 就不读 `AGENTS.md` 了——约束静默失效，且不报错。
框架不生成这个文件，就是为了让这个坑不会自己踩上。

**约束里写了 `scope:` 被拒收**
这是**已讨论的扩展点**，不是笔误：框架的约束 schema 里没有作用域维度，
所有约束都是全项目适用。扩展条件见
[DECISIONS.md D10](DECISIONS.md) 与 [ROADMAP.md 欠账 C](ROADMAP.md)。

## 贡献与安全

- 改了判据或加了检查模块，**必须先有对应用例**——见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- 安全相关问题按 [SECURITY.md](SECURITY.md) 私下报告，不要开公开 issue。
- 版本与变更记录见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

[MIT](LICENSE)。
