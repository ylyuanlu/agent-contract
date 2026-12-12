#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自检 —— 契约层自己是否违反了 CHARTER §6 的禁令。

CHARTER 说"契约层不得出现技术栈标识、不得内置领域概念"，那必须能机械检查，
否则它只是一句口号。本模块扫描 core/ check/ projectors/ schemas/，命中即报。

不扫 extractors/（它的本职就是认识某个技术栈）与 template/（要按名字引用抽取器）。
也不扫文档：文档需要说明有哪些抽取器，名字必须出现。

新增一个技术栈时，把这个栈的名字加进 STACK_TOKENS——这是唯一需要维护的地方。
"""

import os
import re

SCAN_DIRS = ("core", "check", "projectors", "schemas")
SCAN_FILES = ("cli.py",)
SKIP_FILES = {"selfcheck.py"}
SCAN_EXTS = (".py", ".md", ".json")

# 技术栈标识。故意不含 go / next 这类常见英文词，避免误报。
STACK_TOKENS = (
    "java", "spring", "mybatis", "hibernate", "jpa", "maven", "gradle",
    "jdbc", "tomcat", "kotlin", "dotnet",
    "nextjs", "next.js", "react", "antd", "vue", "angular",
    "django", "flask", "rails", "golang", "gorm", "rust",
)

# 领域概念。机制层内置"前端调用对应后端路由"这类判断，换技术形态就要改核心——
# 与技术栈标识同罪，只是换了个名字。抽取器与项目层配置可以出现。
DOMAIN_TOKENS = (
    "frontend", "backend", "api_literals", "routes",
)

TOKEN_RE = re.compile(r"\b(%s)\b" % "|".join(re.escape(t) for t in STACK_TOKENS),
                      re.IGNORECASE)

DOMAIN_RE = re.compile(r"\b(%s)\b" % "|".join(re.escape(t) for t in DOMAIN_TOKENS),
                       re.IGNORECASE)


def _iter_files(root):
    for d in SCAN_DIRS:
        base = os.path.join(root, d)
        if not os.path.isdir(base):
            continue
        for dp, _, fs in os.walk(base):
            for fn in sorted(fs):
                if fn.endswith(SCAN_EXTS) and fn not in SKIP_FILES:
                    yield os.path.join(dp, fn)
    for fn in SCAN_FILES:
        p = os.path.join(root, fn)
        if os.path.isfile(p):
            yield p


def scan(root):
    """返回 [(相对路径, 行号, 行内容, 命中词)]。"""
    hits = []
    for path in _iter_files(root):
        try:
            # utf-8-sig：带 BOM 时按 utf-8 读不会报错，但首行会多出 \ufeff，
            # 恰好落在这个词上的技术栈标识就会漏检。
            with open(path, encoding="utf-8-sig", errors="ignore") as f:
                lines = f.readlines()
        except OSError:
            continue
        rel = os.path.relpath(path, root)
        for i, line in enumerate(lines, 1):
            for rx in (TOKEN_RE, DOMAIN_RE):
                for m in rx.finditer(line):
                    hits.append((rel, i, line.strip()[:120], m.group(0)))
    return hits
