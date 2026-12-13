# 版本与安装管理

> [README](../README.md) 只讲怎么把框架装上并跑通；本文件讲装上之后的版本调度。
> 判据与格式仍以 [CHARTER.md](../CHARTER.md) 为准，这里不重复。

安装做两件事：把代码装成**版本目录**，让 `agentc` 按**项目声明**调度版本。
理解这两件事，就能解释"装上了却用不了""为什么没用我指定的版本"这类问题。

## 日常只有四个命令

仓库地址在首次安装时就记住了，**不用再敲地址**：

```bash
agentc ls-remote        # 看有哪些版本可装
agentc install 0.2.0    # 装某个版本
agentc install          # 装最新
agentc use 0.2.0        # 切换全局默认
agentc ls               # 已装了什么
```

版本号写 `0.2.0` 或 `v0.2.0` 都行，内部会把两种 tag 命名都试一遍。

**`use` 会先装后切**：目标版本没装就先把它装下来，再切过去。
"用这个版本"是一句话，不该让用户自己拆成 install + use 两步。

为什么不是"先 install 再 use"更省事：
`install` **不保证**把 `current` 改成刚装的版本——它只在 `current` 为空时才设，
免得装个旧版本就把当前默认换掉。所以在 `current` 已有值时，
"install 完再 use 一下"是必须的两次操作，而 `use` 自己装掉这一步就没了。

注意区分两件事：`use` 是**你主动点名**某个版本，它装的是你指定的那一个。
项目自己声明的 `contract_version` 找不到时**不会**自动装——
那是静默改变正在跑的代码，必须硬失败（见下）。

## 地址记错了怎么办

记下的地址可能失效：远端搬了家，或当初装的是**没有 `origin` 的目录**
（拷贝来的、解压来的）。这两种情况下远端命令会失败，错误信息里会直接给出改法：

```bash
agentc remote              # 看当前记的是哪个
agentc remote set <新地址>  # 换仓库地址
```

装自非 git 目录时安装器**不记**地址——记一个本地路径看着像那么回事，
但 `git ls-remote <本地目录>` 必失败，留着只会让之后每条远端命令都报错。
这种情况安装时会直接说"未记录远端"。

## 版本是什么

**版本 = 仓库某个 tag 的代码快照。** `versions/0.2.0/` 里就是 `git checkout v0.2.0`
之后的那份文件，约 340 KB，与别的版本完全独立。

为什么是副本而不是"一份仓库切 tag"：切 tag 会让两个终端、或 agent 的并行检查
互相踢——A 项目要 0.1.0、B 项目要 0.3.0，谁后切谁生效，跑到一半的检查会读到
半新半旧的代码。副本换来的是"版本目录只读、并发安全"，代价只是几百 KB。

## 版本怎么选

`agentc` 按项目声明调度版本：

| 顺序 | 来源 |
|---|---|
| 1 | `AC_CONTRACT_VERSION` 环境变量（CI 用） |
| 2 | 从当前目录向上找到 `.agent-contract/project.json` 的 `contract_version` |
| 3 | `~/.agent-contract/current`（全局默认） |

**第 2 步命中的版本没装，直接失败**，并提示装哪个：

```
ERROR: 本项目声明 contract_version 0.2.0，但该版本未安装。
       安装：agentc install 0.2.0
       已安装：0.1.0
```

不回退到 `current`。跨版本的事实格式可能不同，静默用错版本会产出一批
"看着正常、实际错误"的 facts——这跟门禁对缺字段拒收是同一个原则。

### 为什么 `use` 会自动装，这里的版本不会

同样是"版本没装"，两种处理相反，区别在**谁点的名**：

- `agentc use 0.2.0` 是你**主动点名**要 0.2.0。装下来是照做的后半截。
- 项目声明的 `contract_version: 0.2.0` 是**配置里的一个字符串**，
  没人确认过它此刻是否还该生效。自动装它等于在门禁跑的时候悄悄换掉
  正在跑的代码——检查结果与被检查的东西对不上，比直接失败糟得多。

一个补全用户明确说出口的意图，一个替用户做决定。分得很清。

## 装指定版本

先看有哪些，再给版本号，就这两步：

```bash
agentc ls-remote        # 列出可安装版本

agentc install 0.1.0    # 装指定版本
agentc install          # 装最新
```

各版本并存，`agentc use` 切全局默认，项目里则由 `contract_version` 自动选。

`install` **不会**把 `current` 改成刚装的版本——只有 `current` 还空着时才设。
免得装个旧版本就把当前默认换掉。要切换就 `use`（它自己会先装后切）。

开发框架本身时，装当前工作区：

```bash
cd ~/dev/agent-contract && agentc install --local
```

**tag 与代码里的 `CONTRACT_VERSION` 必须一致**，否则拒绝安装：

