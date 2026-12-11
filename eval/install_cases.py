#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安装链路的评估用例。

这一类用例不测 cli.py 子命令，而测"装起来之后能不能用"：
版本调度、硬失败、幂等。它们需要真实落盘（装到临时目录），所以与
eval/run.py 的用例分开跑——后者用的是轻量的 fixture 项目。

运行：python3 eval/install_cases.py [--only <片段>]
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
RESULTS = []


def _run(cmd, cwd=None, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def case_version_resolution():
    """项目声明的 contract_version 必须压过全局 current。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")

    # 装两个版本：2.0.0 与 2.1.0
    for v in ("2.0.0", "2.1.0"):
        code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                          "--no-path", "--version", v], cwd=ROOT)
        if code != 0:
            return "安装 %s 失败：%s" % (v, out)

    # 全局切到 2.1.0
    code, out = _run([os.path.join(home, "bin", "agentc"), "use", "2.1.0"],
                     env={"AC_HOME": home})
    if code != 0:
        return "use 失败：%s" % out

    # 造一个声明 2.0.0 的项目
    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, ".agent-contract"))
    with open(os.path.join(proj, ".agent-contract", "project.json"),
              "w", encoding="utf-8") as f:
        json.dump({"contract_version": "2.0.0", "root": ".."}, f)

    code, out = _run([os.path.join(home, "bin", "agentc"), "which"],
                     cwd=proj, env={"AC_HOME": home})
    if code != 0:
        return "which 失败：%s" % out
    if "versions/2.0.0" not in out:
        return "应按项目声明选 2.0.0（current 是 2.1.0），实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_hard_fail_missing_version():
    """项目声明没装的版本时必须硬失败，不得回退到 current。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                      "--no-path", "--version", "2.0.0"], cwd=ROOT)
    if code != 0:
        return "安装失败：%s" % out

    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, ".agent-contract"))
    with open(os.path.join(proj, ".agent-contract", "project.json"),
              "w", encoding="utf-8") as f:
        json.dump({"contract_version": "9.9.9", "root": ".."}, f)

    code, out = _run([os.path.join(home, "bin", "agentc"), "which"],
                     cwd=proj, env={"AC_HOME": home})
    if code == 0:
        return "应硬失败，实际退出码 0：%s" % out.strip()
    if "未安装" not in out:
        return "报错应说明该版本未安装，实际：%s" % out.strip()
    if "versions/2.0.0" in out:
        return "不得回退到已安装版本，实际输出了：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_env_overrides_project():
    """AC_CONTRACT_VERSION 必须压过项目声明（CI 用）。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    for v in ("2.0.0", "2.1.0"):
        code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                          "--no-path", "--version", v], cwd=ROOT)
        if code != 0:
            return "安装 %s 失败：%s" % (v, out)

    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, ".agent-contract"))
    with open(os.path.join(proj, ".agent-contract", "project.json"),
              "w", encoding="utf-8") as f:
        json.dump({"contract_version": "2.0.0", "root": ".."}, f)

    # 在任意目录、用环境变量指定 2.1.0
    code, out = _run([os.path.join(home, "bin", "agentc"), "which"],
                     cwd=tmp, env={"AC_HOME": home,
                                   "AC_CONTRACT_VERSION": "2.1.0"})
    if code != 0:
        return "which 失败：%s" % out
    if "versions/2.1.0" not in out:
        return "应按环境变量选 2.1.0，实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_install_idempotent():
    """重复安装同一版本不得破坏已有安装。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    home = os.path.join(tmp, "ac")
    cmd = [os.path.join(ROOT, "install.sh"), "--prefix", home,
           "--no-path", "--version", "2.0.0"]
    code, out = _run(cmd, cwd=ROOT)
    if code != 0:
        return "首次安装失败：%s" % out
    code, out = _run(cmd, cwd=ROOT)
    if code != 0:
        return "重复安装应成功（幂等），实际失败：%s" % out
    if not os.path.isfile(os.path.join(home, "versions", "2.0.0", "cli.py")):
        return "重复安装后 cli.py 不见了"
    code, out = _run([os.path.join(home, "bin", "agentc"), "version"],
                     env={"AC_HOME": home})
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
        import re as _re
        text = _re.sub(r'^CONTRACT_VERSION = "[^"]*"',
                       'CONTRACT_VERSION = "%s"' % ver, text, count=1, flags=_re.M)
        with open(ctx_py, "w", encoding="utf-8") as f:
            f.write(text)
        _run(["git", "add", "-A"], cwd=src, env=env)
        _run(["git", "commit", "-qm", ver], cwd=src, env=env)
        _run(["git", "tag", tag], cwd=src, env=env)
    return src


