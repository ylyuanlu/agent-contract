#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安装与版本调度共用的零件 —— **逻辑只有这一份**。

版本调度入口（agentc）与首次安装器（installer）做的事看着不同，
但用到的零件是同一批：复制版本目录、读版本号、克隆远端、记远端地址、
放 PATH。把它们收在一个模块里，是为了不出现"两处各写一份"。

这个模块**不属于契约层机制**——它不认识项目，也不参与判据
（见 CHARTER.md §7「安装与版本调度不属于契约层判据」）。
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

# 输出编码工具在仓根（console.py）。本文件在仓里时位于 shell/，
# 装好后位于 <安装根>/bin/——两种位置下它都不在同一个目录，
# 所以两处都放进 sys.path：装好后 console.py 也被拷进 bin/，
# 在仓里则从上一级（仓根）找到。
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.dirname(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩。
# 本模块自己打印（say/die），所以自己负责——不该指望调用方记得调。
console.enable_utf8_output()

# 版本号只写在 core/context.py 的 CONTRACT_VERSION 一处。
# 安装器与 agentc 都读它——不允许 tag / 文档 / 代码各写一份。
VERSION_RE = re.compile(r'^CONTRACT_VERSION\s*=\s*"([^"]*)"', re.MULTILINE)
VERSION_FMT = re.compile(r"^\d+\.\d+\.\d+")

# 复制版本目录时排除的东西：git 元数据、缓存、评估临时目录、macOS 残留。
EXCLUDE_NAMES = (".git", "__pycache__", ".tmp", ".DS_Store")
EXCLUDE_PATTERNS = ("*.pyc",)

# 安装后 agentc 相关的文件名。装到 <安装根>/bin/ 下。
# agentc.py 是唯一有逻辑的；agentc / agentc.cmd 是薄壳。
# console.py 在仓根（见 install_launchers），单独拷。
LAUNCHER_FILES = ("agentc.py", "kit.py", "agentc", "agentc.cmd")


def say(msg):
    print(msg)


def die(msg):
    print("ERROR: %s" % msg, file=sys.stderr)
    sys.exit(1)


def install_root():
    """安装根。AC_HOME 优先，其次 ~/.agent-contract。

    给安装器用：它知道自己在往哪个 prefix 装。
    """
    return os.environ.get("AC_HOME") or os.path.join(
        os.path.expanduser("~"), ".agent-contract")


def launcher_root(script_path):
    """版本调度入口该看哪个安装根。

    顺序：
        1. AC_HOME 环境变量（显式覆盖，测试与 CI 用）
        2. 脚本自身的位置——装在 <安装根>/bin/agentc.py 时，安装根就是它的上两级
        3. ~/.agent-contract

    第 2 步不能省：装到 `--prefix <自定义目录>` 时，入口必须认自己的
    安装根，否则它会去 ~/.agent-contract 里找版本——那里什么都没有，
    于是"装上了却用不了"。
    """
    env = os.environ.get("AC_HOME")
    if env:
        return env
    here = os.path.dirname(os.path.abspath(script_path))
    if os.path.basename(here) == "bin":
        return os.path.dirname(here)
    return os.path.join(os.path.expanduser("~"), ".agent-contract")


# ---------------------------------------------------------------- 复制与版本

def copy_tree(src, dest):
    """把 src 复制到 dest（已存在则合并）。排除 git 元数据与缓存。

    用 shutil 而不是 tar：tar 的 --exclude 语法在 GNU tar 与 BSD tar
    （macOS 自带）之间不一致，Windows 上还得另外装 tar。复制这件事
    没有平台差异，就不该交给平台差异最大的那个工具。
    """
    shutil.copytree(src, dest, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(*(EXCLUDE_NAMES + EXCLUDE_PATTERNS)))


def read_version(src):
    """读这份代码声明的版本号。

    优先读 core/context.py（版本号的唯一来源）；读不到时退回跑
    `cli.py version`，兼容还没有该子命令的旧提交。
    """
    ctx_py = os.path.join(src, "core", "context.py")
    if os.path.isfile(ctx_py):
        with open(ctx_py, encoding="utf-8", errors="ignore") as f:
            m = VERSION_RE.search(f.read())
        if m and m.group(1):
            return m.group(1)
    cli = os.path.join(src, "cli.py")
    if os.path.isfile(cli):
        p = run([sys.executable, cli, "version"])
        if p is not None and p.returncode == 0:
            out = (p.stdout or "").strip().splitlines()
            if out and VERSION_FMT.match(out[0].strip()):
                return out[0].strip()
    return ""


def run(cmd, cwd=None):
    """跑一条命令，输出按 UTF-8 解码。

    不给 encoding 时 subprocess 用系统 locale 编码解码：Windows 的
    非 UTF-8 locale 下解不出中文输出，UnicodeDecodeError 会让整个
    检查崩掉——比"解出一堆乱码"严重得多。
    """
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
    except OSError:
        return None


def clone(url, ref):
    """克隆一份代码到临时目录，返回 (仓库路径, 临时目录)。

    tag 与分支都能用 --branch 配合 --depth 1；提交号走不通 --branch，
    退回完整克隆后 checkout。
    """
    tmp = tempfile.mkdtemp(prefix="agent-contract-")
    repo = os.path.join(tmp, "repo")
    if ref:
        say("==> 克隆 %s @ %s" % (url, ref))
        p = run(["git", "clone", "--depth", "1", "--branch", ref, url, repo])
        if p is None or p.returncode != 0:
            shutil.rmtree(repo, ignore_errors=True)
            p = run(["git", "clone", url, repo])
            if p is None or p.returncode != 0:
                die("克隆失败：%s" % url)
            p = run(["git", "checkout", "-q", ref], cwd=repo)
            if p is None or p.returncode != 0:
                die("检不出 ref：%s" % ref)
    else:
        say("==> 克隆 %s（默认分支 HEAD）" % url)
        p = run(["git", "clone", "--depth", "1", url, repo])
        if p is None or p.returncode != 0:
            die("克隆失败：%s" % url)
    return repo, tmp


def check_tag(ref, version):
    """tag 与代码里声明的版本必须一致，否则拒绝安装。

    打了 v2.8.0 的 tag，代码却仍是别的版本——装进去会让"版本号"失去意义。
    """
    if not ref:
        return
    m = re.match(r"^v(\d+\.\d+\.\d+)", ref)
    if m and m.group(1) != version:
        die("tag %s 与代码里的 CONTRACT_VERSION %s 不一致。\n"
            "       说明这次发布没有同步版本号；请先修正再发布，不要绕过。"
            % (ref, version))


# ---------------------------------------------------------------- 状态文件

def read_current(root):
    """读当前默认版本号。

    current 是**文本文件**，内容就是版本号。不用符号链接：Windows 建
    链接要管理员或开发者模式，而且链接指向目录时读它的方式在各平台上
    还不一样。旧安装留下的软链也认——读它的目标路径 basename 即可。
    """
    path = os.path.join(root, "current")
    if os.path.islink(path):
        return os.path.basename(os.path.realpath(path))
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    return ""


def write_current(root, version):
    """把默认版本写进 current（文本文件，一行版本号）。"""
    path = os.path.join(root, "current")
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    with open(path, "w", encoding="utf-8") as f:
        f.write(version + "\n")


def read_remote(root):
    """读记下的远端地址。

    config 是 KEY=VALUE 的纯文本，一行一个键——不引入 JSON 是因为
    这个文件在 shell 侧也能读，别把它变成只对本实现友好的格式。
    """
    path = os.path.join(root, "config")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            if line.startswith("REMOTE="):
                return line[len("REMOTE="):].strip()
    return ""


def write_remote(root, url):
    """记下远端地址（幂等：已有就换掉，不重复追加）。"""
    path = os.path.join(root, "config")
    os.makedirs(root, exist_ok=True)
    lines = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="ignore") as f:
            lines = [ln for ln in f.read().splitlines()
                     if ln and not ln.startswith("REMOTE=")]
    lines.append("REMOTE=%s" % url)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def installed_versions(root):
    """已安装的版本号列表。"""
    vdir = os.path.join(root, "versions")
    if not os.path.isdir(vdir):
        return []
    out = []
    for name in sorted(os.listdir(vdir)):
        p = os.path.join(vdir, name)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "cli.py")):
            out.append(name)
    return out


