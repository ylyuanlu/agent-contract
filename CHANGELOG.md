# 变更记录

格式沿用 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## 未发布

### 新增

- **知识台账。** `check` 新增 `ledger/knowledge.json`（状态索引与评估次数）与
  `ledger/knowledge-changes.jsonl`（新增/修改/恢复留痕）；已知知识条目消失但没有
  `"target": "knowledge"` 退役记录时阻断（未走退役流程），首跑仅建基线。
  与约束台账一样只记状态与变更，不度量知识读取次数。
- **知识重复 ID 检测。** `check` 发现多条知识使用同一标识时告警（不阻断），
  避免 ID 冲突静默发生（RL-20）。
- **audit 的 CI / 定时模板。** 新增 `docs/audit-workflow.yml`（GitHub Actions，
  每周定时 + 手动触发，有候选即失败并上传 `retirement-candidates.json`）；
  AUDIT.md 补充接入说明。
- eval 新增 RL-17～RL-20 覆盖知识状态索引、静默删除阻断、修改留痕与重复 ID 告警；
  RL-15 补验退役后再次 `check` 不误报静默删除。

## 0.4.0 - 2026-12-29

### 新增

- **退役闭环。** 补上“规则有入口也有出口”的承诺，实现依据见
  [docs/retirement-loop.md](docs/retirement-loop.md)：
  - `check` 追加 `ledger/check-history.jsonl`、维护 `ledger/constraints.json`，
    并阻断“约束消失但没有 `ledger/retirements.jsonl` 退役记录”的静默删除；
  - `agentc audit` 输出结构化退役候选 `ledger/retirement-candidates.json`
    （证据失效、两季零命中、无 enforcer、物理执行未验证；数据不足单独标注）；
  - 新增 `agentc selftest`：负样例自检（插件声明 `SELFTEST` 或 `NO_SELFTEST`），
    空壳插件判失败；新写/修改的机器执行约束在 `check` 时必须通过自检
    （首跑基线视为存量，不追溯拦截）；**插件内容变化同样触发**，未通过时
    `pending_selftest` 挂起并持续阻断，误删后原样恢复不触发；
  - 新增 `agentc retire <ID>`（约束与知识均可）：默认干跑；`--apply --approved-by <人>`
    事务化执行（删除规则/空文件、联动移除插件 `ENFORCES`、写退役记录、重投影、终检；
    终检失败回滚）；知识退役记录带 `"target": "knowledge"`；
  - `agentc audit --fail-on-candidates` 供 CI；审计输出新增 `knowledge_candidates`、
    `enforce_stats`、`escalation_rules`、`missing_provenance`，并检测重复
    `statement` / `failure_mode`；
  - `check` 对 `expires` 已过期的知识告警；
  - 新增 `ledger/constraint-changes.jsonl`：记录非基线的约束新增/修改/恢复事件与
    `provenance`。

### 变更

- `agentc retest` 改为只读干跑：在临时副本上删除，不改真源、不写台账；
  `--keep` 保留为兼容写法，内部委托给 `retire --apply`。
- `check` 默认跳过 validation 验收命令（避免每次检查都编译）；需要时显式加
  `agentc check --validate`；`retest` / `retire` 干跑内部跳过 validation 与 drift。
- **漂移检查不再写回事实层**：`check/drift.py` 改为调用 `core/extract.py --out <临时目录>`
  在临时目录重算后比对，事实层只由 `agentc extract` 写入（偿还 ROADMAP 欠账 G）。
- 模板检查插件补充 `SELFTEST` / `NO_SELFTEST` 说明。
- eval 新增 RL-01～RL-16 共 16 个用例（全套 56 例通过）；eval runner 增加
  `drop-block:` / `save:` / `restore:` 伪命令与 `files_unchanged` 断言。

> 退役闭环机制已实现并通过 eval，已在真实项目中完成一次完整退役验收（2026-12-29）。
> **升级提示**：项目层 `project.json` 的 `contract_version` 需同步改为 `0.4.0`。

## 0.3.2 - 2026-12-15

### 修复

- **事实指针的键名现在会被校验。** `evidence: facts/xxx.json#键` 此前只校验
  文件存在，`#` 后的键名写错也照样通过——锚点指向虚无，证据链是断的，
  而门禁看不出来。这类缺陷可以长期潜伏：规则看着有据可依，实际锚在不存在的东西上。
  现在键必须在该事实里真实存在（认三种形态：文档顶层键、条目的 `name`/`key` 值、
  条目内字段名），否则按指针失效处理。

  这条修的是框架自己的承诺：CHARTER §1 写着"证据指针失效即约束失效，门禁报错"，
  而事实指针这一类此前并没有真的在兑现它。

  ⚠️ 升级后，那些键名写错的约束会开始报错——它们本来就在指向虚无，
  报错是纠正，不是新增问题。

