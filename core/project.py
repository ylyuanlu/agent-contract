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

import hashlib
import json
import os
import shutil

MANIFEST = "projection-manifest.json"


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
