#!/bin/sh
# agent-contract 安装脚本 —— 把当前 clone（或远端仓）装成一个版本，并把 agentc 放上 PATH。
#
#   ./install.sh                         从当前目录安装
#   ./install.sh --from-git <url>        从远端安装（默认分支 HEAD）
#   ./install.sh --from-git <url> --ref v2.8.0
#                                        装历史版本：--ref 接受 tag / 分支 / 提交号
#   ./install.sh --version <ver>         指定版本目录名（默认读该 ref 的 CONTRACT_VERSION）
#   ./install.sh --force                 覆盖已存在的同名版本
#   ./install.sh --prefix <dir>          自定义安装根（默认 ~/.agent-contract）
#   ./install.sh --no-path               只装文件，不改 shell 配置
#
# 幂等：重复执行不会重复往 rc 里追加 PATH。

set -eu

PREFIX="${AC_HOME:-$HOME/.agent-contract}"
FROM_GIT=""
REF=""
VER=""
FORCE=0
NO_PATH=0

while [ $# -gt 0 ]; do
    case "$1" in
        --from-git) FROM_GIT="${2:-}"; shift 2 ;;
        --ref)      REF="${2:-}"; shift 2 ;;
        --version)  VER="${2:-}"; shift 2 ;;
        --prefix)   PREFIX="${2:-}"; shift 2 ;;
        --force)    FORCE=1; shift ;;
        --no-path)  NO_PATH=1; shift ;;
        -h|--help)  sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "未知参数：$1" >&2; exit 2 ;;
    esac
done

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

# 1) 依赖检查：python3 >= 3.8（用到 shutil.copytree(dirs_exist_ok=...)）
say "==> 检查 python3"
command -v python3 >/dev/null 2>&1 || die "找不到 python3"
PY_OK=$(python3 -c 'import sys; print(1 if sys.version_info >= (3, 8) else 0)')
[ "$PY_OK" = "1" ] || die "需要 python3 >= 3.8，当前 $(python3 --version 2>&1)"
say "    $(python3 --version 2>&1)"

# 2) 定位源码
TMP=""
if [ -n "$FROM_GIT" ]; then
    command -v git >/dev/null 2>&1 || die "使用 --from-git 需要 git"
    TMP=$(mktemp -d)
    if [ -n "$REF" ]; then
        say "==> 克隆 $FROM_GIT @ $REF"
        # tag 与分支都能用 --branch，且可配合 --depth 1
        if ! git clone --depth 1 --branch "$REF" "$FROM_GIT" "$TMP/repo" >/dev/null 2>&1; then
            # 提交号走不通 --branch：退回完整克隆后 checkout
            rm -rf "$TMP/repo"
            git clone "$FROM_GIT" "$TMP/repo" >/dev/null 2>&1 || die "克隆失败：$FROM_GIT"
            ( cd "$TMP/repo" && git checkout -q "$REF" ) >/dev/null 2>&1 \
                || die "检不出 ref：${REF}（可用 agentc remote-ls <url> 看有哪些 tag）"
        fi
    else
        say "==> 克隆 ${FROM_GIT}（默认分支 HEAD）"
        git clone --depth 1 "$FROM_GIT" "$TMP/repo" >/dev/null 2>&1 || die "克隆失败"
    fi
    SRC="$TMP/repo"
else
    SRC=$(cd "$(dirname "$0")" && pwd)
    [ -f "$SRC/cli.py" ] || die "本目录不是 agent-contract 仓（找不到 cli.py）"
fi

# 3) 确定版本：优先 cli.py version，读不到则从 core/context.py 兜底解析
#    （兜底是为了兼容还没有 version 子命令的旧提交）
VER_OF_SRC() {
    v=$(cd "$SRC" && python3 cli.py version 2>/dev/null | head -n 1) || true
    case "$v" in
        [0-9]*.[0-9]*.[0-9]*) ;;
        *) v="" ;;
    esac
    if [ -z "$v" ] && [ -f "$SRC/core/context.py" ]; then
        v=$(sed -n 's/^CONTRACT_VERSION[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' \
            "$SRC/core/context.py" | head -n 1)
    fi
    printf '%s' "$v"
}

if [ -z "$VER" ]; then
    VER=$(VER_OF_SRC)