### 评估

- 新增 `EV-02`（事实指针的键不存在必须阻断）、
  `EV-03`（键真实存在必须放行，三种键形态都要认）两个用例。

## 0.3.1 - 2026-12-15

### 修复

- **抽取路由时不再丢接口。** 三处缺陷叠加，让事实层少记了大量真实存在的路由，
  比对时全被报成"前端调了后端没有的接口"。以下数字取自一个真实项目
  （后端 953 个 Controller 文件，抽取范围为 `acm-modules` + `adp-modules`）：
  - 方法级路径不带前导斜杠时（`@PostMapping("eps")`）整条被丢弃——
    Spring 照样认这个写法。**135 个文件、565 条路由**因此没进事实层。
  - 方法级 `@RequestMapping(method = RequestMethod.X)` 整类被丢弃——
    它就是一条路由。**77 个文件、232 条路由**因此没进事实层
    （其中 191 处带 `method` 属性）。
  - 类级基址取"文件里第一个 `@RequestMapping`"——没有类级映射时，
    会把方法级那条当基址，整批路由被拼上不存在的前缀。
    **478 个没有类级映射的文件**受此影响，其中 `PlanTaskController` 一个文件
    就有 170 条路由被拼错前缀。
- **客户端接口字面量不再把注释掉的常量算进去。** 改路径时注释掉的旧接口定义
  不是调用；算进去会报出根本不存在的接口。
- **后端路径变量按变量比，不再按字面量比。** 后端 `/items/{id}/detail`
  接受任意一段；前端传字面量时按字面量比对会报成"后端没这个接口"。

### 变更

- **台账 `note` 字段改写。** 原文案"既有不一致，非本次引入"把每条记录
  都说成与本次变更无关的旧账——但比对结果里既有真实缺口，也有引用侧已废弃的，
  性质要由人判断。新文案不再替人下结论。

### 评估

- 新增 `ROUTE-01`（类级基址）、`ROUTE-02`（无前导斜杠的动词映射）、
  `ROUTE-03`（带 method 的 `@RequestMapping`）、
  `ROUTE-04`（注释掉的客户端常量不是事实）、
  `ROUTE-05`（路径变量匹配字面量）五个用例。

## 0.1.0 - 2026-12-12

首个版本：契约层自身完整（判据、格式、机制、空模板、评估用例）。

- 三层职责与单向依赖
- 双判据准入（缺 `failure_mode` 或 `retirement_signal` 即拒收）
- `enforcer` 三方校验与项目层检查插件协议
- facts / ledger 分层与漂移检查
- 多 host 投影（`projection.hosts[]`），默认只投 `AGENTS.md`
- 删除测试（`retest`）与退役审计（`audit`）

### 变更

- 安装与版本调度改为单一 Python 实现（`installer.py` + 薄壳），支持 Windows；
  `install.sh` / `install.cmd` 只是薄壳，逻辑不再分两份。
- 模板 `adapters` 默认为空：`init → project → check` 首次运行即通过，
  接入前先确认链路是通的。完整配置示例移到 `template/project.json` 的 `_adapter_example`。
- README 重排：新增「快速开始」，版本调度与卸载下沉到 `docs/versioning.md`；
  与 CHARTER 重复的判据改为链接。
- 体积预算改为按**平台真实读取口径**计算：目录递归统计，新增 `budget.host_files`
  计入"平台会读、但框架不生成"的加载点（用户手工建的 `CLAUDE.md` 等）。
  原口径只算框架自己生成的文件，会在真实额度已满时误报"还有富余"，
  然后被平台静默截断——被截断的约束等于不存在。
  超限时输出明细（哪几个文件各占多少），不再只报总数。
- **默认加载点收敛为 `AGENTS.md` 一个**（原为 `.trae/rules/` + `AGENTS.md` 两份）。
  框架的约束没有作用域维度，两份投影只是把同一份内容放两处：
  会漂移，还双倍消耗平台的规则体积上限。
  移除 `.trae/knowledge` 投影（初版遗留，无平台读取证据）。
  决策见 `DECISIONS.md` D10，落地条件见 `ROADMAP.md` 欠账 C。
