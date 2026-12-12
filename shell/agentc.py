#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agentc —— agent-contract 的版本调度入口。**唯一实现**。

装在 <安装根>/bin/agentc.py。POSIX 用同目录的 agentc（sh 薄壳）调它，
Windows 用 agentc.cmd（cmd 薄壳）调它——两个薄壳里没有逻辑。

它不是 cli.py 的软链：软链只能指向某一版，而这里要按项目声明的
contract_version 选版本。

用法：
    agentc install [--from-git <url>] [--version <ver>] [--force]
    agentc ls | current | use <ver> | which | doctor | version | help
    agentc <cli 子命令> ...        其余原样透传给选定版本的 cli.py

版本选择顺序（命中即停）：
    1. AC_CONTRACT_VERSION 环境变量
    2. 从当前目录向上找到 .agent-contract/project.json 的 contract_version
    3. <安装根>/current
第 2 步命中的版本若未安装，直接失败——绝不回退到 current。
跨版本的事实格式可能不同，静默用错版本会产出"看着正常、实际错误"的数据。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

# 装到 <安装根>/bin/ 后，kit.py 与 console.py 就在同目录。
# 在仓里跑时它们分别在 shell/ 与仓根——kit.py 会把两处都放进 sys.path。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kit  # noqa: E402  路径要在 sys.path 设好之后才能 import
import console  # noqa: E402

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩
console.enable_utf8_output()

ROOT = kit.launcher_root(__file__)
VERSIONS = os.path.join(ROOT, "versions")
CURRENT = os.path.join(ROOT, "current")


def say(msg):
    print(msg)


