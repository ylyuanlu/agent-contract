#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安装器 —— 把当前 clone（或远端仓）装成一个版本，并把 agentc 放上 PATH。

**跨平台的做法只有一处：逻辑只有这一份**（本文件 + shell/kit.py），
平台差异只体现在"怎么把 PATH 加进去"——POSIX 写 shell rc 文件，
Windows 改用户级 PATH 环境变量。版本目录、远端记录、版本号校验这些
逻辑在哪个平台上都跑同一段代码。

用法：
    python installer.py                       从当前目录安装
    python installer.py --from-git <url>      从远端安装（默认分支 HEAD）
    python installer.py --from-git <url> --ref v2.8.0
                                             装历史版本：--ref 接受 tag / 分支 / 提交号
    python installer.py --version <ver>       指定版本目录名（默认读该 ref 的 CONTRACT_VERSION）
    python installer.py --force               覆盖已存在的同名版本
    python installer.py --prefix <dir>        自定义安装根（默认 ~/.agent-contract）
    python installer.py --no-path             只装文件，不改 PATH

幂等：重复执行不会重复往 PATH 里加重复项。

对应关系：install.sh（POSIX）/ install.cmd（Windows）都只是本文件的薄壳。
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "shell"))
sys.path.insert(0, ROOT)

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import
import kit  # noqa: E402

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩
console.enable_utf8_output()


HELP = """\
安装器 —— 把一份 clone 装成版本，并把 agentc 放上 PATH。

用法：
  installer.py                       从当前目录安装
  installer.py --from-git <url>      从远端安装（默认分支 HEAD）
  installer.py --from-git <url> --ref v2.8.0
                                     装历史版本（tag / 分支 / 提交号）
  installer.py --version <ver>       指定版本目录名
  installer.py --force               覆盖已存在的同名版本
  installer.py --prefix <dir>        自定义安装根（默认 ~/.agent-contract）
  installer.py --no-path             只装文件，不改 PATH
"""


def parse_args(argv):
    """解析命令行参数。返回 dict。"""
    opts = {"from_git": "", "ref": "", "version": "", "prefix": "",
            "force": False, "no_path": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--from-git", "--ref", "--version", "--prefix"):
            if i + 1 >= len(argv):
                kit.die("%s 缺少参数" % a)
            opts[a[2:].replace("-", "_")] = argv[i + 1]
            i += 2
        elif a == "--force":
            opts["force"] = True
            i += 1
        elif a == "--no-path":
            opts["no_path"] = True
            i += 1
        elif a in ("-h", "--help"):
            print(HELP)
            sys.exit(0)
        else:
            kit.die("未知参数：%s" % a)
    return opts


def install(opts):
    prefix = opts["prefix"] or kit.install_root()
    tmp = ""
    try:
        # 1) 定位源码
        if opts["from_git"]:
            src, tmp = kit.clone(opts["from_git"], opts["ref"])
        else:
            src = ROOT
            if not os.path.isfile(os.path.join(src, "cli.py")):
                kit.die("本目录不是 agent-contract 仓（找不到 cli.py）")

        # 2) 版本号：以这份代码自己声明的为准
        version = opts["version"] or kit.read_version(src)
        if not kit.VERSION_FMT.match(version):
            kit.die("读不到合法版本号（得到 '%s'）。请用 --version <x.y.z> 指定"
                    % version)
        kit.check_tag(opts["ref"], version)

        # 3) 快照到版本目录
        dest = kit.snapshot(src, prefix, version, force=opts["force"])

        # 4) 装 agentc。入口取**这份代码**的那份。
        #    来源优先级：快照 → 安装器自己。
        #
        #    为什么优先快照：入口里的命令（help / install / use / remote）
        #    都实现在入口自己里，所以入口的版本决定这些命令的行为。
        #    用旧安装器装新版本时，若拿安装器自己那份旧入口，
        #    用户拿到的是"装了但没生效"——help 还是旧格式，use 也不会自动装。
        #
        #    为什么快照优先可能失败：历史版本的 shell/ 里没有 agentc.py
        #    （统一入口是后来才有的），那时退回安装器自己那份。
        if not kit.install_launchers(dest, prefix, fallback=ROOT):
            kit.install_launchers(ROOT, prefix)
        bin_dir = os.path.join(prefix, "bin")
        kit.say("==> 安装 agentc")
        kit.say("    %s" % bin_dir)

        # 4b) 已装版本里若有更新的入口，一并刷新（回滚时不该降级入口，
        #     所以取的是最新那个版本，不是刚装的那个）。
        if kit.refresh_launchers(prefix):
            kit.say("    入口已更新")

        # 5) 默认版本：current 是**文本文件**，内容就是版本号。
        #    不用符号链接——Windows 建链接要管理员/开发者模式，
        #    而且链接指向目录时读它的方式在各平台上还不一样。
        if kit.read_current(prefix):
            kit.say("    默认版本保持为：%s" % kit.read_current(prefix))
        else:
            kit.write_current(prefix, version)
            kit.say("    已设为默认版本：%s" % version)

        # 6) 记住远端地址，之后 agentc install <版本> 就不用再给地址
        remote = _remote_of(opts["from_git"], src)
        if remote:
            kit.write_remote(prefix, remote)
            kit.say("    远端已记录：%s" % remote)
        else:
            kit.say("    未记录远端：当前目录不是 git 仓，推不出仓库地址。")
            kit.say("    要装其它版本时先设地址：agentc remote set <git-url>")

        # 7) PATH
        kit.setup_path(bin_dir, opts["no_path"])
    finally:
        if tmp:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    print("""
安装完成。

  新开一个终端，然后验证：        agentc doctor

常用：
  agentc ls           已安装版本
  agentc use <ver>    切换默认版本
  agentc check        在项目里跑门禁（版本由 project.json 决定）""")


def _remote_of(from_git, src):
    """这次安装该记下哪个远端地址。返回空串表示"记不下来"。

    --from-git 就记它；否则记当前仓的 origin。

    没有 origin 时记本地路径——**前提是它真是个 git 仓**。
    是 git 仓时本地路径是合法远端（git ls-remote / clone 都认它），
    本地开发还能装本地其它 tag。
    不是 git 仓（拷贝、解压来的目录）时本地路径必然失败，
    记下来只会让用户之后每条远端命令都报错，还得自己猜哪一步坏了。
    这种情况下宁可现在就说"没记远端"。
    """
    if from_git:
        return from_git
    p = kit.run(["git", "-C", src, "remote", "get-url", "origin"])
    if p is not None and p.returncode == 0:
        url = (p.stdout or "").strip()
        if url:
            return url
    # 没有 origin：本地路径只有在它本身是 git 仓时才算合法远端
    p = kit.run(["git", "-C", src, "rev-parse", "--git-dir"])
    if p is not None and p.returncode == 0:
        return src
    return ""


def main(argv):
    if sys.version_info < (3, 8):
        kit.die("需要 python >= 3.8，当前 %s" % sys.version.split()[0])
    install(parse_args(argv))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
