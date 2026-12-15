#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抽取器：Java + Spring 技术栈。

本文件属于抽取器（技术栈横切），**只认识 Java/Spring，不认识任何具体项目**。
项目相关的目录布局、模块命名、要观察的基类、注解清单，全部来自配置（ctx.opt）。

产出 kind：
    routes   HTTP 路由
    classes  基类/接口的真实结构（供规则指针校验）
    tree     模块分层结构
    env      profile、SQL 方言、JDK 特有包引用
"""

import os
import re
from collections import Counter

NAME = "java_spring"

# ---------------------------------------------------------------- 通用解析

MAPPING_ANY_RE = re.compile(r"@(Get|Post|Put|Delete|Patch|Request)Mapping\b")
CLASS_DECL_RE = re.compile(
    r"(?m)^[ \t]*(?:(?:public|protected|private|abstract|final|static)[ \t]+)*"
    r"(?:class|interface|enum)[ \t]+(\w+)")
STR_RE = re.compile(r"[\"']([^\"']*)[\"']")
REQ_METHOD_RE = re.compile(r"RequestMethod\.(\w+)")
NAMED_ARG_RE = re.compile(r"\s*([A-Za-z_]\w*)\s*=\s*(.*)$", re.S)


def _balanced(src, start):
    """从 src[start]（应为 '('）做括号配平，返回实参串。

    必要性：注解实参可能含嵌套括号或数组，直接正则贪婪会跨方法体。
    """
    depth = 0
    i = start
    while i < len(src):
        if src[i] == "(":
            depth += 1
        elif src[i] == ")":
            depth -= 1
            if depth == 0:
                return src[start + 1:i]
        i += 1
    return ""


def _line_of(src, pos):
    return src[:pos].count("\n") + 1


def _strip_comments(src):
    """移除 Java 注释，保留字符串字面量内容。

    必要性：被注释掉的声明（尤其是 IDE 留下的整段旧代码）不能算作事实。
    曾实测到注释里的方法被误当作真实成员，导致规则指针校验放过不存在的成员。
    """
    out = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        # 字符串字面量：原样保留（含其中的 // 与 /*）
        if c in '"\'':
            quote = c
            out.append(c)
            i += 1
            while i < n:
                if src[i] == "\\":
                    out.append(src[i:i + 2])
                    i += 2
                    continue
                out.append(src[i])
                if src[i] == quote:
                    i += 1
                    break
                if src[i] == "\n":      # 未闭合的引号不吞掉换行
                    i += 1
                    break
                i += 1
            continue
        # 块注释 /* ... */
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*/", i + 2)
            if end == -1:
                break
            # 保留换行，保证行号仍能对上原文
            out.append("\n" * src[i:end + 2].count("\n"))
            i = end + 2
            continue
        # 行注释 // ...
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            end = src.find("\n", i)
            if end == -1:
                break
            i = end
            continue
        out.append(c)
        i += 1
    return "".join(out)


# ---------------------------------------------------------------- 模块发现

def _discover_modules(ctx):
    """按配置发现模块。

    配置项：
        module_roots  模块根列表，每项：
            dir              模块所在目录（相对代码区根）
            include_prefix   只收以此开头的目录（省略则全收）
            strip_prefixes   从目录名中去掉的前缀，用于得到干净的模块名

        示例（目录名带统一前缀的项目）：
            [ { "dir": "modules", "include_prefix": "<你的前缀>-",
                "strip_prefixes": ["<你的前缀>-"] } ]
    """
    out = []
    for spec in ctx.opt("module_roots", []):
        d = ctx.scope_path(spec["dir"])
        if not os.path.isdir(d):
            ctx.warn("模块根不存在: %s" % spec["dir"])
            continue
        inc = spec.get("include_prefix")
        strip = spec.get("strip_prefixes", [])
        for mod in sorted(os.listdir(d)):
            mdir = os.path.join(d, mod)
            if not os.path.isdir(mdir):
                continue
            if inc and not mod.startswith(inc):
                continue
            name = mod
            for p in strip:
                name = name.replace(p, "")
            out.append({
                "name": name,
                "dir": os.path.join(spec["dir"], mod),
                "abs": mdir,
            })
    return out


# ---------------------------------------------------------------- routes

def _split_args(args):
    """按顶层逗号切分注解实参。

    每段返回 (name, text)：name 为 None 表示位置参数。
    括号、数组、字符串里的逗号不是分隔符——produces 之类属性值里带逗号很常见。
    """
    parts = []
    depth = 0
    cur = []
    i = 0
    n = len(args)
    while i < n:
        c = args[i]
        if c in "\"'":
            q = c
            cur.append(c)
            i += 1
            while i < n:
                cur.append(args[i])
                if args[i] == "\\" and i + 1 < n:
                    cur.append(args[i + 1])
                    i += 2
                    continue
                if args[i] == q:
                    i += 1
                    break
                i += 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(c)
        i += 1
    if cur:
        parts.append("".join(cur))
    out = []
    for p in parts:
        m = NAMED_ARG_RE.match(p)
        if m:
            out.append((m.group(1), m.group(2)))
        else:
            out.append((None, p.strip()))
    return out


def _parse_mapping(args):
    """解析映射注解实参。

    返回 (paths, methods, has_path_attr)：
        paths          路径字面量（数组形式会有多个）
        methods        HTTP 方法（@RequestMapping 的 method 属性）
        has_path_attr  是否声明过路径属性（未声明与声明了但不是字面量是两回事）
    """
    paths = []
    methods = []
    has_path_attr = False
    positional = []
    for name, text in _split_args(args):
        if name is None:
            positional.append(text)
        elif name in ("value", "path"):
            has_path_attr = True
            paths.extend(STR_RE.findall(text))
        elif name == "method":
            methods.extend(REQ_METHOD_RE.findall(text))
    if not has_path_attr and positional:
        has_path_attr = True
        paths.extend(STR_RE.findall(positional[0]))
    return paths, methods, has_path_attr


def _join_path(base, sub):
    """拼接类级基址与方法级路径。

    Spring 的规则是两者用 / 连接，与前导斜杠无关：
        ("login", "/user/info") -> "/login/user/info"
        ("", "/eps")           -> "/eps"
        ("/base", "eps")       -> "/base/eps"
    """
    b = (base or "").strip("/")
    s = (sub or "").strip("/")
    if not b:
        return "/" + s
    if not s:
        return "/" + b
    return "/" + b + "/" + s


def _class_decl_pos(src, stem):
    """类声明的位置（源码偏移）。

    优先取与文件名同名的类型——一个文件里可能有多个类型声明，
    认错类会把别的类的注解当成本类的类级映射。
    """
    first = None
    for m in CLASS_DECL_RE.finditer(src):
        if m.group(1) == stem:
            return m.start()
        if first is None:
            first = m.start()
    return first


def _scan_mappings(src):
    """正向扫描文件里的全部映射注解。

    返回 [(start, end, verb, args)]：
        start/end  注解在源码中的起止位置
        verb       Get/Post/Put/Delete/Patch/Request
        args       括号内的实参串（无括号时为空串）
    """
    out = []
    for m in MAPPING_ANY_RE.finditer(src):
        i = m.end()
        while i < len(src) and src[i] in " \t\r\n":
            i += 1
        if i < len(src) and src[i] == "(":
            depth = 0
            j = i
            while j < len(src):
                if src[j] == "(":
                    depth += 1
                elif src[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            out.append((m.start(), j + 1, m.group(1), src[i + 1:j]))
            continue
        out.append((m.start(), m.end(), m.group(1), ""))
    return out


def _class_level_mapping(src, decl, mappings):
    """定位类级 @RequestMapping。

    类级映射是"类声明之前、且与类声明之间只有注解和修饰符的那个"。
    判定不能只看位置——同一文件里可能有多个类，前一个类的方法级映射
    也在本类声明之前。用两者之间是否出现 '{' 或 ';' 来区分：
    类级映射与本类声明之间只有注解，不会出现这两种字符。

    返回 (起点, 实参串)；找不到返回 (None, "")。
    """
    if decl is None:
        return None, ""
    best = None
    for start, end, verb, args in mappings:
        if verb != "Request" or start >= decl:
            continue
        between = src[end:decl]
        if "{" in between or ";" in between:
            continue          # 属于前一个类的方法，不是本类的类级映射
        best = (start, args)
    return best if best else (None, "")


def _extract_routes(ctx, modules):
    """抽取 HTTP 路由。

    配置项：
        controller_suffix   默认 "Controller.java"
        route_prefix        网关加的前缀（仅记录，不参与内部路径拼接）
    """
    suffix = ctx.opt("controller_suffix", "Controller.java")
    routes = []
    for m in modules:
        for path in ctx.walk(m["dir"], ext=(".java",)):
            if not path.endswith(suffix):
                continue
            src = _strip_comments(ctx.read(path))
            if not src:
                continue
            stem = os.path.basename(path)[:-len(".java")]

            decl = _class_decl_pos(src, stem)
            mappings = _scan_mappings(src)
            class_start, class_args = _class_level_mapping(src, decl, mappings)
            base_paths, _m, _h = _parse_mapping(class_args)
            bases = base_paths or [""]

            for start, end, verb, args in mappings:
                if start == class_start:
                    continue          # 类级映射本身不产生路由
                paths, methods, has_attr = _parse_mapping(args)
                if verb == "Request":
                    meths = methods or ["ANY"]
                else:
                    meths = [verb.upper()]
                if not paths:
                    if has_attr:
                        continue      # 路径不是字面量，取不到，跳过
                    paths = [""]
                for base in bases:
                    for pv in paths:
                        for meth in meths:
                            routes.append({
                                "method": meth,
                                "path": _join_path(base, pv),
                                "module": m["name"],
                                "file": ctx.rel(path),
                            })
    routes.sort(key=lambda r: (r["module"], r["path"], r["method"]))
    return routes


def _route_stats(routes, verb_tails=()):
    """路由的统计特征。

    verb_tails 由配置给出：路径末段是这些词时，记一笔"用动词当路径尾"。
    它属于项目自己的接口命名惯例，不是技术栈常识，所以不内置任何取值。
    """
    by_method = Counter(r["method"] for r in routes)
    by_module = Counter(r["module"] for r in routes)
    verbs = set(verb_tails or ())
    verb_tail = 0
    param_tail = 0
    for r in routes:
        last = r["path"].rstrip("/").split("/")[-1]
        if last in verbs:
            verb_tail += 1
        elif last.startswith("{") or last == "":
            param_tail += 1
    return {
        "total": len(routes),
        "by_method": dict(by_method),
        "by_module": dict(by_module),
        "path_tail_is_verb": verb_tail,
        "path_tail_is_param": param_tail,
    }


# ---------------------------------------------------------------- classes

def _extract_classes(ctx):
    """抽取指定基类的真实结构。

    配置项：
        base_classes  { "YourBaseEntity": "相对代码区的路径", ... }
    """
    out = []
    for name, relpath in (ctx.opt("base_classes") or {}).items():
        path = ctx.scope_path(relpath)
        src = _strip_comments(ctx.read(path))
        if not src:
            out.append({"name": name, "exists": False})
            continue
        info = {"name": name, "exists": True, "file": ctx.rel(path)}
        info["extends"] = re.findall(r"extends\s+([\w.]+)", src)
        info["columns"] = re.findall(r'@Column\(\s*name\s*=\s*"([^"]+)"\s*\)', src)

        # 字段可能带初始值（如 `flag = 0L`），兼容可选的 "= ..." 与分号
        info["fields"] = re.findall(
            r"(?:protected|private|public)\s+(?:static\s+)?(?:final\s+)?"
            r"[\w<>,\.\[\]\s]+?\s+(\w+)\s*(?:=[^;]*)?;",
            src, re.MULTILINE)

        # 方法：返回类型与泛型可能跨行
        meth = re.findall(
            r"public\s+(?:static\s+)?(?:<[^>]*?>\s+)?"
            r"([\w<>,\.\[\]\s]+?)\s+(\w+)\s*\(",
            src, re.MULTILINE)
        info["methods"] = sorted({m[1] for m in meth})
        info["members"] = sorted(set(info["methods"]) | set(info["fields"]))
        out.append(info)
    return out


# ---------------------------------------------------------------- tree

def _extract_tree(ctx, modules):
    """抽取模块分层结构与实际继承的基类。

    配置项：
        layers       [ {"dir": "controller", "role": "controller"}, ... ]
        annotations  ["@Transactional", ...]   统计用
        impl_suffix  默认 "ServiceImpl.java"
    """
    layers_cfg = ctx.opt("layers", [])
    anns = ctx.opt("annotations", [])
    impl_suffix = ctx.opt("impl_suffix", "ServiceImpl.java")

    out = []
    for m in modules:
        entry = {"name": m["name"], "path": m["dir"], "layers": {}, "bases": {}, "annotations": {}}
        ann_counter = Counter()

        for path in ctx.walk(m["dir"], ext=(".java",)):
            src = _strip_comments(ctx.read(path))
            if not src:
                continue
            base = os.path.basename(path)

            # 实现类必须先于其所在目录判断：
            # ServiceImpl 也在 service/ 目录下，顺序错了会被误归类
            if base.endswith(impl_suffix):
                role = impl_suffix.replace(".java", "").lower()
                entry["layers"][role] = entry["layers"].get(role, 0) + 1
                mm = re.search(
                    r"class\s+(\w+)\s+extends\s+([\w.]+)\s+implements\s+([\w.]+)", src)
                if mm:
                    entry["bases"].setdefault(role + "_base", mm.group(2))
                    entry["bases"].setdefault(role + "_iface", mm.group(3))
                continue

            for spec in layers_cfg:
                d = spec["dir"]
                if (os.sep + d + os.sep) not in path:
                    continue
                role = spec.get("role", d)
                entry["layers"][role] = entry["layers"].get(role, 0) + 1
                mm = re.search(r"(?:class|interface)\s+(\w+)\s+extends\s+([\w.]+)", src)
                if mm:
                    entry["bases"].setdefault(role + "_base", mm.group(2))
                break

            for a in anns:
                if a in src:
                    ann_counter[a] += 1

        if ann_counter:
            entry["annotations"] = dict(ann_counter)
        out.append(entry)
    return out


# ---------------------------------------------------------------- env

def _extract_env(ctx, modules):
    """抽取环境约束。

    配置项：
        resources_dir    模块内资源目录，默认 "src/main/resources"
        profile_prefix   默认 "application"
        sql_root         表结构根目录（可选）
        jdk_specific_packages  ["javafx", "com.sun."]  视为 JDK 发行版特有
    """
    res_dir = ctx.opt("resources_dir", "src/main/resources")
    prefix = ctx.opt("profile_prefix", "application")

    profiles = set()
    for m in modules:
        d = os.path.join(m["abs"], res_dir)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if fn.startswith(prefix) and fn.endswith((".yml", ".yaml")):
                stem = fn[len(prefix):].rsplit(".", 1)[0]
                profiles.add(stem.lstrip("-") or "default")

    items = [{"key": "profiles", "value": sorted(p for p in profiles if p)}]

    # SQL 方言：按 应用/方言 两级目录
    sql_root = ctx.opt("sql_root")
    if sql_root:
        d = ctx.scope_path(sql_root)
        if os.path.isdir(d):
            dialects = {}
            for app in sorted(os.listdir(d)):
                p = os.path.join(d, app)
                if os.path.isdir(p):
                    dialects[app] = sorted(
                        x for x in os.listdir(p) if os.path.isdir(os.path.join(p, x)))
            items.append({"key": "sql_dialects", "value": dialects})

    # JDK 发行版特有包：只有 Oracle JDK 自带，换 Temurin 编译会失败
    pkgs = ctx.opt("jdk_specific_packages", [])
    if pkgs:
        pat = re.compile(
            r"^import\s+(%s)\S*\s*;" % "|".join(re.escape(p) for p in pkgs),
            re.MULTILINE)
        hits = []
        for m in modules:
            for path in ctx.walk(m["dir"], ext=(".java",)):
                src = _strip_comments(ctx.read(path))
                if not src:
                    continue
                for mm in pat.finditer(src):
                    hits.append({
                        "file": ctx.rel(path),
                        "line": _line_of(src, mm.start()),
                        "import": mm.group(0).strip(),
                    })
        if hits:
            items.append({
                "key": "jdk_specific_imports",
                "value": hits,
                "impact": "这些包只有特定 JDK 发行版自带，换发行版编译会失败",
            })

    return items


# ---------------------------------------------------------------- 入口

def extract(ctx):
    modules = _discover_modules(ctx)
    if not modules:
        ctx.warn("未发现任何模块，检查 module_roots 配置")

    docs = []
    scope = ctx.opt("scope_label", "backend")

    routes = _extract_routes(ctx, modules)
    docs.append({
        "kind": "routes",
        "scope": scope,
        "items": routes,
        "stats": _route_stats(routes, ctx.opt("verb_tails", ())),
    })

    classes = _extract_classes(ctx)
    if classes:
        docs.append({"kind": "classes", "scope": scope, "items": classes})

    tree = _extract_tree(ctx, modules)
    if tree:
        docs.append({"kind": "tree", "scope": scope, "items": tree})

    env = _extract_env(ctx, modules)
    if env:
        docs.append({"kind": "env", "scope": scope, "items": env})

    return docs
