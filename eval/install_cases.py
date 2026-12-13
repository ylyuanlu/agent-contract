#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安装链路的评估用例。

这一类用例不测 cli.py 子命令，而测"装起来之后能不能用"：
版本调度、硬失败、幂等。它们需要真实落盘（装到临时目录），所以与
eval/run.py 的用例分开跑——后者用的是轻量的 fixture 项目。

运行：python eval/install_cases.py [--only <片段>]

跨平台：这里**不调 shell**。安装与调度都直接用 Python 实现
（installer.py / shell/agentc.py），因为 Windows 上没有 sh，
依赖 sh 的用例在那边根本跑不起来。
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
INSTALLER = os.path.join(ROOT, "installer.py")
AGENTC = os.path.join(ROOT, "shell", "agentc.py")
RESULTS = []

sys.path.insert(0, ROOT)

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩
console.enable_utf8_output()


def _run(cmd, cwd=None, env=None):
    """跑一条命令。输出按 UTF-8 解码（不按系统 locale，见 kit.run 的理由）。"""
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _norm(text):
    """把路径分隔符统一成 /，让断言与平台无关。

    agentc which 打印的是真实路径，Windows 上是 `versions\\0.1.0\\cli.py`。
    断言里若写死 `versions/0.1.0`，就只在 POSIX 上成立。
    """
    return text.replace("\\", "/")


def _install(home, version, extra=None):
    """装一个版本到 home。"""
    cmd = [sys.executable, INSTALLER, "--prefix", home, "--no-path",
           "--version", version]
    if extra:
        cmd.extend(extra)
    return _run(cmd, cwd=ROOT)


def _agentc(home, args, cwd=None, env=None):
    """用装好的 agentc 跑一条子命令。"""
    e = {"AC_HOME": home}
    if env:
        e.update(env)
    return _run([sys.executable, os.path.join(home, "bin", "agentc.py")] + args,
                cwd=cwd, env=e)


def case_version_resolution():
    """项目声明的 contract_version 必须压过全局 current。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")

    # 装两个版本：0.1.0 与 0.2.0
    for v in ("0.1.0", "0.2.0"):
        code, out = _install(home, v)
        if code != 0:
            return "安装 %s 失败：%s" % (v, out)

    # 全局切到 0.2.0
    code, out = _agentc(home, ["use", "0.2.0"])
    if code != 0:
        return "use 失败：%s" % out

    # 造一个声明 0.1.0 的项目
    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, ".agent-contract"))
    with open(os.path.join(proj, ".agent-contract", "project.json"),
              "w", encoding="utf-8") as f:
        json.dump({"contract_version": "0.1.0", "root": ".."}, f)

    code, out = _agentc(home, ["which"], cwd=proj)
    if code != 0:
        return "which 失败：%s" % out
    if "versions/0.1.0" not in _norm(out):
        return "应按项目声明选 0.1.0（current 是 0.2.0），实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_hard_fail_missing_version():
    """项目声明没装的版本时必须硬失败，不得回退到 current。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, ".agent-contract"))
    with open(os.path.join(proj, ".agent-contract", "project.json"),
              "w", encoding="utf-8") as f:
        json.dump({"contract_version": "9.9.9", "root": ".."}, f)

    code, out = _agentc(home, ["which"], cwd=proj)
    if code == 0:
        return "应硬失败，实际退出码 0：%s" % out.strip()
    if "未安装" not in out:
        return "报错应说明该版本未安装，实际：%s" % out.strip()
    if "versions/0.1.0" in _norm(out):
        return "不得回退到已安装版本，实际输出了：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_env_overrides_project():
    """AC_CONTRACT_VERSION 必须压过项目声明（CI 用）。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    for v in ("0.1.0", "0.2.0"):
        code, out = _install(home, v)
        if code != 0:
            return "安装 %s 失败：%s" % (v, out)

    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, ".agent-contract"))
    with open(os.path.join(proj, ".agent-contract", "project.json"),
              "w", encoding="utf-8") as f:
        json.dump({"contract_version": "0.1.0", "root": ".."}, f)

    # 在任意目录、用环境变量指定 0.2.0
    code, out = _agentc(home, ["which"], cwd=tmp,
                        env={"AC_CONTRACT_VERSION": "0.2.0"})
    if code != 0:
        return "which 失败：%s" % out
    if "versions/0.2.0" not in _norm(out):
        return "应按环境变量选 0.2.0，实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_install_idempotent():
    """重复安装同一版本不得破坏已有安装。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "首次安装失败：%s" % out
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "重复安装应成功（幂等），实际失败：%s" % out
    if not os.path.isfile(os.path.join(home, "versions", "0.1.0", "cli.py")):
        return "重复安装后 cli.py 不见了"
    code, out = _agentc(home, ["version"])
    if code != 0 or not out.strip():
        return "安装后 version 不可用：%s" % out
    shutil.rmtree(tmp, ignore_errors=True)
    return None


