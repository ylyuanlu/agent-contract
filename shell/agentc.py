#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agentc —— agent-contract 的版本调度入口。**唯一实现**。

装在 <安装根>/bin/agentc.py。POSIX 用同目录的 agentc（sh 薄壳）调它，
Windows 用 agentc.cmd（cmd 薄壳）调它——两个薄壳里没有逻辑。

它不是 cli.py 的软链：软链只能指向某一版，而这里要按项目声明的
contract_version 选版本。

用法（面向使用者）：
    agentc help                  完整命令清单
    agentc install [版本] [--local] [--force]
    agentc ls | current | use <ver> | which | doctor | version
    agentc init | extract | check | project | query | audit | retest
        | protect | selfcheck   项目命令，交由选定版本的 cli.py 执行

内部说明（本文件维护者看）：
    项目命令不在这里实现，而是转交选定版本的 cli.py——版本选择是本入口的唯一职责。
    `install --local` 装的是快照（复制文件），不是软链：改了工作区的 cli.py
    要重新 `install --local --force` 才生效。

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
import unicodedata

# 这个入口是哪一版的。
#
# 入口里的命令（help / install / use / remote）都实现在入口自己里，
# 只有项目命令才转发给快照——所以**入口的版本决定这些命令的行为**。
# 装完新版本却不更新入口，用户拿到的是"装了但没生效"。
#
# 这个常量让"入口是哪一版的"可以被查出来：agentc doctor 报它，
# 评估用例也靠它断言入口没被降级。
ENTRY_VERSION_MARKER = "0.3.2"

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


def _strip_v(v):
    """版本号两种写法都认：0.1.0 与 v0.1.0。

    目录名一律不带 v（那是 tag 的写法），所以查目录前先剥掉。
    """
    if v.startswith("v") and len(v) > 1 and v[1].isdigit():
        return v[1:]
    return v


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
            say("（未记录远端）")
            say("装其它版本时用得着：agentc remote set <git-url>")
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

    _install_version(want, force=force, local_install=local_install)
    return 0


def _install_version(want, force=False, local_install=False):
    """装一个版本。返回装出来的版本目录名（真实版本号）。

    目录名以这份代码自己声明的 CONTRACT_VERSION 为准，不看用户输入：
    `install 2.8.0` 只是"去取 v2.8.0"，写进目录名的仍是真实版本。
    """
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
                    "       首次安装时自动记录；地址记错了就改它：\n"
                    "         agentc remote set <git-url>")
            src, tmp, ref = _fetch(url, want)

        ver = kit.read_version(src)
        if not kit.VERSION_FMT.match(ver):
            die("这份代码读不到合法版本号（CONTRACT_VERSION）")
        kit.check_tag(ref, ver)

        dest = kit.snapshot(src, ROOT, ver, force=force)
        if not kit.read_current(ROOT):
            kit.write_current(ROOT, ver)
            say("已设为默认版本：%s" % ver)
        say("已安装 agent-contract %s -> %s" % (ver, dest))
        if kit.refresh_launchers(ROOT):
            say("入口已更新")
        return ver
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
    # 远端本身可能坏了（地址记错、仓库删了）。只说"用 ls-remote 看"会把人
    # 指进另一条同样失败的命令——两条路都堵死，用户只能干瞪眼。
    die("找不到版本 %s。\n"
        "       先看远端上有什么：agentc ls-remote\n"
        "       远端地址不对就改它：agentc remote set <git-url>" % want)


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
    if not has_version(_strip_v(v)):
        # 没装就装。用户说"用这个版本"是一句话，
        # 让他自己拆成 use + install 两步是把内部结构漏给了用户。
        # 装不上（远端没有这个 tag、远端坏了）再报错，并说清是哪一步。
        say("版本 %s 未安装，先装它 ..." % v)
        try:
            v = _install_version(v)
        except SystemExit:
            print("       装不上。用 agentc ls-remote 看远端上有哪些版本。",
                  file=sys.stderr)
            raise
    else:
        v = _strip_v(v)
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
    say("入口版本：%s" % ENTRY_VERSION_MARKER)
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
        # 多半是地址记错了（装自没有 origin 的目录时会记成本地路径）。
        # 直接给出改法，别让人自己猜。
        die("读取远端失败：%s\n"
            "       地址不对就改它：agentc remote set <git-url>" % url)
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


def _disp_width(s):
    """字符串的显示宽度：CJK 字符占两列。

    帮助文本里混着中文（<目录>、<子命令>），按字符数补空格会歪——
    眼睛看到的对齐和程序算出来的对齐不是一回事。
    """
    w = 0
    for ch in s:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def _help_table(rows):
    """把 (命令, 说明) 排成对齐的两列表。"""
    width = max(_disp_width(c) for c, _d in rows)
    out = []
    for cmd, desc in rows:
        # 手工补空格：%-*s 按字符数补，对中文无效
        pad = " " * (width - _disp_width(cmd))
        out.append("  agentc %s%s  %s" % (cmd, pad, desc))
    return out


def cmd_help():
    project_rows = [
        ("init <目录>", "生成项目层骨架，如 agentc init .agent-contract"),
        ("extract", "抽取事实：脚本从源码算出的真相"),
        ("project", "投影：真源 → agent 加载点（AGENTS.md）"),
        ("check", "门禁：约束、证据、漂移、投影、体积"),
        ("query <子命令>", "按需查事实，不把整份读进上下文"),
        ("audit", "退役审计清单（只出清单，不改文件）"),
        ("retest <约束ID>", "删除测试：摘掉一条约束，看世界是否变差"),
        ("protect", "记录受保护路径基线"),
        ("selfcheck", "自检契约层自身"),
    ]
    version_rows = [
        ("install [版本]", "安装某个版本（不给版本则装最新）"),
        ("install --local", "安装当前所在的工作区（开发用）"),
        ("ls-remote", "列出远端可安装版本"),
        ("ls", "列出已安装版本"),
        ("current", "当前默认版本"),
        ("use <版本>", "切换默认版本"),
        ("which", "本项目会使用哪个版本"),
        ("version", "当前会用的契约层版本"),
    ]

    print("agentc —— 工程契约层")
    print("")
    print("项目命令（在项目目录里跑）")
    for ln in _help_table(project_rows):
        print(ln)
    print("")
    print("版本命令（装版本、切版本）")
    for ln in _help_table(version_rows):
        print(ln)
    print("")
    print("版本选择：AC_CONTRACT_VERSION > 项目 project.json 的 contract_version > current")
    print("上手：agentc init .agent-contract，然后 agentc project && agentc check")
    print("")
    print("出问题时（平时不用管）")
    print("  agentc doctor            自检安装状态：装了什么、当前用哪个、远端地址")
    print("  agentc remote set <url>  改记下的仓库地址（远端搬家、或装坏版本时）")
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