def die(msg):
    print("ERROR: %s" % msg, file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- 版本解析

def project_config():
    """从当前目录向上找 .agent-contract/project.json。找不到返回空串。"""
    d = os.getcwd()
    while True:
        cfg = os.path.join(d, ".agent-contract", "project.json")
        if os.path.isfile(cfg):
            return cfg
        parent = os.path.dirname(d)
        if parent == d:          # 到根了
            return ""
        d = parent


def project_version():
    """读项目声明的 contract_version（没声明则为空）。"""
    cfg = project_config()
    if not cfg:
        return ""
    try:
        with open(cfg, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return ""
    return str(data.get("contract_version") or "").strip()


def has_version(v):
    return os.path.isfile(os.path.join(VERSIONS, v, "cli.py"))


def resolve_version():
    """解析出该用哪个版本。返回版本号，或 'MISSING:<版本>'。"""
    env = os.environ.get("AC_CONTRACT_VERSION")
    if env:
        return env

    pv = project_version()
    if pv:
        if has_version(pv):
            return pv
        return "MISSING:%s" % pv

    return kit.read_current(ROOT)


def installed_joined():
    """已安装版本，空格分隔（去尾部空格，避免报错信息里挂一个多余空格）。"""
    return " ".join(kit.installed_versions(ROOT))


# ---------------------------------------------------------------- 子命令

def cmd_remote(args):
    if not args:
        u = kit.read_remote(ROOT)
        if u:
            say(u)
        else:
            say("（尚未配置远端）")
            say("用法：agentc remote set <git-url>")
            return 1
        return 0
    if args[0] == "set":
        if len(args) < 2:
            die("用法：agentc remote set <git-url>")
        kit.write_remote(ROOT, args[1])
        say("远端已设为 %s" % args[1])
        return 0
    die("用法：agentc remote [set <git-url>]")


def cmd_install(args):
    want = ""
    force = False
    local_install = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--local":
            local_install = True
        elif a == "--force":
            force = True
        elif a.startswith("-"):
            die("install: 未知参数 %s（用法：agentc install [版本]）" % a)
        else:
            if want:
                die("install: 只能指定一个版本")
            want = a
        i += 1

    tmp = ""
    try:
        ref = ""
        if local_install:
            src = os.getcwd()
            if not os.path.isfile(os.path.join(src, "cli.py")):
                die("--local 需要在 agent-contract 仓目录里执行")
        else:
            url = kit.read_remote(ROOT)
            if not url:
                die("尚未配置远端。\n"
                    "       首次安装由安装器自动记录；也可手动设置：\n"
                    "         agentc remote set <git-url>\n"
                    "       本地开发想安装当前工作区：agentc install --local")
            src, tmp, ref = _fetch(url, want)

        # 版本号以这份代码自己声明的 CONTRACT_VERSION 为准，
        # 不看用户输入：`agentc install 2.8.0` 只是"去取 v2.8.0"，
        # 写进目录名的仍是真实版本
        ver = kit.read_version(src)
        if not kit.VERSION_FMT.match(ver):
            die("这份代码读不到合法版本号（CONTRACT_VERSION）")
        kit.check_tag(ref, ver)

        dest = kit.snapshot(src, ROOT, ver, force=force)
        if not kit.read_current(ROOT):
            kit.write_current(ROOT, ver)
            say("已设为默认版本：%s" % ver)
        say("已安装 agent-contract %s -> %s" % (ver, dest))
        return 0
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def _fetch(url, want):
    """按版本号取一份代码。返回 (源码路径, 临时目录, 实际 ref)。

    版本号可写 2.8.0 或 v2.8.0，内部把两种 tag 命名都试一遍；
    也可能给的是提交号。
    """
    if not want:
        say("安装最新版本 ...")
        repo, tmp = kit.clone(url, "")
        return repo, tmp, ""

    tmp = tempfile.mkdtemp(prefix="agent-contract-")
    repo = os.path.join(tmp, "repo")
    for cand in ("v" + want, want):
        p = kit.run(["git", "clone", "--depth", "1", "--branch", cand, url, repo])
        if p is not None and p.returncode == 0:
            return repo, tmp, cand
        shutil.rmtree(repo, ignore_errors=True)

    # 也可能给的是提交号：完整克隆后 checkout
    p = kit.run(["git", "clone", url, repo])
    if p is not None and p.returncode == 0:
        p = kit.run(["git", "checkout", "-q", want], cwd=repo)
        if p is not None and p.returncode == 0:
            return repo, tmp, want

    shutil.rmtree(tmp, ignore_errors=True)
    die("找不到版本 %s。用 agentc ls-remote 看可用版本。" % want)


def cmd_ls():
    say("安装根：%s" % ROOT)
    say("")
    versions = kit.installed_versions(ROOT)
    if not versions:
        say("  （未安装任何版本）")
        say("")
        say("在 agent-contract 仓里执行：agentc install")
        return 0
    cur = kit.read_current(ROOT)
    for v in versions:
        if v == cur:
            say("  * %s   (current)" % v)
        else:
            say("    %s" % v)
    return 0


def cmd_use(args):
    if not args:
        die("用法: agentc use <版本>")
    v = args[0]
    if not has_version(v):
        die("未安装版本 %s（已安装：%s）" % (v, installed_joined()))
    kit.write_current(ROOT, v)
    say("已切换到 %s" % v)
    return 0


def cmd_current():
    v = kit.read_current(ROOT)
    if not v:
        say("（未设置 current）")
        return 1
    say(v)
    return 0


def cmd_which():
    v = resolve_version()
    if v.startswith("MISSING:"):
        miss = v[len("MISSING:"):]
        print("ERROR: 本项目声明 contract_version %s，但该版本未安装。" % miss,
              file=sys.stderr)
        print("       安装：agentc install %s" % miss, file=sys.stderr)
        print("       已安装：%s" % installed_joined(), file=sys.stderr)
        return 1
    if not v:
        die("无法确定版本：不在项目内，且未设置 current。先 agentc install")
    print(os.path.join(VERSIONS, v, "cli.py"))

    # 只在"回退到全局默认"时提示。项目自己声明了版本是正常路径，不吵。
    # 不提示的话，用户会以为项目钉住了版本，实际却跟着 agentc use 走。
    pv = project_version()
    if not os.environ.get("AGENTC_QUIET") and not pv \
            and not os.environ.get("AC_CONTRACT_VERSION"):
        if project_config():
            print("注意：本项目的 project.json 未声明 contract_version，"
                  "用的是全局默认 %s。" % v, file=sys.stderr)
            print('      补上 "contract_version": "%s" 可钉住，'
                  "不再受 agentc use 影响。" % v, file=sys.stderr)
        else:
            print("注意：当前目录不在任何项目层内，用的是全局默认 %s。" % v,
                  file=sys.stderr)
    return 0


def cmd_doctor():
    say("安装根：%s" % ROOT)
    say("python：%s" % sys.version.split()[0])
    say("已安装：%s" % installed_joined())
    say("current：%s" % (kit.read_current(ROOT) or "（未设置）"))
    say("本项目声明：%s" % project_version())
    v = resolve_version()
    if v.startswith("MISSING:"):
        say("将使用：（%s 未安装，见 agentc which 的报错）" % v[len("MISSING:"):])
    elif v:
        say("将使用：%s" % os.path.join(VERSIONS, v, "cli.py"))
    else:
        say("将使用：（无法确定，见 agentc which 的报错）")
    return 0


def cmd_ls_remote(args):
    url = args[0] if args else kit.read_remote(ROOT)
    if not url:
        die("尚未配置远端。用法：agentc remote set <git-url>")
    p = kit.run(["git", "ls-remote", "--tags", "--refs", url])
    if p is None or p.returncode != 0:
        die("读取远端失败：%s" % url)
    tags = []
    for line in (p.stdout or "").splitlines():
        if "refs/tags/" in line:
            tags.append(line.split("refs/tags/")[-1].strip())
    if not tags:
        say("（该远端还没有任何版本 tag）")
        say("")
        say("发布一个新版本：")
        say("  git tag v<版本> && git push --tags")
        return 0
    say("可安装版本：")
    say("")
    for t in tags:
        say("  %s" % t)
    say("")
    say("安装：agentc install <版本>")
    return 0


def cmd_help():
    print("""agentc —— agent-contract 版本调度

  agentc install [版本]       安装某个版本（不给版本则装最新）
  agentc install --local      安装当前所在的工作区（开发用）
  agentc ls-remote            列出远端可安装版本
  agentc ls                   列出已安装版本
  agentc current              当前默认版本
  agentc use <版本>           切换默认版本
  agentc which                本项目会使用哪个版本（含硬失败校验）
  agentc doctor               自检安装状态
  agentc remote [set <url>]   查看 / 设置远端地址
  agentc version              当前会用的契约层版本
  agentc <子命令> ...          透传给 cli.py（init/extract/check/project/query/audit/retest/protect/selfcheck）

版本选择：AC_CONTRACT_VERSION > 项目 project.json 的 contract_version > current""")
    return 0


def main(argv):
    if not argv:
        cmd_help()
        return 2

    sub = argv[0]
    rest = argv[1:]

    # `agentc <子命令> --help` 一律打印用法，不把 --help 透传给子命令
    if rest and rest[0] in ("-h", "--help"):
        return cmd_help()

    if sub == "install":
        return cmd_install(rest)
    if sub == "ls-remote":
        return cmd_ls_remote(rest)
    if sub == "remote":
        return cmd_remote(rest)
    if sub in ("ls", "list"):
        return cmd_ls()
    if sub == "use":
        return cmd_use(rest)
    if sub == "current":
        return cmd_current()
    if sub == "which":
        return cmd_which()
    if sub == "doctor":
        return cmd_doctor()
    if sub in ("help", "-h", "--help"):
        return cmd_help()
    if sub == "version":
        # 静默：version 只该输出一个版本号，不该带提示
        os.environ["AGENTC_QUIET"] = "1"
        cli = _cli_path()
        if cli is None:
            return 1
        return subprocess.call([sys.executable, cli, "version"])

    # 其余子命令透传
    cli = _cli_path()
    if cli is None:
        return 1
    return subprocess.call([sys.executable, cli] + [sub] + rest)


def _cli_path():
    """解析出该用哪个版本的 cli.py；解析不出来就报错退出（返回 None）。"""
    v = resolve_version()
    if v.startswith("MISSING:"):
        miss = v[len("MISSING:"):]
        print("ERROR: 本项目声明 contract_version %s，但该版本未安装。" % miss,
              file=sys.stderr)
        print("       安装：agentc install %s" % miss, file=sys.stderr)
        print("       已安装：%s" % installed_joined(), file=sys.stderr)
        sys.exit(1)
    if not v:
        die("无法确定版本：不在项目内，且未设置 current。先 agentc install")
    return os.path.join(VERSIONS, v, "cli.py")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
