#!/bin/sh
# 安装器 —— POSIX 薄壳。**这里没有逻辑**，逻辑全在 installer.py。
#
# Windows 用 install.cmd（cmd 薄壳），两个壳指向同一个实现。
#
# 用法：
#   ./install.sh                         从当前目录安装
#   ./install.sh --from-git <url>        从远端安装（默认分支 HEAD）
#   ./install.sh --from-git <url> --ref v2.8.0
#   ./install.sh --version <ver>         指定版本目录名
#   ./install.sh --force                 覆盖已存在的同名版本
#   ./install.sh --prefix <dir>          自定义安装根（默认 ~/.agent-contract）
#   ./install.sh --no-path               只装文件，不改 shell 配置
#
# 幂等：重复执行不会重复往 rc 里追加 PATH。

set -eu

self="$0"
while [ -L "$self" ]; do
    link=$(readlink "$self")
    case "$link" in
        /*) self="$link" ;;
        *)  self="$(dirname "$self")/$link" ;;
    esac
done
here=$(cd "$(dirname "$self")" && pwd)

# 被 PATH 找到时 $0 可能只是命令名（不含斜杠），dirname 会算成 "."。
# 这时只能靠当前目录找 installer.py——它就在仓库根，与 install.sh 同级。
case "$self" in
    */*) ;;
    *)
        if [ -f "$PWD/installer.py" ]; then
            here="$PWD"
        else
            printf 'ERROR: 找不到 installer.py（install.sh 应与它同级）\n' >&2
            exit 1
        fi
        ;;
esac

# 找 python：python3（POSIX 惯例）优先，退回 python（Windows 上的名字）。
if [ -n "${AGENTC_PYTHON:-}" ]; then
    PY="$AGENTC_PYTHON"
elif command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v python >/dev/null 2>&1; then
    PY=python
else
    printf 'ERROR: 找不到 python3 或 python\n' >&2
    exit 1
fi

exec "$PY" "$here/installer.py" "$@"