fi
# 版本号必须是 x.y.z；否则（例如旧版本把帮助信息当输出）宁可停下
case "$VER" in
    [0-9]*.[0-9]*.[0-9]*) ;;
    *) die "读不到合法版本号（得到 '${VER}'）。请用 --version <x.y.z> 指定" ;;
esac

# tag 与代码里声明的版本必须一致。对不上说明这次发布本身是坏的：
# 打了 v2.8.0 的 tag，代码却仍是别的版本——装进去会让"版本号"失去意义。
if [ -n "$REF" ]; then
    case "$REF" in
        v[0-9]*.[0-9]*.[0-9]*)
            [ "${REF#v}" = "$VER" ] || die "tag $REF 与代码里的 CONTRACT_VERSION $VER 不一致。
       说明这次发布没有同步版本号；请先修正再发布，不要绕过。" ;;
    esac
fi

DEST="$PREFIX/versions/$VER"
say "==> 安装 agent-contract $VER"
say "    源：$SRC"
say "    目标：$DEST"

if [ -e "$DEST" ] && [ "$FORCE" -ne 1 ]; then
    say "    已存在。如需覆盖请加 --force"
else
    [ -e "$DEST" ] && rm -rf "$DEST"
    mkdir -p "$DEST"
    # 排除 .git / 缓存 / 评估临时目录，只装运行所需
    ( cd "$SRC" && tar -cf - \
        --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \
        --exclude='.tmp' --exclude='.DS_Store' . ) 2>/dev/null \
        | ( cd "$DEST" && tar -xf - ) || die "复制失败"
    [ -f "$DEST/cli.py" ] || die "复制后缺少 cli.py"
    say "    完成"
fi

# 4) 安装 agentc
say "==> 安装 agentc"
mkdir -p "$PREFIX/bin"
if [ -f "$DEST/shell/agentc" ]; then
    cp "$DEST/shell/agentc" "$PREFIX/bin/agentc"
else
    die "安装包里缺少 shell/agentc"
fi
chmod +x "$PREFIX/bin/agentc"
say "    $PREFIX/bin/agentc"

# 5) 首次安装时把 current 指向这个版本
if [ ! -e "$PREFIX/current" ]; then
    ln -s "versions/$VER" "$PREFIX/current"
    say "    已设为默认版本：$VER"
else
    say "    默认版本保持为：$(basename "$(readlink "$PREFIX/current")")"
fi

# 5.5) 记住远端地址，之后 agentc install <版本> 就不用再给地址
REMOTE_URL=""
if [ -n "$FROM_GIT" ]; then
    REMOTE_URL="$FROM_GIT"
elif git -C "$SRC" remote get-url origin >/dev/null 2>&1; then
    REMOTE_URL=$(git -C "$SRC" remote get-url origin)
else
    # 本地开发：没有 origin 就记本地路径，仍可装本地其它 tag
    REMOTE_URL="$SRC"
fi
if [ -n "$REMOTE_URL" ]; then
    mkdir -p "$PREFIX"
    if [ -f "$PREFIX/config" ]; then
        grep -v '^REMOTE=' "$PREFIX/config" > "$PREFIX/config.new" 2>/dev/null || true
        mv "$PREFIX/config.new" "$PREFIX/config"
    fi
    printf 'REMOTE=%s\n' "$REMOTE_URL" >> "$PREFIX/config"
    say "    远端已记录：$REMOTE_URL"
fi

# 6) 写 PATH（幂等）
if [ "$NO_PATH" -eq 0 ]; then
    LINE="export PATH=\"$PREFIX/bin:\$PATH\""
    for RC in "$HOME/.zshrc" "$HOME/.bashrc"; do
        [ -f "$RC" ] || continue
        if grep -Fq "$PREFIX/bin" "$RC" 2>/dev/null; then
            say "==> $(basename "$RC") 已有 PATH 配置，跳过"
        else
            printf '\n# agent-contract\n%s\n' "$LINE" >> "$RC"
            say "==> 已写入 $(basename "$RC")"
        fi
    done
else
    say "==> 跳过 shell 配置（按 --no-path）"
fi

[ -n "$TMP" ] && rm -rf "$TMP"

cat <<EOF

安装完成。

  新开一个终端，或执行：  export PATH="$PREFIX/bin:\$PATH"
  然后验证：              agentc doctor

常用：
  agentc ls           已安装版本
  agentc use <ver>    切换默认版本
  agentc check        在项目里跑门禁（版本由 project.json 决定）
EOF
