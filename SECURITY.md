# 安全策略

## 支持范围

当前主版本（2.x）接受安全报告。旧版本只会在被真实项目使用时才回头看。

## 怎么报告

**不要开公开 issue。** 用 GitHub 的私密报告通道：

> 仓库页 → **Security** → **Report a vulnerability**

报告里请写清：平台（macOS / Linux / Windows 与版本）、复现步骤、影响，
以及你认为的严重程度。能给出最小复现仓库最好。

## 这个项目会碰什么

`agentc` 是本地 CLI，安装与运行时会：

- 读写 `~/.agent-contract/`（版本快照、`bin/`、`current`、`config`）；
- 在 POSIX 上向 `~/.zshrc` / `~/.bashrc` / fish 配置追加 PATH 行；
- 在 Windows 上修改**用户级** PATH 环境变量；
- 在项目里生成 `.agent-contract/` 与投影加载点（`.trae/rules/`、`AGENTS.md`）。

因此重点关注这几类问题：

| 类别 | 例子 |
|---|---|
| 任意文件写入 / 路径穿越 | 项目层配置或投影目标指向安装根之外、覆盖无关文件 |
| 命令注入 | 版本号、镜像地址、仓库 URL 被拼进 shell 命令 |
| 环境被静默篡改 | 重复安装不断往 rc 文件追加、改写非本工具写入的 PATH 片段 |
| 凭据泄漏 | 把含 token 的远端地址写进 `config` 或日志 |
| 供应链 | 安装过程执行未校验的远端代码 |

## 不承诺 SLA

这是个人维护的项目，不承诺修复时限。但**会影响用户机器的安全问题**会优先处理，
并在修复后于 [CHANGELOG.md](CHANGELOG.md) 里说明。