def case_install_history_ref():
    """--ref 必须能装出历史版本，而不是默认分支 HEAD。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v2.8.0", "2.8.0"), ("v3.0.0", "3.0.0")])
    home = os.path.join(tmp, "ac")

    code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                      "--no-path", "--from-git", repo, "--ref", "v2.8.0"], cwd=ROOT)
    if code != 0:
        return "安装 v2.8.0 失败：%s" % out
    if not os.path.isfile(os.path.join(home, "versions", "2.8.0", "cli.py")):
        return "应装成 versions/2.8.0，实际目录：%s" % os.listdir(
            os.path.join(home, "versions"))
    if os.path.exists(os.path.join(home, "versions", "3.0.0")):
        return "装成了 HEAD（3.0.0），--ref 没生效"

    code, out = _run([os.path.join(home, "bin", "agentc"), "version"],
                     env={"AC_HOME": home})
    if out.strip() != "2.8.0":
        return "安装后的版本应为 2.8.0，实际：%s" % out.strip()

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_reject_bad_tag():
    """tag 与代码里的 CONTRACT_VERSION 不一致时必须拒绝安装。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v9.9.9", "3.0.0")])   # 故意让 tag 与版本不符
    home = os.path.join(tmp, "ac")

    code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                      "--no-path", "--from-git", repo, "--ref", "v9.9.9"], cwd=ROOT)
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
    repo = _make_repo(tmp, [("v2.8.0", "2.8.0"), ("v3.0.0", "3.0.0")])
    home = os.path.join(tmp, "ac")
    code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                      "--no-path", "--version", "2.0.0"], cwd=ROOT)
    if code != 0:
        return "安装失败：%s" % out

    # 用源码里的 agentc，避免依赖已安装快照
    code, out = _run(["sh", os.path.join(ROOT, "shell", "agentc"), "ls-remote", repo],
                     env={"AC_HOME": home})
    if code != 0:
        return "ls-remote 失败：%s" % out
    for t in ("v2.8.0", "v3.0.0"):
        if t not in out:
            return "输出缺少 tag %s：%s" % (t, out.strip())

    shutil.rmtree(tmp, ignore_errors=True)
    return None


def case_install_by_version_only():
    """日常接口：agentc install 2.8.0 —— 不给地址、不给 --ref。"""
    tmp = tempfile.mkdtemp(prefix="ac-inst-")
    repo = _make_repo(tmp, [("v2.8.0", "2.8.0"), ("v3.0.0", "3.0.0")])
    home = os.path.join(tmp, "ac")
    agentc = ["sh", os.path.join(ROOT, "shell", "agentc")]
    env = {"AC_HOME": home}

    # 用一个空的安装根，先让 install.sh 记录远端
    code, out = _run([os.path.join(ROOT, "install.sh"), "--prefix", home,
                      "--no-path", "--from-git", repo], cwd=ROOT)
    if code != 0:
        return "install.sh 失败：%s" % out

    # 关键：只给版本号，地址从配置里取
    code, out = _run(agentc + ["install", "2.8.0"], env=env)
    if code != 0:
        return "agentc install 2.8.0 失败：%s" % out
    if not os.path.isfile(os.path.join(home, "versions", "2.8.0", "cli.py")):
        return "应装成 versions/2.8.0，实际：%s" % os.listdir(
            os.path.join(home, "versions"))

    # 写 v2.8.0 也要能装（同一个 tag 的两种写法）
    code, out = _run(agentc + ["install", "v2.8.0", "--force"], env=env)
    if code != 0:
        return "agentc install v2.8.0 失败：%s" % out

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