def _make_repo(tmp, versions):
    """造一个带多个 tag 的本地仓，每个 tag 的 CONTRACT_VERSION 各不相同。

    versions: [(tag, version)]，按顺序提交，最后一个是 HEAD。
    返回仓路径。
    """
    src = os.path.join(tmp, "repo")
    shutil.copytree(ROOT, src,
                    ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".tmp"))
    ctx_py = os.path.join(src, "core", "context.py")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

    _run(["git", "init", "-q", "."], cwd=src)
    for tag, ver in versions:
        text = open(ctx_py, encoding="utf-8").read()
        text = re.sub(r'^CONTRACT_VERSION = "[^"]*"',
                      'CONTRACT_VERSION = "%s"' % ver, text, count=1, flags=re.M)
        with open(ctx_py, "w", encoding="utf-8") as f:
            f.write(text)
        _run(["git", "add", "-A"], cwd=src, env=env)
        _run(["git", "commit", "-qm", ver], cwd=src, env=env)
        _run(["git", "tag", tag], cwd=src, env=env)
    return src


def case_install_history_ref():
    """--ref 必须能装出历史版本，而不是默认分支 HEAD。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v0.3.0", "0.3.0"), ("v0.4.0", "0.4.0")])
    home = os.path.join(tmp, "ac")

    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo, "--ref", "v0.3.0"], cwd=ROOT)
    if code != 0:
        return "安装 v0.3.0 失败：%s" % out
    if not os.path.isfile(os.path.join(home, "versions", "0.3.0", "cli.py")):
        return "应装成 versions/0.3.0，实际目录：%s" % os.listdir(
            os.path.join(home, "versions"))
    if os.path.exists(os.path.join(home, "versions", "0.4.0")):
        return "装成了 HEAD（0.4.0），--ref 没生效"

    code, out = _agentc(home, ["version"])
    if out.strip() != "0.3.0":
        return "安装后的版本应为 0.3.0，实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_reject_bad_tag():
    """tag 与代码里的 CONTRACT_VERSION 不一致时必须拒绝安装。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v9.9.9", "0.4.0")])   # 故意让 tag 与版本不符
    home = os.path.join(tmp, "ac")

    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo, "--ref", "v9.9.9"], cwd=ROOT)
    if code == 0:
        return "应拒绝安装，实际成功：%s" % out
    if "不一致" not in out:
        return "报错应说明 tag 与版本不一致，实际：%s" % out.strip()
    if os.path.exists(os.path.join(home, "versions", "9.9.9")):
        return "拒绝后不得留下 9.9.9 目录"

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_remote_ls():
    """ls-remote 必须列出远端 tag。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v0.3.0", "0.3.0"), ("v0.4.0", "0.4.0")])
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    # 用源码里的 agentc，避免依赖已安装快照
    code, out = _run([sys.executable, AGENTC, "ls-remote", repo],
                      env={"AC_HOME": home})
    if code != 0:
        return "ls-remote 失败：%s" % out
    for t in ("v0.3.0", "v0.4.0"):
        if t not in out:
            return "输出缺少 tag %s：%s" % (t, out.strip())

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_install_by_version_only():
    """日常接口：agentc install 0.3.0 —— 不给地址、不给 --ref。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v0.3.0", "0.3.0"), ("v0.4.0", "0.4.0")])
    home = os.path.join(tmp, "ac")
    env = {"AC_HOME": home}

    # 用一个空的安装根，先让安装器记录远端
    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo], cwd=ROOT)
    if code != 0:
        return "安装器失败：%s" % out

    # 关键：只给版本号，地址从配置里取
    code, out = _run([sys.executable, os.path.join(home, "bin", "agentc.py"),
                      "install", "0.3.0"], env=env)
    if code != 0:
        return "agentc install 0.3.0 失败：%s" % out
    if not os.path.isfile(os.path.join(home, "versions", "0.3.0", "cli.py")):
        return "应装成 versions/0.3.0，实际目录：%s" % os.listdir(
            os.path.join(home, "versions"))

    # 写 v0.3.0 也要能装（同一个 tag 的两种写法）
    code, out = _run([sys.executable, os.path.join(home, "bin", "agentc.py"),
                      "install", "v0.3.0", "--force"], env=env)
    if code != 0:
        return "agentc install v0.3.0 失败：%s" % out

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_current_is_text_file():
    """current 指针必须是文本文件，不是符号链接。

    Windows 建软链要管理员/开发者模式——用软链做版本指针，等于
    Windows 用户装不上。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    cur = os.path.join(home, "current")
    if os.path.islink(cur):
        return "current 不该是符号链接"
    if not os.path.isfile(cur):
        return "current 应该是普通文件"
    with open(cur, encoding="utf-8") as f:
        if f.read().strip() != "0.1.0":
            return "current 内容应为版本号 0.1.0，实际：%r" % f.read().strip()

    # 切换默认版本后，文本内容跟着变
    code, out = _install(home, "0.2.0")
    if code != 0:
        return "安装 0.2.0 失败：%s" % out
    code, out = _agentc(home, ["use", "0.2.0"])
    if code != 0:
        return "use 失败：%s" % out
    with open(cur, encoding="utf-8") as f:
        if f.read().strip() != "0.2.0":
            return "use 之后 current 应为 0.2.0，实际：%r" % f.read().strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_old_launcher_upgrade_path():
    """用**旧入口 + 旧 kit.py** 装新版本：入口不会自动更新——这是架构决定的。

    旧入口与它依赖的零件里都没有刷新逻辑，而它要刷新的正是自己。
    这不是 bug，是"入口自带命令实现"这个架构的必然结果：
    旧代码没有那段逻辑，任何"让旧代码做新事"的办法都不存在。

    所以升级路径必须显式：用**安装器**装（安装器每次装版本都跑，
    且用的是新代码，它能把快照里的新入口装上去）。
    这条用例锁住这个事实，免得以后有人以为 `agentc install`
    就能把旧入口换新——它换不了。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v0.3.0", "0.3.0")])
    home = os.path.join(tmp, "ac")
    entry = os.path.join(home, "bin", "agentc.py")

    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo, "--ref", "v0.3.0"], cwd=ROOT)
    if code != 0:
        return "安装失败：%s" % out

    # 把入口和 kit.py 都换成**真的旧版**（v0.1.0 的）
    for name in ("agentc.py", "kit.py"):
        old = _run(["git", "show", "v0.1.0:shell/%s" % name], cwd=ROOT)
        if old[0] != 0:
            return "取不到 v0.1.0 的 shell/%s：%s" % (name, old[1].strip())
        with open(os.path.join(home, "bin", name), "w", encoding="utf-8") as f:
            f.write(old[1])

    # 用旧入口 + 旧 kit.py 装新版本：入口换不了自己
    code, out = _agentc(home, ["install", "0.3.0", "--force"])
    if code != 0:
        return "install 失败：%s" % out
    with open(entry, encoding="utf-8") as f:
        if "先装它" in f.read():
            return "旧入口居然能自己刷新（那说明架构变了，本用例要重写）"

    # 升级路径：再用**安装器**装一次，入口就换新了
    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo, "--ref", "v0.3.0"], cwd=ROOT)
    if code != 0:
        return "安装器重装失败：%s" % out
    with open(entry, encoding="utf-8") as f:
        if "先装它" not in f.read():
            return "用安装器重装后入口仍是旧的（升级路径不通）"

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_launcher_refreshed_after_install():
    """装完新版本，入口必须跟着更新。

    入口里的命令（help / install / use / remote）都实现在**入口自己**里，
    只有项目命令才转发给快照。所以入口的版本决定这些命令的行为——
    装完新版本却不更新入口，用户拿到的是"装了但没生效"：
    help 还是旧格式，use 也不会自动装。

    刷新做在**安装器**里：安装器每次装版本都跑，且用的是新代码。
    只做在入口里不够——用户机器上的入口是当初装的时候带的那份，
    它自己没有刷新逻辑，用它装新版本时入口永远更新不了（鸡生蛋）。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v0.2.0", "0.2.0"), ("v0.3.0", "0.3.0")])
    home = os.path.join(tmp, "ac")
    entry = os.path.join(home, "bin", "agentc.py")

    # 装 0.3.0：安装器应把入口换成**快照里那份**（0.3.0 的入口）
    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo, "--ref", "v0.3.0"], cwd=ROOT)
    if code != 0:
        return "安装失败：%s" % out

    # 入口里的 kit.py 必须也是快照那份——它是入口的依赖零件
    with open(os.path.join(home, "bin", "kit.py"), encoding="utf-8") as f:
        if "refresh_launchers" not in f.read():
            return "bin/kit.py 不是快照里那份（缺 refresh_launchers）"

    # 造一个"旧入口"，再用它装新版本
    with open(entry, encoding="utf-8") as f:
        text = f.read()
    with open(entry, "w", encoding="utf-8") as f:
        f.write(text.replace("先装它", "旧入口占位"))

    # 用这个旧入口装 0.3.0：入口自己会刷新（它自己那份 kit.py 有刷新逻辑）
    code, out = _agentc(home, ["install", "0.3.0", "--force"])
    if code != 0:
        return "install 失败：%s" % out
    with open(entry, encoding="utf-8") as f:
        if "先装它" not in f.read():
            return "装完新版本后入口没更新（仍是旧行为）"

    # 回滚不该把入口降级回去：装个旧版本，入口应仍是最新版的
    code, out = _agentc(home, ["install", "0.2.0", "--force"])
    if code != 0:
        return "安装旧版本失败：%s" % out
    with open(entry, encoding="utf-8") as f:
        if "先装它" not in f.read():
            return "装旧版本把入口降级了（应取最新已装版本的入口）"

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_use_installs_if_missing():
    """use 一个没装的版本：应该先装上再切过去。

    用户说"用 0.2.0"是一句话。让他自己拆成 install + use 两步，
    是把内部结构漏给了用户——而且 install 不会改 current（只在它为空时设），
    照着"先 install 再 use"的提示做完，current 还指着旧版本。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v0.2.0", "0.2.0"), ("v0.3.0", "0.3.0")])
    home = os.path.join(tmp, "ac")
    env = {"AC_HOME": home}

    # 只装 0.2.0（--ref 指到那个 tag），远端记成这个本地仓。
    # 刻意**不装** 0.3.0：否则 use 0.3.0 走的是"已装"分支，
    # 测不到"没装就装"这条路径（那样这条用例是假绿）。
    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo, "--ref", "v0.2.0"], cwd=ROOT)
    if code != 0:
        return "安装器失败：%s" % out
    if os.path.exists(os.path.join(home, "versions", "0.3.0")):
        return "前置条件不对：0.3.0 不该被装上"

    # use 一个没装的版本：应当装上并切换
    code, out = _agentc(home, ["use", "0.3.0"])
    if code != 0:
        return "use 未安装的版本应自动装上，实际失败：%s" % out.strip()
    if not os.path.isfile(os.path.join(home, "versions", "0.3.0", "cli.py")):
        return "use 应把版本装下来，实际目录：%s" % os.listdir(
            os.path.join(home, "versions"))
    with open(os.path.join(home, "current"), encoding="utf-8") as f:
        if f.read().strip() != "0.3.0":
            return "use 之后 current 应为 0.3.0，实际：%r" % f.read().strip()

    # 装不上时必须失败，且说清是哪一步不行
    code, out = _agentc(home, ["use", "9.9.9"])
    if code == 0:
        return "远端没有的版本应失败，实际退出码 0：%s" % out.strip()
    if "ls-remote" not in out:
        return "装不上时应指向 agentc ls-remote，实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_use_accepts_v_prefix():
    """use 要认 v0.1.0 这种写法（install / ls-remote 都认）。

    版本目录名不带 v（那是 tag 的写法），所以查目录前要剥掉。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    code, out = _agentc(home, ["use", "v0.1.0"])
    if code != 0:
        return "use v0.1.0 应成功，实际失败：%s" % out.strip()
    with open(os.path.join(home, "current"), encoding="utf-8") as f:
        if f.read().strip() != "0.1.0":
            return "current 应记为 0.1.0（目录名不带 v），实际：%r" % f.read().strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_remote_failure_points_to_fix():
    """远端坏了，错误信息必须指向"改远端"这唯一出路。

    远端地址是安装时自动记下的，可能记错（装了没有 origin 的目录、
    仓库搬家）。这时每条远端命令都会失败。如果报错只说"用 ls-remote 看"，
    而 ls-remote 自己同样失败，用户就被指进了死胡同。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    # 把远端改成一个不可达的地址，模拟"地址记错了"
    code, out = _agentc(home, ["remote", "set", os.path.join(tmp, "no-such-repo")])
    if code != 0:
        return "remote set 失败：%s" % out

    # ls-remote 失败时必须说得出怎么改
    code, out = _agentc(home, ["ls-remote"])
    if code == 0:
        return "远端不可达时 ls-remote 应失败，实际退出码 0：%s" % out.strip()
    if "remote set" not in out:
        return "ls-remote 报错应指向 agentc remote set，实际：%s" % out.strip()

    # install 失败时也必须说得出怎么改
    code, out = _agentc(home, ["install", "0.2.0"])
    if code == 0:
        return "远端不可达时 install 应失败，实际退出码 0：%s" % out.strip()
    if "remote set" not in out:
        return "install 报错应指向 agentc remote set，实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_launchers_present():
    """装完必须有两份入口：POSIX 薄壳与 Windows 薄壳。

    少一份就意味着有一个平台装上了却跑不起来。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    for name in ("agentc.py", "agentc", "agentc.cmd", "kit.py"):
        p = os.path.join(home, "bin", name)
        if not os.path.isfile(p):
            return "缺少入口文件：%s" % name

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_launcher_finds_own_root():
    """入口必须认自己的安装根，不靠 AC_HOME。

    装到 `--prefix <自定义目录>` 时，入口若只认 ~/.agent-contract，
    就成了"装上了却用不了"——它在那里找不到任何版本。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _install(home, "0.1.0")
    if code != 0:
        return "安装失败：%s" % out

    # 刻意不带 AC_HOME：入口只能靠自身位置认安装根
    env = {k: v for k, v in os.environ.items() if k != "AC_HOME"}
    p = subprocess.run([sys.executable, os.path.join(home, "bin", "agentc.py"),
                        "doctor"], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0:
        return "doctor 失败：%s" % out.strip()
    if "0.1.0" not in out:
        return "入口没认出自己装的版本：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_install_legacy_source():
    """首次安装就装一个"没有新入口文件"的旧代码，入口必须仍然装得上。

    入口是版本无关的调度器，要从**安装器自己**的 shell/ 取，不能从被装的
    快照里取——旧 tag 的 shell/ 里只有老 agentc，没有 agentc.py / kit.py。
    否则"首次就装历史版本"会直接失败。
    """
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = os.path.join(tmp, "repo")
    shutil.copytree(ROOT, repo,
                    ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".tmp"))
    # 模拟旧代码：shell/ 里只有老的 agentc
    for name in ("agentc.py", "kit.py", "agentc.cmd"):
        p = os.path.join(repo, "shell", name)
        if os.path.exists(p):
            os.remove(p)

    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    _run(["git", "init", "-q", "."], cwd=repo)
    _run(["git", "add", "-A"], cwd=repo, env=env)
    _run(["git", "commit", "-qm", "legacy"], cwd=repo, env=env)

    home = os.path.join(tmp, "ac")
    code, out = _run([sys.executable, INSTALLER, "--prefix", home, "--no-path",
                      "--from-git", repo], cwd=ROOT)
    if code != 0:
        return "从旧代码首次安装失败：%s" % out

    for name in ("agentc.py", "kit.py"):
        if not os.path.isfile(os.path.join(home, "bin", name)):
            return "入口应取自安装器自己的 shell/，实际缺少 %s" % name

    # 装完要真能用
    code, out = _agentc(home, ["doctor"])
    if code != 0:
        return "装完 agentc doctor 不可用：%s" % out

    shutil.rmtree(tmp, ignore_errors=True)
    return None


