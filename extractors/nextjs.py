#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抽取器：Next.js / React 技术栈。

本文件属于抽取器（技术栈横切），**只认识 Next.js/React，不认识任何具体项目**。
API 目录、页面目录、请求封装位置、关心的依赖，全部来自配置（ctx.opt）。

产出 kind：
    api_literals  客户端接口调用字面量（与 routes 做契约比对）
    stack         技术栈实测值（版本、是否具备某能力）
    tree          页面模块目录结构
"""

import os
import re
import json

NAME = "nextjs"

# 匹配引号包裹的、看起来像接口路径的字面量。
# 配置项 api_prefix 决定前缀（默认 "api/"）。
def _literal_re(prefix):
    return re.compile(
        r"['\"`](%s[A-Za-z0-9_\-/${}./]+)['\"`]" % re.escape(prefix))


def _read_pkg(ctx):
    return ctx.read(ctx.scope_path("package.json"))


def _dep_version(pkg_text, name):
    """从 package.json 文本取依赖版本。

    不引入 json 解析失败风险：package.json 可能有注释或尾逗号时正则更稳。
    """
    m = re.search(r'"%s"\s*:\s*"([^"]+)"' % re.escape(name), pkg_text)
    return m.group(1) if m else None


# ---------------------------------------------------------------- api_literals

def _strip_js_comments(src):
    """移除 JS 行注释与块注释，保留字符串字面量内容。

    必要性：被注释掉的接口常量不是事实。api.js 里常留着一整段注释掉的
    旧接口定义（改接口路径时注释旧行），把它们算进 api_literals 会让
    比对报出"前端调了后端没有的接口"——而这些接口根本没人调。
    """
    out = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c in "\"'`":
            quote = c
            out.append(c)
            i += 1
            while i < n:
                out.append(src[i])
                if src[i] == "\\" and i + 1 < n:
                    out.append(src[i + 1])
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            end = src.find("\n", i)
            if end == -1:
                break
            out.append("\n" * src[i:end].count("\n"))
            i = end
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*/", i + 2)
            if end == -1:
                break
            out.append("\n" * src[i:end + 2].count("\n"))
            i = end + 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _extract_api_literals(ctx):
    """抽取接口调用字面量。

    配置项：
        api_dir      接口定义目录，默认 "api"（按你的项目结构填）
        api_prefix   接口前缀，默认 "api/"
        skip_files   跳过的文件名（如纯封装文件）
    """
    api_dir = ctx.opt("api_dir", "api")
    prefix = ctx.opt("api_prefix", "api/")
    skip = set(ctx.opt("skip_files", []))
    d = ctx.scope_path(api_dir)
    if not os.path.isdir(d):
        ctx.warn("接口目录不存在: %s" % api_dir)
        return []

    pat = _literal_re(prefix)
    seen = set()
    items = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".js") or fn in skip:
            continue
        src = _strip_js_comments(ctx.read(os.path.join(d, fn)))
        if not src:
            continue
        for m in pat.finditer(src):
            url = m.group(1)
            if url in seen:
                continue
            seen.add(url)
            items.append({
                "url": url,
                "file": os.path.join(api_dir, fn).replace(os.sep, "/"),
            })
    items.sort(key=lambda i: i["url"])
    return items


# ---------------------------------------------------------------- stack

def _extract_stack(ctx):
    """抽取技术栈实测值。

    配置项：
        deps_of_interest   ["next", "react", ...]   要记录的依赖
        capability_probes  { "has_eslint": {"type":"dir","path":"node_modules/eslint"} }
                           某目录/文件是否存在，代表某项能力是否可用
        ts_exts            默认 (".ts", ".tsx")
        skip_dirs          统计文件数时跳过的目录
        http_wrapper       请求封装文件相对路径
        success_field      响应中判定成功的字段名候选，如 ["code"]
        baseurl_sources    [ {"file": "<配置文件>", "needle": "<变量名>",
                              "describe": "<这个变量从哪来>"} ]
    """
    pkg = _read_pkg(ctx)
    items = []

    for dep in ctx.opt("deps_of_interest", []):
        items.append({
            "key": dep,
            "value": _dep_version(pkg, dep),
            "source": "package.json",
        })

    # 能力探针：某目录/文件是否存在，代表某能力是否可用
    for key, probe in (ctx.opt("capability_probes") or {}).items():
        p = ctx.scope_path(probe["path"])
        exists = os.path.isdir(p) if probe.get("type") == "dir" else os.path.isfile(p)
        items.append({"key": key, "value": exists, "source": probe["path"]})

    # TypeScript 文件数：0 表示纯 JS 项目，不该写 TS
    ts_exts = tuple(ctx.opt("ts_exts", (".ts", ".tsx")))
    skip_dirs = set(ctx.opt("skip_dirs", ("node_modules", ".next", ".git", "out")))
    ts_count = 0
    for dirpath, dirnames, files in os.walk(ctx.scope_root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        ts_count += sum(1 for f in files if f.endswith(ts_exts))
    items.append({"key": "typescript_files", "value": ts_count, "source": "文件系统扫描"})

    # HTTP 封装：导出名 + 成功判定字段 + baseURL 来源
    wrapper = ctx.opt("http_wrapper")
    if wrapper:
        src = ctx.read(ctx.scope_path(wrapper))
        if src:
            items.append({
                "key": "http_wrapper_exports",
                "value": sorted(set(re.findall(
                    r"export\s+(?:const|function)\s+(\w+)", src))),
                "source": wrapper,
            })
            for field in ctx.opt("success_field", []):
                if "res.data.%s" % field in src:
                    items.append({
                        "key": "http_success_field",
                        "value": field,
                        "source": wrapper,
                    })
                    break

    for spec in ctx.opt("baseurl_sources", []):
        if spec["needle"] in ctx.read(ctx.scope_path(spec["file"])):
            items.append({
                "key": "baseurl_source",
                "value": spec.get("describe", spec["file"]),
                "source": spec["file"],
            })
            break

    return items


# ---------------------------------------------------------------- tree

def _extract_tree(ctx):
    """抽取页面模块目录结构。

    配置项：
        page_dir       页面根目录，默认 "pages"（App Router 项目填 "app"）
    """
    page_dir = ctx.opt("page_dir", "pages")
    d = ctx.scope_path(page_dir)
    if not os.path.isdir(d):
        ctx.warn("页面目录不存在: %s" % page_dir)
        return []
    mods = sorted(x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)))
    return [{"name": m, "path": "%s/%s" % (page_dir, m)} for m in mods]


# ---------------------------------------------------------------- 入口

def extract(ctx):
    scope = ctx.opt("scope_label", "frontend")
    docs = []

    lits = _extract_api_literals(ctx)
    if lits:
        docs.append({
            "kind": "api_literals",
            "scope": scope,
            "items": lits,
            "stats": {"total": len(lits)},
        })

    stack = _extract_stack(ctx)
    if stack:
        docs.append({"kind": "stack", "scope": scope, "items": stack})

    tree = _extract_tree(ctx)
    if tree:
        docs.append({
            "kind": "tree",
            "scope": scope,
            "items": tree,
            "stats": {"module_count": len(tree)},
        })

    return docs