- `init` 完成后提示 Trae 用户打开「规则与记忆 > 导入设置」里的
  「将 AGENTS.md 包含在上下文中」——Trae 默认不导入 `AGENTS.md`，
  不开这个开关约束会静默失效。

### 修复

- 输出统一按 UTF-8 写出，修非 UTF-8 locale（如 Windows 英文环境的 cp1252）下打印中文崩溃。
- **带 UTF-8 BOM 的文件不再静默丢内容。** 按 `utf-8` 读会把 BOM 留成 `\ufeff`：
  规则文件首个标题若是约束本身（`## ARCH-01 ...`），标题识别失败，整条约束从门禁里消失，
  且不报错——只剩"结论：N 阻断"，没有任何一条说它被跳过。
  同样的读法影响抽取器（行首锚定的正则全部失配，抽取结果静默变空）、
  投影（`\ufeff` 被写进加载点正文）与 `selfcheck`（首行命中词漏检）。
  统一改为 `utf-8-sig`，对无 BOM 的文件行为不变。
- `init --help` 不再把 `--help` 当成目录名创建；`<子命令> --help` 只打印用法，不再透传。
- README 与代码不一致处：CI 片段改用 `installer.py` 的参数、命令表去掉 `agentc install`
  不支持的 `--no-path`、示例版本号改为实际存在的版本。

### 新增

- `CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`。
- `CHARTER.md` §1.3：各平台入口文件读取行为的事实表（2026-12 核实，附来源），
  与四条不随表变的判据——默认只投一个 host、加 host 的判据是"读不到"而非"有专属格式"、
  内容没有作用域维度时不投平台原生槽、体积预算按平台会读到的全部文件算。
  表会过期，判据不会。
- `DECISIONS.md` D10：两个加载点的职责划分、能力差异、为什么不生成 `CLAUDE.md`
  （Claude Code 有 `CLAUDE.md` 就不再读 `AGENTS.md`，且不报错）、三条触发条件。
- `ROADMAP.md` 欠账 C：平台原生规则槽与作用域，含"先给 schema 加 `scope`，
  再启用 host"的落地顺序。
- 约束里出现作用域字段（`scope` / `paths` / `globs` / `scene` 等）时，
  报错不再只说"未知字段"，而是指回已讨论的扩展点（D10 与欠账 C）——
  让时机到来时 agent 能自己发现该做这件事了。
- 评估用例 `BUDGET-01`：手工建的加载点必须计入体积预算（超限即阻断）。
- 评估用例 `GATE-04`：作用域字段必须拒收并指回 D10 与欠账 C。
- 评估用例 `BOM-01`：规则文件带 UTF-8 BOM 时门禁仍必须看到约束。
  评估器同步新增 `bom:<路径>` 伪步骤，用于把夹具重写成带 BOM 的形式——
  用例源码本身保持干净 UTF-8，否则"文件带 BOM"这件事就藏在夹具里，看不出在测什么。

## 0.3.0 - 2026-12-14

作用域落地，投影与预算按加载点分开。由第一个真实项目（阶段零）触发，
不是架构推演。决定与代价见 DECISIONS.md D11。

### 新增

- **约束支持 `scope`**：一条约束可以声明"只对匹配的文件生效"（glob，相对项目根）。
  声明位置是规则文件头的 frontmatter；块内也认，但同一文件内必须一致——
  目录型加载点一个文件只有一个 frontmatter。
- **`scope` 必须命中真实路径**：只校验通配符之前的静态前缀。
  写错一个字母不会报错、规则会静默空跑，这比拒收严重。
- **frontmatter 受门禁白名单校验**：允许 `scope` 加上各启用投影器 `FRONTMATTER`
  声明的键（平台专有键名因此只出现在投影器里，机制层不认识任何具体平台）。
  不校验的话，frontmatter 就是 schema 管不到的暗区。
- **加载点可声明 `fields`**：只下发 agent 运行时需要的字段。
  `evidence` / `retirement_signal` / `enforcer` / `provenance` 留在真源供门禁与
  删除测试使用，不进加载点。代价：agent 看不到退役条件，交给 `audit` / `retest`。
- **`sources[].only` / `include` / `exclude`** 三个选材键，语义分开：
  白名单 / 强制加入（入口文件） / 排除。
- **`hosts[].order`**：加载顺序改为显式声明。原先只能由文件名排序决定，
  而"顺序即优先级"是框架自己写下的语义——藏在文件名里等于不可审。