# ---------------------------------------------------------------- PATH 配置

def _posix_rc_files():
    """可能需要写 PATH 的 POSIX shell 配置文件。

    zsh / bash / fish 各有各的写法，语法不同，不能写同一行。
    """
    home = os.path.expanduser("~")
    return [
        (os.path.join(home, ".zshrc"), 'export PATH="{bin}:$PATH"'),
        (os.path.join(home, ".bashrc"), 'export PATH="{bin}:$PATH"'),
        (os.path.join(home, ".config", "fish", "config.fish"),
         'set -gx PATH "{bin}" $PATH'),
    ]


def _posix_add_path(bin_dir):
    """往 shell rc 文件里幂等追加 PATH。返回写过的文件名列表。"""
    written = []
    for rc, tpl in _posix_rc_files():
        if not os.path.isfile(rc):
            continue
        with open(rc, encoding="utf-8", errors="ignore") as f:
            if bin_dir in f.read():
                say("==> %s 已有 PATH 配置，跳过" % os.path.basename(rc))
                continue
        with open(rc, "a", encoding="utf-8") as f:
            f.write("\n# agent-contract\n%s\n" % tpl.format(bin=bin_dir))
        say("==> 已写入 %s" % os.path.basename(rc))
        written.append(rc)
    return written


def _windows_add_path(bin_dir):
    """把 bin_dir 加进用户级 PATH 环境变量（写 HKCU\\Environment\\Path）。

    Windows 没有 rc 文件：PATH 是环境变量，所以改环境变量才是对应做法。
    写完广播 WM_SETTINGCHANGE，让已经开着的程序也能看到。
    """
    import ctypes
    import winreg  # 仅 Windows 可用

    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                         winreg.KEY_READ | winreg.KEY_WRITE)
    try:
        try:
            current, _ = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current = ""
        parts = [p for p in (current or "").split(";") if p]
        target = os.path.normcase(os.path.abspath(bin_dir))
        already = any(os.path.normcase(os.path.abspath(p)) == target for p in parts)
        if already:
            say("==> 用户 PATH 已有 %s，跳过" % bin_dir)
            return False
        parts.append(bin_dir)
        winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, ";".join(parts))
    finally:
        winreg.CloseKey(key)

    # 广播环境变量变更，新开的终端立即生效
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x1A, 0x0002
    result = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(
        HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
        SMTO_ABORTIFHUNG, 5000, ctypes.byref(result))
    say("==> 已加入用户 PATH：%s" % bin_dir)
    return True


