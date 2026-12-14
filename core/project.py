#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影机制 —— 把项目层真源投影成各 agent 的加载点。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

## 投影器接口

一个投影器只需要做一件事：给出"每个加载点该写什么内容"。

    NAME = "your_platform"
    def outputs(ctx, opts) -> [(目标绝对路径, 内容字符串), ...]

其余的事（写盘、比对、清理、记账）由本文件统一处理。
接口之所以这么窄，是因为投影层必须"薄且可丢弃"：
新 agent 出现时，只需要写一个几十行的文件，不用重新实现一遍
差异比对与清理逻辑——那些逻辑出错一次就是误删文件。

两种典型形态：
    目录型  每个源文件 → 一个加载点文件（如 .trae/rules/xxx.md）
    单文件型 多个源文件 → 一个合并后的加载点（如仓库根的 AGENTS.md）

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。
"""

import fnmatch
import hashlib
import json
import os
import shutil

from core.context import FIELD_RE, is_skipped, parse_frontmatter

MANIFEST = "projection-manifest.json"
SCHEMAS_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "schemas")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def manifest_path(ctx, host):
    """投影清单路径。在项目层的 ledger/ 目录下，与其他台账同处。

    每个 host 一份清单——多 host 时共用一份会让后一个 host 的清理
    把前一个 host 的加载点删掉。
    """
    return os.path.join(ctx["ledger_dir"], "%s-%s" % (host, MANIFEST))


def load_manifest(ctx, host):
    """读回上次投影的清单。读不到返回空。"""
    path = manifest_path(ctx, host)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f) or {}
    except (OSError, ValueError):
        return {}


def _rel(ctx, path):
    return os.path.relpath(path, ctx["project_root"]).replace(os.sep, "/")


def collect(projector, ctx, opts):
    """调用投影器，取出 (目标路径, 内容) 列表。"""
    outs = projector.outputs(ctx, opts) or []
    return [(os.path.abspath(d), c if isinstance(c, bytes) else c.encode("utf-8"))
            for d, c in outs]


def match_any(name, patterns):
    """文件名是否命中任一模式（fnmatch 语法）。"""
    return any(fnmatch.fnmatchcase(name, p) for p in (patterns or ()))


def select_files(directory, ext=".md", only=None, include=None, exclude=None,
                 order=None, skip=None, rule_skip=None):
    """列出目录里该投影的文件名，已按加载优先级排好。

    三个选材键各司其职，语义不能混：

        only     白名单：在给定集合内选，绕开"下划线开头即跳过"的默认规则
        include  强制加入：在默认集合之上再补几个（典型用途：入口文件）
        exclude  排除：在最终结果里去掉

    默认集合 = 后缀匹配、去掉 host 级 `skip`、去掉项目级 `rule_files_skip`、
    去掉下划线开头的示例/模板文件。

    `order` 是**优先级声明**：真源的顺序就是加载顺序，agent 读到的优先级由此确定。
    只靠文件名排序等于把语义藏进文件名，改个名就悄悄改了优先级。
    """
    if not os.path.isdir(directory):
        return []
    only = list(only or ())
    include = list(include or ())
    exclude = list(exclude or ())
    order = list(order or ())
    skip = set(skip or ())

    present = [fn for fn in os.listdir(directory) if fn.endswith(ext)]

    if only:
        names = [fn for fn in present if match_any(fn, only)]
    else:
        names = [fn for fn in present if not is_skipped(fn, rule_skip)]

    names = [fn for fn in names if fn not in skip and not match_any(fn, exclude)]
    for fn in present:
        if fn in names or fn in skip or match_any(fn, exclude):
            continue
        if match_any(fn, include):
            names.append(fn)

    def rank(fn):
        for i, pat in enumerate(order):
            if fnmatch.fnmatchcase(fn, pat):
                return (i, fn)
        return (len(order), fn)

    return sorted(names, key=rank)


def constraint_field_names():
    """约束 schema 声明的字段名。

    渲染裁剪靠它区分"字段行"与"正文"：只有 schema 认得的键才会被裁掉，
    正文里恰好写成 `note: xxx` 的行不会被误删。
    **裁剪的边界由 schema 定义，不靠猜**。
    """
    from core.schema import load_schema
    schema = load_schema(SCHEMAS_DIR, "constraint") or {}
    return set((schema.get("properties") or {}).keys())


def selected_sources(ctx, opts):
    """按 sources 声明算出选中哪些真源文件。

    返回 [(相对项目层目录的路径, 该 source 的配置), ...]。
    带上 source 配置是因为投影目标可能逐 source 不同（目录型投影器就是如此），
    丢掉它就没法决定每个文件投到哪儿。

    投影器用它回答"我投了哪些真源"，投影校验拿它核对
    "每条参与门禁的约束都真的投出去了"。
    """
    cfg_dir = ctx["config_dir"]
    out = []
    for src in opts.get("sources", []):
        d = os.path.join(cfg_dir, src["dir"])
        for fn in select_files(
            d,
            ext=src.get("ext", ".md"),
            only=src.get("only"),
            include=src.get("include"),
            exclude=src.get("exclude"),
            order=opts.get("order", []),
            skip=opts.get("skip", []),
            rule_skip=ctx.get("rule_files_skip"),
        ):
            out.append(("%s/%s" % (src["dir"], fn), src))
    return out


def render_blocks(text, keep=None, known=None):
    """按字段白名单裁剪约束字段行；标题、正文、frontmatter 一律不动。

    `keep` 为 None 表示不裁剪（整份下发）。
    `known` 缺省取约束 schema 的字段名。

    被裁掉的字段（如 failure_mode 之外的 evidence / retirement_signal）是
    给门禁与删除测试看的维护元数据，agent 运行时用不上——它们留在真源里
    照常校验，只是不进加载点。**真源是权威，加载点是投影**。
    """
    if keep is None:
        return text
    known = constraint_field_names() if known is None else set(known)
    keep = set(keep)
    out = []
    for line in text.splitlines():
        m = FIELD_RE.match(line)
        if m and m.group(1) in known and m.group(1) not in keep:
            continue
        out.append(line)
    return "\n".join(out).rstrip() + "\n"


def strip_frontmatter(text):
    """去掉文件头 frontmatter，返回正文。

    合并型加载点里不能夹 frontmatter：它只在文件最开头有意义，
    夹在合并结果中间不但无效，还会被 agent 当成正文读进去。
    """
    _fields, body, _bad = parse_frontmatter(text)
    return body


def collisions(outputs):
    """多份真源抢同一个加载点。必须报出来。"""
    seen = {}
    for dst, _content in outputs:
        seen.setdefault(dst, []).append(dst)
    out = []
    for dst, srcs in seen.items():
        if len(srcs) > 1:
            out.append((dst, srcs))
    return out


def diff(ctx, outputs):
    """需要更新的 (目标路径, 内容) 列表，不写盘。"""
    out = []
    for dst, content in outputs:
        if not os.path.isfile(dst) or _file_sha(dst) != sha256_bytes(content):
            out.append((dst, content))
    return out


def _file_sha(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def apply(ctx, outputs, host="default"):
    """执行投影，返回 (写入数, 清理数, 加载点数)。

    清理只删**这个 host 上次投影写过、这次不再写**的文件。
    加载点目录里可能有别的工具托管的内容，全目录扫删会误删——
    投影器只对自己的产物负责。
    """
    manifest = {}
    written = 0
    for dst, content in outputs:
        manifest[_rel(ctx, dst)] = {"sha256": sha256_bytes(content)}
        if not os.path.isfile(dst) or _file_sha(dst) != sha256_bytes(content):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(content)
            written += 1

    prev = load_manifest(ctx, host)
    cleaned = 0
    for rel in sorted(prev):
        if rel in manifest:
            continue
        p = os.path.join(ctx["project_root"], rel)
        if os.path.isfile(p):
            os.remove(p)
            cleaned += 1

    os.makedirs(ctx["ledger_dir"], exist_ok=True)
    with open(manifest_path(ctx, host), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return written, cleaned, len(manifest)


def copy_text(src, dst):
    """复制一个文本文件，返回内容。源不存在返回 None。"""
    try:
        with open(src, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def remove_if_exists(path):
    try:
        if os.path.isfile(path):
            os.remove(path)
            return True
    except OSError:
        pass
    return False


def write_text(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def read_text(path):
    """读真源内容。

    用 utf-8-sig：带 BOM 的源文件按 utf-8 读会把 \ufeff 留在开头，
    投影出来的加载点中间就会夹一个不可见字符——agent 读到的内容与真源不一致，
    但逐行比对看不出来。
    """
    try:
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def copy_file(src, dst):
    shutil.copyfile(src, dst)