- 目录型投影器按 `scope` 生成平台 frontmatter（`alwaysApply: false` + `globs`）。

### 变更（破坏性）

- **`budget` 由标量改为按加载点分池**：
  `budget.dirs` / `extra_files` / `host_files` / `limit_bytes` → `budget.limits[]`。
  一个标量会让小的加载点挤死大的、大的放过小的。迁移：把原来三类路径拆成几条
  `{ name, paths, limit_bytes }`。旧形状会**阻断**并给出迁移提示，不做兼容层。
- **`budget` 新增覆盖校验**：projection 产出的每个加载点都必须被某个 `limits`
  条目覆盖，否则阻断。原先改一个 `target` 就能让预算漏算文件、报假富余。
- **`single_file` 不再接受 `entry_map`**：合并成一个文件时"给源文件改名"没有意义，
  而且它此前只被当作"是否跳过"的判据，value 从未生效——写了不生效比没写更坏。
  入口文件改用 `include`，顺序改用 `order`。目录型投影器仍支持 `entry_map`。
- **合并型加载点不再夹带 frontmatter**：它只在文件最开头有意义。
- 默认模板不再把 `knowledge/` 投进加载点：知识按 `trigger` 按需查，不该占常驻额度。

### 评估

- `GATE-04` 改写：从"断言 `scope` 被拒收"变为"断言命中真实路径时被接受"——
  一个用例从拒收翻转为接受，就是欠账还清的信号。
- 新增 `GATE-05`（scope 不命中真实路径必须拒收）、`GATE-06`（同文件 scope 不一致必须拒收）。
- 新增 `BUDGET-02`（加载点未被预算覆盖必须阻断）、`BUDGET-03`（分池后只报超限的那一池）。
- 新增 `PROJ-04`（`single_file` 收到 `entry_map` 必须拒绝）、`PROJ-05`（`order` 压过文件名排序）、
  `PROJ-06`（维护字段不进加载点，门禁仍按真源校验）。
- 新增 `PROJ-07`（目录型加载点的 frontmatter 格式）、`PROJ-08`（约束未被任何 host 选中必须阻断）。
- 评估器新增 `files_not_contain` 与 `files_in_order` 两种断言：
  顺序即优先级，用普通包含断言测不出来。

### 核实平台行为后的修正（2026-12-14）

- **目录型加载点的 frontmatter 必须空格分隔，且冒号后不能有空格。**
  按平台的解析实现实测：`alwaysApply: false\nglobs: x`（换行）只切出一个键值对，
  模式退化成 `Manual`——规则永远不自动激活；`globs: x`（冒号后有空格）会切成
  `"globs:"` 与 `"x"` 两段，globs 取到空数组——同样永不激活，且不报错。
  正确形态是 `alwaysApply:false globs:x`。源码里的 frontmatter 解析器两种写法都认。
- **投影新增覆盖校验**：参与门禁的约束若没被任何 host 选中，必须阻断。
  多 host 分域之后这是最危险的一类静默失效——约束不在任何加载点里，
  agent 看不到，而门禁与投影比对都不会报错。
- **Trae 导入 AGENTS.md 的开关当前默认已开**（`AI.rules.importAgentsMd`，默认值 `true`），
  旧版本默认关闭。`init` 的提示与文档相应更正。

## 0.2.0 - 2026-12-13

命令面向使用者：只说用户要关心的事，不解释内部结构。

### 变更

- `agentc help` 改为面向使用者的完整清单：分成「项目命令」与「版本命令」两组，
  每条写清用途，并给出一行上手路径。
  原先只写"其余原样透传给 cli.py"——那是内部实现细节，
  对使用者没有意义（用户不知道 `cli.py` 是什么，也不该知道）。
  帮助命令的职责是指导使用，不是解释内部结构。
  对齐按**显示宽度**算（中文占两列），`%-*s` 按字符数补空格对中文无效。
- `agentc remote` 从日常命令清单撤到「出问题时」。仓库地址由安装器自动记下
  （当前仓的 `origin`），日常根本不用碰——把它摆在日常清单里等于告诉用户
  "你需要管这个地址"，那是假的。留在排障位：地址确实会失效（远端搬家、
  装自没有 `origin` 的目录），那时才需要改。
- **远端地址记错时不再死胡同。** 以前 `ls-remote` 失败只说"读取远端失败"，
  `install` 失败只说"用 agentc ls-remote 看"——而 `ls-remote` 自己同样失败，
  两条路都堵死。现在三处报错都直接给出 `agentc remote set <git-url>`。