```
ERROR: tag v9.9.9 与代码里的 CONTRACT_VERSION 0.3.0 不一致，拒绝安装
```

这条不是刁难。`versions/0.2.0` 这个名字的全部意义就是"这份代码的行为就是 0.2.0"；
tag 和代码对不上时，这个对应关系就断了，装进去等于给版本号撒谎。

## 升级与回滚

```bash
cd ~/dev/agent-contract && git pull     # 拿到新版
agentc install                          # 装成新版本目录（版本号见 agentc ls）
agentc use <新版本>                     # 切全局默认（没装的话 use 自己会装）
agentc use <旧版本>                     # 出问题回滚，旧版本还在
```

逐项目迁移：改 `project.json` 的 `contract_version`，再跑一次 `agentc check` 看迁移告警。

旧版本不自动删——升级不是单向门。

### 升级入口用安装器，不是 `agentc install`

`agentc` 入口（`bin/agentc.py`）里的命令——help / install / use / remote——
都实现在**入口自己**里，只有项目命令才转发给快照。所以**入口的版本决定这些命令的行为**。

装完新版本必须刷新入口，否则用户拿到的是"装了但没生效"：
help 还是旧格式、`use` 也不会自动装。

但**刷新做在安装器里，不在 `agentc install` 里**——因为用户机器上的入口是当初装的时候
带的那份，它自己没有刷新逻辑，用它装新版本时入口永远更新不了自己。
升级入口的路径是：

```bash
cd ~/dev/agent-contract && git pull
python3 installer.py                    # 重装，入口会换成最新的
```

`installer.py` 每次装版本都跑，且能用**快照里**的新入口来装（历史版本没有统一入口时
才退回安装器自己那份）。五份入口文件必须来自同一个版本——新入口配旧 kit.py，
新入口调 kit 里没有的函数就崩。

入口是哪一版的，看 `agentc doctor` 报的「入口版本」。

**发版时注意**：版本号写在两处——`core/context.py` 的 `CONTRACT_VERSION`
（契约层版本）与 `shell/agentc.py` 的 `ENTRY_VERSION_MARKER`（入口自己属于哪一版）。
它们本该是同一个数，漏改一处 doctor 就会报错的版本号。
评估用例 `INSTALL-18` 锁住这一点。

## 在 CI 里

CI 必须**显式指定版本**，不能用 `current`，否则同一份代码在不同机器上结果不同：

```bash
V=$(sed -n 's/.*"contract_version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
      .agent-contract/project.json | head -n1)

# 装到固定安装根，不改 PATH。
# --no-path 是 installer.py 的参数；agentc install 不接受它。
git clone --depth 1 https://github.com/ylyuanlu/agent-contract.git "$RUNNER_TEMP/agent-contract"
python "$RUNNER_TEMP/agent-contract/installer.py" --prefix "$HOME/.agent-contract" --no-path

# 项目钉的若不是刚装的这份版本，再补装一次
AC_CONTRACT_VERSION=$V "$HOME/.agent-contract/bin/agentc" install "$V"

# 绝对路径调用，不依赖 PATH；版本由 AC_CONTRACT_VERSION 钉住
AC_CONTRACT_VERSION=$V "$HOME/.agent-contract/bin/agentc" check
```

`$RUNNER_TEMP` 是 GitHub Actions 的临时目录，其它 CI 换成自己的即可。
Windows runner 上把最后两行换成 `%USERPROFILE%\.agent-contract\bin\agentc.cmd`。

## 卸载

安装只写了三处，删掉就干净了（没有守护进程、没有全局依赖）：

1. 删 `~/.agent-contract/`——版本快照、`bin/agentc*`、`current`、`config` 都在里面；
2. 删 shell 配置里 installer 追加的两行：注释 `# agent-contract` 和它下面那行
   `export PATH="<安装根>/bin:$PATH"`（fish 是 `set -gx PATH ... "<安装根>/bin" $PATH`），
   改完重开终端；
3. Windows：删用户 PATH 里的 `%USERPROFILE%\.agent-contract\bin`，再删同名目录。

项目层的 `.agent-contract/` 不受影响——它跟着项目走，进的是项目自己的 git。

## 为什么不用 submodule / pip

- **submodule 进项目**：违反 CHARTER §6"契约层不得进入项目"，且几十个项目各带一份副本必然版本分叉。
- **pip / pipx**：包管理器是全局单版本，做不到"按项目 `contract_version` 自动选版本"；
  还会给一个零构建步骤、零第三方依赖的仓引入 wheel 打包链。
- **软链式安装**：`cli.py` 早期用 `abspath` 解析自身，软链会把它算到软链所在目录而找不到
  `check/`。现已改 `realpath`，并有 `INST-02` 用例锁住。