CASES = [
    ("INSTALL-01-version-resolution", case_version_resolution),
    ("INSTALL-02-hard-fail",         case_hard_fail_missing_version),
    ("INSTALL-03-env-override",      case_env_overrides_project),
    ("INSTALL-04-idempotent",        case_install_idempotent),
    ("INSTALL-05-history-ref",       case_install_history_ref),
    ("INSTALL-06-reject-bad-tag",    case_reject_bad_tag),
    ("INSTALL-07-ls-remote",         case_remote_ls),
    ("INSTALL-08-install-by-version", case_install_by_version_only),
    ("INSTALL-09-current-text-file", case_current_is_text_file),
    ("INSTALL-10-launchers-present", case_launchers_present),
    ("INSTALL-11-launcher-own-root", case_launcher_finds_own_root),
    ("INSTALL-12-legacy-source",     case_install_legacy_source),
    ("INSTALL-13-use-installs",      case_use_installs_if_missing),
    ("INSTALL-14-remote-fix-path",  case_remote_failure_points_to_fix),
    ("INSTALL-15-use-v-prefix",     case_use_accepts_v_prefix),
    ("INSTALL-16-launcher-refresh",  case_launcher_refreshed_after_install),
    ("INSTALL-17-old-launcher-up",   case_old_launcher_upgrade_path),
]


def main():
    only = None
    args = sys.argv[1:]
    if args and args[0] == "--only":
        only = args[1]

    failed = 0
    for name, fn in CASES:
        if only and only not in name:
            continue
        err = fn()
        if err:
            print("FAIL  %-32s %s" % (name, err))
            failed += 1
        else:
            print("PASS  %-32s" % name)

    print()
    print("安装用例：%d 通过，%d 失败" % (len(CASES) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