- **装自非 git 目录时不再记下必然失败的地址。** 以前把本地路径当远端记下
  （`REMOTE=C:\...\某个目录`），之后每条远端命令都失败。
  现在只有当本地目录本身是 git 仓时才记（那确实是合法远端），
  否则安装时就明说"未记录远端"。
- **`agentc use` 改成先装后切。** 用户说"用这个版本"是一句话，
  不该让他自己拆成 install + use 两步。
  关键在于 `install` **不会**把 `current` 改成刚装的版本（只在 `current` 为空时才设，
  免得装个旧版本就把默认换掉）——所以在 `current` 已有值时，
  "先 install 再 use"必然是两次操作，而 `use` 自己装掉这一步就没了。
  装不上时明确说清是哪一步不行，并指向 `agentc ls-remote`。
  项目声明的 `contract_version` 找不到时**仍然硬失败**：那是配置里的一个字符串，
  没人确认过它此刻是否还该生效，自动装它等于在门禁跑的时候悄悄换掉正在跑的代码。
  一个补全用户明确说出口的意图，一个替用户做决定。
- `agentc use` 现在认 `v0.2.0` 这种写法（`install` / `ls-remote` 本来就认），
  写进 `current` 的是目录名（不带 `v`）。

### 修复

- **装完新版本必须刷新入口，否则「装了但没生效」。**
  入口里的命令——help / install / use / remote——都实现在**入口自己**里，
  只有项目命令才转发给快照。所以入口的版本决定这些命令的行为：
  以前装完新版本，`bin/agentc.py` 还是当初安装器带的那份——
  help 还是旧格式、`use` 也不会自动装。
  现在装完版本顺带刷新入口，取**已装版本里最新的那个**的入口
  （装旧版本回滚时不该把入口降级回去）。
  刷新做在**安装器**里而不是 `agentc install` 里：用户机器上的入口是当初装的
  那份，它自己没有刷新逻辑，用它装新版本时入口永远更新不了自己（鸡生蛋）。
  升级入口的路径是 `python3 installer.py` 重装。
  入口的五份文件必须来自**同一个版本**——新入口配旧 `kit.py`，
  新入口调 kit 里没有的函数就崩。
- 评估用例 `INSTALL-17`：旧入口（旧 `kit.py` 也在内）装新版本时入口换不了自己，
  用安装器重装才换得动——锁住这个事实，免得以后有人以为 `agentc install`
  就能把旧入口换新。
- 入口增加 `ENTRY_VERSION_MARKER`，`agentc doctor` 报「入口版本」。
  入口是哪一版的，以前看不出来——而它决定 help / install / use / remote 的行为。
- 评估用例 `INSTALL-18`：入口的版本标记必须与 `CONTRACT_VERSION` 一致。
  两处各写一份版本号，手工维护两份，发版漏改一处 doctor 就报错的版本号。
- 评估用例不再从 git tag 取旧代码（`git show v0.1.0:...`）：
  CI 是浅克隆（`fetch-depth: 1`），拿不到 tag，用例会直接失败。
  旧版入口改为就地改出来——要测的是"入口里没有刷新逻辑"这个性质，
  与它是哪个版本无关。CI 同时加 `fetch-depth: 0`，让 tag 与版本历史可用。
- 评估用例 `INSTALL-13` 原是假绿：它先把 HEAD 装上，再 `use` 同一个版本，
  走的是"已装"分支，根本没测到"没装就装"。
  改为先装 0.2.0（`--ref` 指到那个 tag），再 `use` 没装的 0.3.0，
  并断言 0.3.0 事前确实没被装上。

### 新增

- 评估用例 `INSTALL-13`：`use` 没装的版本要装上并切过去；装不上要失败并指路。
- 评估用例 `INSTALL-14`：远端失效时 `ls-remote` / `install` 的报错都要指向 `remote set`。
- 评估用例 `INSTALL-15`：`use` 认 `v` 前缀，写进 `current` 的是目录名（不带 `v`）。
- 评估用例 `INSTALL-16`：装完新版本后入口必须被刷新（抹掉入口的新行为再装一次验证）。
- 评估用例 `INSTALL-17`：旧入口升级路径——旧入口装新版本换不了自己，
  用安装器重装才换得动。
- 评估用例 `INSTALL-18`：入口版本标记与 `CONTRACT_VERSION` 必须一致。