def setup_path(bin_dir, no_path=False):
    """把 bin_dir 放上 PATH。返回是否改了环境（改了就需要重开终端）。"""
    if no_path:
        say("==> 跳过 PATH 配置（按 --no-path）")
        return False
    if sys.platform == "win32":
        changed = _windows_add_path(bin_dir)
        if changed:
            say("    新开一个终端后 PATH 生效")
        return changed
    written = _posix_add_path(bin_dir)
    if not written:
        say("==> 没有找到 shell 配置文件（~/.zshrc / ~/.bashrc / fish config）")
        say("    请手动把下面这行加进你的 shell 配置：")
        say('      export PATH="%s:$PATH"' % bin_dir)
    return False


# ---------------------------------------------------------------- 安装动作

def install_launchers(src_repo_root, root, fallback=None):
    """把入口装到 <安装根>/bin/。返回是否装成功。

    src_repo_root 是提供入口的仓根（**含 shell/ 与仓根的 console.py**）。

    fallback 是备用来源：src_repo_root 里缺入口时改用它。
    典型场景——历史版本的 shell/ 里没有 agentc.py（统一入口是后来才有的），
    装那种版本就得退回安装器自己那份，否则"首次就装历史版本"直接失败。

    **五份文件必须来自同一个版本**，不能逐个文件挑来源：
    新入口配旧 kit.py，新入口调 kit 里没有的函数就崩。
    所以先整体试 src_repo_root，不成套才整体换 fallback。

    入口有五份，但只有两份有逻辑：
        agentc.py    版本调度（唯一实现）
        kit.py       它依赖的共用零件
        agentc       POSIX 薄壳（sh）
        agentc.cmd   Windows 薄壳（cmd）
        console.py   输出编码（契约层与安装层共用）
    """
    def complete(base):
        """base 这份代码里，五份入口是否齐全。"""
        for name in LAUNCHER_FILES:
            if not os.path.isfile(os.path.join(base, "shell", name)):
                return False
        return os.path.isfile(os.path.join(base, "console.py"))

    if not complete(src_repo_root):
        if not fallback or not complete(fallback):
            die("安装器缺少入口文件（shell/ 下要有 %s，仓根要有 console.py）"
                % "、".join(LAUNCHER_FILES))
        src_repo_root = fallback

    bin_dir = os.path.join(root, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    for name in LAUNCHER_FILES:
        shutil.copyfile(os.path.join(src_repo_root, "shell", name),
                        os.path.join(bin_dir, name))
    # console.py 在仓根（契约层与安装层共用），装好后要跟入口同目录
    shutil.copyfile(os.path.join(src_repo_root, "console.py"),
                    os.path.join(bin_dir, "console.py"))
    if os.name != "nt":
        os.chmod(os.path.join(bin_dir, "agentc"), 0o755)
        os.chmod(os.path.join(bin_dir, "agentc.py"), 0o755)
    return True


def _ver_key(v):
    """版本号转成可比较的元组。认不出来返回 None。"""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", v)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def refresh_launchers(root):
    """把入口更新成"已装版本里最新的那个"提供的入口。返回是否刷新了。

    入口里的命令——help / install / use / remote——都实现在**入口自己**里，
    只有项目命令才转发给快照。所以入口的版本决定这些命令的行为：
    装完新版本却不更新入口，用户拿到的是"装了但没生效"——
    help 还是旧格式，use 也不会自动装。

    取**最新已装版本**的入口，而不是刚装那个：
    装一个旧版本（回滚）不该把入口降级回去。

    这个函数放在 kit 里，是为了让**安装器和入口都能调它**：
    安装器（首次安装、升级）与入口（agentc install）都要刷新。

    历史版本的 shell/ 里没有 agentc.py（统一入口是后来才有的），
    那种版本不参与竞争。返回是否刷新了。
    """
    versions_dir = os.path.join(root, "versions")
    if not os.path.isdir(versions_dir):
        return False
    best = None
    best_key = None
    for name in sorted(os.listdir(versions_dir)):
        d = os.path.join(versions_dir, name)
        if not os.path.isdir(d):
            continue
        if not os.path.isfile(os.path.join(d, "shell", "agentc.py")):
            continue
        k = _ver_key(name)
        if k is None:
            continue
        if best_key is None or k > best_key:
            best_key, best = k, d
    if best is None:
        return False

    shell = os.path.join(best, "shell")
    need = [os.path.join(shell, "agentc.py"),
            os.path.join(shell, "kit.py"),
            os.path.join(best, "console.py")]
    if not all(os.path.isfile(p) for p in need):
        return False
    bin_dir = os.path.join(root, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    for p in need:
        shutil.copyfile(p, os.path.join(bin_dir, os.path.basename(p)))
    for name in ("agentc", "agentc.cmd"):
        p = os.path.join(shell, name)
        if os.path.isfile(p):
            shutil.copyfile(p, os.path.join(bin_dir, name))
    if os.name != "nt":
        for name in ("agentc", "agentc.py"):
            p = os.path.join(bin_dir, name)
            if os.path.isfile(p):
                os.chmod(p, 0o755)
    return True


def snapshot(src, root, version, force=False):
    """把 src 快照成 <安装根>/versions/<version>/。"""
    dest = os.path.join(root, "versions", version)
    say("==> 安装 agent-contract %s" % version)
    say("    源：%s" % src)
    say("    目标：%s" % dest)
    if os.path.exists(dest) and not force:
        say("    已存在。如需覆盖请加 --force")
        return dest
    if os.path.exists(dest):
        shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)
    copy_tree(src, dest)
    if not os.path.isfile(os.path.join(dest, "cli.py")):
        die("复制后缺少 cli.py")
    say("    完成")
    return dest
