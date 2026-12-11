#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L1 演进引擎 —— 把开发中学到的东西沉淀回项目层。

本文件属于 L1 机制层，**不得出现任何项目名或技术栈标识**。
沉淀文件位置、默认 scope 候选，全部来自配置。

纪律（否则规则层会膨胀成噪音）：
    只记录"下次必然用到、且无法直接从代码读出"的信息。
    能从代码直接看出来的属于事实层，不写进规则层。

用法：
    python3 engine/evolve.py <config> lesson "标题" --scope backend --evidence <指针>
    python3 engine/evolve.py <config> promote 1 --file rules/xxx.md
    python3 engine/evolve.py <config> list
"""

import datetime
import json
import os
import re
import sys

HEAD = """# 演进记录

开发过程中沉淀的新约定与新坑。**只记录"下次必然用到、且无法直接从代码读出"的信息**。
能直接从代码看出来的属于事实层，不要写在这里。

每条必须有 `evidence` 指针；校验引擎会检查指针是否仍然有效。
确认有效后用 `evolve.py promote <编号>` 提升为正式规则。
"""

BLOCK_RE = re.compile(r"###\s+L(\d+)\s*[:：]?\s*(.+)")


def read(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    root = os.path.dirname(os.path.abspath(path))
    if "root" in cfg:
        root = os.path.abspath(os.path.join(root, cfg["root"]))
    return cfg, root


def lessons_path(root, cfg):
    ev = cfg.get("evolve") or {}
    return os.path.join(root, ev.get("lessons_file", "rules/lessons.md"))


def parse_lessons(src):
    out = []
    for b in re.split(r"\n(?=###\s)", src):
        m = BLOCK_RE.match(b)
        if not m:
            continue
        num, title = m.group(1), m.group(2).strip()
        sm = re.search(r"scope:\s*(\S+)", b)
        em = re.search(r"evidence:\s*(.+)", b)
        status = "promoted" if re.search(r"status:\s*promoted", b) else "pending"
        out.append({
            "num": num,
            "title": title,
            "scope": sm.group(1) if sm else "",
            "evidence": em.group(1).strip() if em else "",
            "status": status,
        })
    return out


def cmd_lesson(root, cfg, args):
    if not args:
        print('用法: evolve.py <config> lesson "标题" --scope <scope> --evidence <指针> [--note 说明]')
        return 1
    title = args[0]
    scope = evidence = note = ""
    i = 1
    while i < len(args):
        if args[i] == "--scope" and i + 1 < len(args):
            scope = args[i + 1]
            i += 2
        elif args[i] == "--evidence" and i + 1 < len(args):
            evidence = args[i + 1]
            i += 2
        elif args[i] == "--note" and i + 1 < len(args):
            note = args[i + 1]
            i += 2
        else:
            i += 1

    if not evidence:
        print("ERROR: 必须提供 --evidence，否则校验引擎无法验证这条规则是否仍成立")
        return 1

    path = lessons_path(root, cfg)
    src = read(path)
    items = parse_lessons(src)
    num = max([int(x["num"]) for x in items], default=0) + 1

    block = ("### L%d：%s\n\n"
             "- scope: %s\n"
             "- evidence: %s\n"
             "- status: pending\n"
             "- 记录于: %s\n" % (num, title, scope or "-", evidence,
                                 datetime.date.today().isoformat()))
    if note:
        block += "\n%s\n" % note

    if not src.strip():
        src = HEAD
    write(path, src.rstrip() + "\n\n" + block)
    print("已记录 L%d：%s" % (num, title))
    print("提升为正式规则：evolve.py <config> promote %d --file rules/xxx.md" % num)
    return 0


def cmd_promote(root, cfg, args):
    if not args:
        print("用法: evolve.py <config> promote <编号> --file rules/xxx.md")
        return 1
    num = args[0]
    target = ""
    i = 1
    while i < len(args):
        if args[i] == "--file" and i + 1 < len(args):
            target = args[i + 1]
            i += 2
        else:
            i += 1
    if not target:
        print("ERROR: 必须用 --file 指定提升到哪个规则文件")
        return 1

    lpath = lessons_path(root, cfg)
    items = {x["num"]: x for x in parse_lessons(read(lpath))}
    if num not in items:
        print("ERROR: 未找到 L%s" % num)
        return 1
    it = items[num]

    tpath = os.path.join(root, target)
    src = read(tpath)
    if not src.strip():
        print("ERROR: 目标规则文件不存在或为空：%s" % target)
        return 1

    write(tpath, src.rstrip() + "\n\n## %s\n\n%s\n\nevidence: %s\n"
          % (it["title"], it["title"], it["evidence"]))

    lsrc = read(lpath)
    lsrc = re.sub(r"(###\s+L%s\b.*?status:\s*)pending" % re.escape(num),
                  r"\1promoted -> %s" % os.path.basename(target),
                  lsrc, flags=re.DOTALL)
    write(lpath, lsrc)

    print("已将 L%s 提升为正式规则：%s" % (num, target))
    print("接下来运行同步与校验")
    return 0


def cmd_list(root, cfg, _args):
    items = parse_lessons(read(lessons_path(root, cfg)))
    if not items:
        print("暂无演进记录")
        return 0
    print("%-6s %-10s %-10s %s" % ("编号", "scope", "状态", "标题"))
    for x in items:
        print("%-6s %-10s %-10s %s" % ("L" + x["num"], x["scope"] or "-",
                                        x["status"], x["title"]))
        if x["evidence"]:
            print("       evidence: %s" % x["evidence"])
    return 0


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cfg, root = load_cfg(sys.argv[1])
    cmd, args = sys.argv[2], sys.argv[3:]
    if cmd == "lesson":
        return cmd_lesson(root, cfg, args)
    if cmd == "promote":
        return cmd_promote(root, cfg, args)
    if cmd == "list":
        return cmd_list(root, cfg, args)
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
