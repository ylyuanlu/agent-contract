# agent-contract

给 agent 用的**工程契约层**。不是 agent，不是 harness。

它解决四件事：agent 读到的事实凭什么可信、约束凭什么要遵守、谁来真的拦着违规、规则什么时候该删。

[![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](#安装)
[![shell](https://img.shields.io/badge/shell-bash%203.2%2B%20%7C%20PowerShell%205.1%2B-blue.svg)](#安装)
[![license](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> 判据与格式的唯一来源是 [CHARTER.md](CHARTER.md)。本文件只讲怎么用。
> 后续路线与已知欠账见 [ROADMAP.md](ROADMAP.md)；为什么这样选见 [DECISIONS.md](DECISIONS.md)。

**下文命令一律写作 `agentc <子命令>`**——装好之后它在 PATH 上。
没装的话，用 `python <框架路径>/cli.py <子命令>`，两者等价（Windows 上是 `python`，
POSIX 上是 `python3`，两个名字都认）。

## 安装

框架是外部工具，**不 clone 进项目**。装成系统命令，之后所有项目都用同一个 `agentc`。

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

`agentc` 就是这样被造出来的：**它此前不存在**。装好之后才有 `agentc install`
去装更多版本。

新开终端后验证：

```bash
agentc doctor        # 检查安装状态与当前项目会选哪个版本
agentc ls            # 已安装版本
```

> Windows 上若提示找不到命令，是当前终端还没拿到新的 PATH——**新开一个终端**即可。

### 日常只有四个命令

仓库地址在首次安装时就记住了，**不用再敲地址**：

```bash
agentc ls-remote        # 看有哪些版本可装
agentc install 2.8.0    # 装某个版本
agentc install          # 装最新
agentc use 2.8.0        # 切换全局默认
agentc ls               # 已装了什么
```

版本号写 `2.8.0` 或 `v2.8.0` 都行，内部会把两种 tag 命名都试一遍。

仓库地址换了或想改，一句话：

```bash
agentc remote set <新地址>
agentc remote           # 看当前记的是哪个
```

### 版本是什么

**版本 = 仓库某个 tag 的代码快照。** `versions/2.8.0/` 里就是 `git checkout v2.8.0`
之后的那份文件，604 KB 左右，与别的版本完全独立。

为什么是副本而不是"一份仓库切 tag"：切 tag 会让两个终端、或 agent 的并行检查
互相踢——A 项目要 2.8.0、B 项目要 3.0.0，谁后切谁生效，跑到一半的检查会读到
半新半旧的代码。副本换来的是"版本目录只读、并发安全"，代价只是几百 KB。

### 版本怎么选

`agentc` 按项目声明调度版本：

| 顺序 | 来源 |
|---|---|
| 1 | `AC_CONTRACT_VERSION` 环境变量（CI 用） |
| 2 | 从当前目录向上找到 `.agent-contract/project.json` 的 `contract_version` |
| 3 | `~/.agent-contract/current`（全局默认） |

**第 2 步命中的版本没装，直接失败**，并提示装哪个：

```
ERROR: 本项目声明 contract_version 2.1.0，但该版本未安装。
       安装：agentc install 2.1.0
       已安装：2.0.0
```

不回退到 `current`。跨版本的事实格式可能不同，静默用错版本会产出一批
"看着正常、实际错误"的 facts——这跟门禁对缺字段拒收是同一个原则。

### 装历史版本

先看有哪些，再给版本号，就这两步：

```bash
agentc ls-remote        # 列出可安装版本

agentc install 2.8.0    # 装历史版本
agentc install          # 装最新
```

各版本并存，`agentc use` 切全局默认，项目里则由 `contract_version` 自动选。

开发框架本身时，装当前工作区：

```bash
cd ~/dev/agent-contract && agentc install --local
```

**tag 与代码里的 `CONTRACT_VERSION` 必须一致**，否则拒绝安装：

```
ERROR: tag v9.9.9 与代码里的 CONTRACT_VERSION 3.0.0 不一致，拒绝安装
```

这条不是刁难。`versions/2.8.0` 这个名字的全部意义就是"这份代码的行为就是 2.8.0"；
tag 和代码对不上时，这个对应关系就断了，装进去等于给版本号撒谎。

### 升级与回滚

```bash
cd ~/dev/agent-contract && git pull     # 拿到新版
agentc install                          # 装成新版本目录
agentc use 2.1.0                        # 切全局默认
# 逐项目：改 project.json 的 contract_version，再 agentc check 看迁移告警
agentc use 2.0.0                        # 出问题回滚，旧版本还在
```

旧版本不自动删——升级不是单向门。

### 在 CI 里

CI 必须**显式指定版本**，不能用 `current`，否则同一份代码在不同机器上结果不同：

```bash
V=$(sed -n 's/.*"contract_version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
      .agent-contract/project.json | head -n1)
AC_CONTRACT_VERSION=$V agentc install --version "$V" --no-path
AC_CONTRACT_VERSION=$V agentc check
```

### 为什么不用 submodule / pip

- **submodule 进项目**：违反 CHARTER §6"契约层不得进入项目"，且几十个项目各带一份副本必然版本分叉。
- **pip / pipx**：包管理器是全局单版本，做不到"按项目 `contract_version` 自动选版本"；
  还会给一个零构建步骤、零第三方依赖的仓引入 wheel 打包链。
- **软链式安装**：`cli.py` 早期用 `abspath` 解析自身，软链会把它算到软链所在目录而找不到
  `check/`。现已改 `realpath`，并有 `INST-02` 用例锁住。

---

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
├── .trae/rules/                ← 投影层：agent 真正读到的东西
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
| `.trae/rules/` `AGENTS.md` | **投影**：agent 真正读到的 | 只有 `cli.py project` | 会被检出 |

一句话区分：

- **facts 必然过期**——代码一变它就错。所以它由脚本算，漂移检查负责告诉你它错没错。
- **rules 不该过期**——它靠 `retirement_signal` 主动退役，不靠谁记得删。
- **投影随时可重建**——它只是渲染结果，删了跑一次 `cli.py project` 就回来。

### 决策给谁，校验给谁

上面那张表容易被误读成"人写的东西才算数"。**恰恰相反。**

| | 谁来 | 怎么保证 |
|---|---|---|
| **决策**：立不立这条约束、这个失败模式是不是真的、什么时候该退役 | 你，或 agent 提出来你确认 | `provenance` 字段记录来源和理由 |
| **校验**：字段全不全、指针还灵不灵、违规拦不拦得住 | **只有机器** | 缺 `failure_mode` 或 `retirement_signal`，谁写都拒收 |

这条分工是框架的核心。**一个 agent 完全可以自己提出约束、自己写检查插件、
自己把结论沉淀进 `knowledge/`**——门禁照样按同一套标准审它，不因为作者是谁而放松。

反过来说，**"这条约束该不该立"的判断不交给机器**。机器能验证"你写清楚了没有"，
验证不了"你说的这个失败模式是不是真的发生过"。那是人的判断，也是 `provenance`
存在的理由。

所以别把"谁写"当成权限边界。真正的边界是：

- **能不能改** —— 由目录性质决定（见上面那张表）
- **改完过不过** —— 由门禁决定，与作者无关

### 它给项目的两种能力

**一、换 agent 不丢知识。**

`.trae/rules/` 是生成物。Trae 不用了、换成别的 agent，改一行 `projection.hosts` 就行，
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

假设你有个 Python 项目，代码在 `src/`。六步。

### 1. 生成项目层

```bash
cd /path/to/your-project
agentc init .agent-contract
```

得到 `.agent-contract/` 骨架。框架本体不进来。

### 2. 填 `project.json` 的三处

```json
{
  "root": "..",
  "extractors": [
    { "name": "py_api", "module": "extractors/py_api.py" }
  ],
  "adapters": [
    { "name": "py_api", "scope": "backend", "root": "src" }
  ]
}
```

- `root` 指向**项目根**，相对配置文件所在目录。项目层在 `.agent-contract/` 下就填 `..`。
- `extractors` 声明这个项目用哪些抽取器。**契约层内置的只有 Java/Spring 和 Next.js；
  其它技术栈由项目自己在 `.agent-contract/extractors/` 里写**——这是"契约层不认识任何项目"的落地方式。
  `cli.py init` 会建好这个目录。
- `adapters` 声明每个抽取器扫哪块代码。

### 3. 写一条真约束

放在 `.agent-contract/rules/architecture.md`：

```markdown
## ARCH-01 handler 不得直接访问数据层

statement:          handler 只调 service，不直接 import 数据访问模块
failure_mode:       handler 绕过 service 层的校验直接读写数据，校验逻辑散落多处，漏一处就出错
enforcer:           layer_guard（阻断）
escalation:         service 表达不了的查询，先在 service 加方法，不改 handler 的调用方向
retirement_signal:  数据访问层支持在调用点声明校验后，本约束转为知识
evidence:           ItemHandler#list_items
provenance:         2026-03 缺陷复盘
```

两条必填字段缺一即**拒收**（阻断，不是警告）：

- `failure_mode` —— 违反会**具体**出什么事。写"不规范"不算，写"校验逻辑散落多处"才算。
- `retirement_signal` —— 什么信号出现时删掉它。写"以后不需要"不算。

`evidence` 指针会自动校验：代码里那个类被删了，门禁立刻报"指针失效"。

### 4. 写让约束真能拦人的插件

`enforcer: layer_guard` 只是声明。真正拦住违规的是 `.agent-contract/checks/layer_guard.py`：

```python
NAME = "layer_guard"
ENFORCES = ["ARCH-01"]           # 本插件负责执行哪些约束

def run(ctx, options):
    """返回 [(level, message)] 或 [(level, message, constraint_id)]。"""
    return [("fail", "handler 直接访问数据层：src/api.py:23", "ARCH-01")]
```

在 `project.json` 的 `checks` 数组登记它：

```json
"checks": [
  { "name": "layer_guard", "module": "checks/layer_guard.py",
    "options": { "forbidden": ["import db"], "scan_root": "src" } }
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

`extract` 产出 `facts/backend-routes.json`——**路由是算出来的，不是文档里手写的**：

```json
{
  "adapter": "py_api",
  "kind": "routes",
  "scope": "backend",
  "schema_version": "1.0",
  "items": [
    { "method": "GET",  "path": "/items",      "handler": "list_items" },
    { "method": "POST", "path": "/items",      "handler": "create_item" },
    { "method": "GET",  "path": "/items/{id}", "handler": "get_item" }
  ],
  "stats": { "total": 3 }
}
```

> `extract` 会列出契约层内置的全部抽取器（本版是 Java/Spring 与 Next.js），
> 但只有 `project.json` 的 `adapters` 里登记过的才会执行。内置的没被引用，就是没被用。

`project` 把 `rules/` `knowledge/` 渲染成 `.trae/rules/`——**这是 agent 真正读到的内容**。
投影层可以随时删掉重建。

### 6. 跑门禁

```bash
agentc check
```

```
  OK    [drift] 事实层与源码一致（2 份）
  OK    [gate] 1 条约束全部满足双判据
  OK    [enforcer] 1 条约束的执行指向一致
  OK    [evidence] 约束 1 个指针全部有效
  OK    [projection] trae：加载点与真源一致
  OK    [projection] 1 个 host 全部同步
  OK    [budget] 加载点体积 3019 B / 32768 B
  FAIL  [plugin:layer_guard] ARCH-01 —— handler 直接访问数据层：src/api.py:23 出现 'import db'；src/api.py:27 出现 'import db'
  SKIP  知识目录为空，或无参与校验的文件：.agent-contract/knowledge
  SKIP  [contract] 未配置 comparisons，跳过事实比对
  SKIP  [protected] protected.paths 为空，跳过
  SKIP  [validation] validation.commands 为空，跳过验收
========================================================================
结论：1 阻断，0 警告
```

**它真的拦住了，而且归因到了 `ARCH-01` 名下。** 退出码非 0，CI 里可以直接拦住。
体积数字随你的约束内容变，不用对上。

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
FAIL  [projection] trae：加载点与真源不一致 1 处（运行 cli.py project）：.trae/rules/architecture.md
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
agentc extract    # 先显式更新事实
agentc check      # 再校验
git add .agent-contract/facts # 和源码一起提交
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
投影层  .trae/rules、AGENTS.md …     生成物，可随时删
项目层  .agent-contract/             事实 / 台账 / 约束 / 知识 / 插件
契约层  本仓                          判据 / 格式 / 机制 / 空模板
```

依赖单向：投影层 ← 项目层 ← 契约层。契约层不含任何项目名，也不含领域概念。

归属判据只有一条：**换一个项目，这个文件会变吗？会 → 项目层，不会 → 契约层。**
判断不了就问第二个问题：换技术栈会变吗？会 → 抽取器。

## 门禁的三件事

只验"有没有违反规则"是不够的——所有规则都遵守，测试照样可以全红。

| 问题 | 配置 | 回答 |
|---|---|---|
| 有没有做不该做的 | `rules/` + `check/gate.py` | 违反了约束吗 |
| 做出来的对不对 | `validation.commands` | 测试 / lint / 类型检查过了吗 |
| 有没有动不该动的 | `protected.paths` | 越界了吗 |

`validation` 跑项目自己的命令（测试 / lint / 类型检查），把退出码与输出尾部落到
`ledger/evidence/validation.json`。`protected` 先由 `cli.py protect` 记一次基线，
之后任何改动都会被报出来：`mode=readonly` 阻断，`mode=evidence` 警告但要求补证据。

后两者都在项目层 `project.json` 里声明，契约层只执行、不判断。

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
agentc query kinds                    # 有哪些事实种类
agentc query items <kind> [scope]     # 某类事实的全部条目
agentc query find <kind> <片段>       # 在某类事实里找
agentc query grep <关键词>            # 全文检索事实层
agentc query mismatch                 # 两组事实的不一致清单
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

## 许可证

[MIT](LICENSE)。
