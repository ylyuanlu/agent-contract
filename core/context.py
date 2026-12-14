#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
契约层运行时 —— 上下文、报告、事实加载、Markdown 字段解析。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。
项目与路径全部来自配置，见 CHARTER.md §2「路径基准」。
"""

import json
import os
import re

SCHEMA_VERSION = "1.0"
CONTRACT_VERSION = "0.3.0"

# 契约层变更时递增。项目层在 project.json 里记录它依赖的版本，
# 版本不匹配时 check 告警——契约层演进不该静默弄坏已有项目层。

# 不参与约束校验的标题（目录、演进记录等结构性小节）
STRUCTURAL_TITLES = {"目录", "演进记录", "references", "参考", "变更记录"}

HEADING_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
FIELD_RE = re.compile(r"^\s{0,3}([a-z_]+)\s*[:：]\s*(.*)$")


class Report:
    """校验结果。

    fail 阻断交付；warn 不阻断但要处理；ok 仅用于说明；
    notice 是"这项检查因缺配置被跳过"这类**说明**，不是问题。

    分出 notice 这一档的原因：删除测试靠比较前后的问题数判断"退化"。
    如果"未配置 protected，跳过"这类**恒定不变**的说明也计入问题数，
    摘掉一条约束就会让数字变化，把框架自己的记账当成退化。
    note 与问题分开，问题数才只反映"真实的不合规"。

    每条问题带两个归因字段：
        constraint  指向它涉及的约束 ID（可为空）
        kind        "defect"   这条约束本身有缺陷（缺字段、指针失效）
                    "enforce"  有人在违反这条约束（插件拦下的）
        删除测试靠 kind 区分二者：只有 "enforce" 才说明这条约束
        正在拦真实问题、值得留下；"defect" 只说明它自己写得不好。
    """

    def __init__(self):
        self.ok = []
        self.warn = []
        self.fail = []
        self.notice = []
        # 结构化问题清单，供删除测试与证据落盘使用
        self.findings = []

    def passed(self, msg, constraint=None):
        self.ok.append(msg)

    def warning(self, msg, constraint=None, kind="defect"):
        self.warn.append(msg)
        self.findings.append({"level": "warn", "message": msg,
                               "constraint": constraint, "kind": kind})

    def failed(self, msg, constraint=None, kind="defect"):
        self.fail.append(msg)
        self.findings.append({"level": "fail", "message": msg,
                               "constraint": constraint, "kind": kind})

    def skipped(self, msg):
        """因缺配置或无内容而跳过某项检查。不是问题。"""
        self.notice.append(msg)

    def extend(self, level, msg, constraint=None, kind="enforce"):
        if level == "ok":
            self.passed(msg, constraint)
        elif level == "fail":
            self.failed(msg, constraint, kind)
        else:
            self.warning(msg, constraint, kind)

    def findings_for(self, cid, kind=None):
        """归因到某条约束的问题。kind 可按需过滤。"""
        return [f for f in self.findings
                if f.get("constraint") == cid
                and (kind is None or f.get("kind") == kind)]

    @property
    def exit_code(self):
        return 1 if self.fail else 0


def read_text(path):
    """读文本内容。

    用 utf-8-sig 而不是 utf-8：带 BOM 的文件（Windows 记事本、部分编辑器默认写 BOM）
    如果按 utf-8 读，BOM 会作为 \ufeff 留在首行，把 `## ARCH-01` 变成 `\ufeff## ARCH-01`，
    标题识别失败——**整条约束从门禁里消失，而且不报错**。
    约束静默失效比报错严重得多。utf-8-sig 对无 BOM 的文件行为不变。
    """
    try:
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def load_json(path):
    # 同上：项目层的 project.json 可能被 Windows 编辑器存成带 BOM，按 utf-8 读会抛
    # JSONDecodeError，报错信息还指不到"是 BOM"。
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


FRONTMATTER_RE = re.compile(r"\A\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n", re.S)
FRONTMATTER_LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_-]*)\s*[:：]\s*(.*?)\s*$")
# 一行里出现多个 key:value 的形态——某些平台的解析器按空格切分键值对，
# 源码若沿用那种写法，逐行按「key: value」解析会把后一个键吞进前一个键的值里。
FRONTMATTER_MULTI_RE = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_-]*):[^\s]*\s+[A-Za-z_][A-Za-z0-9_-]*:")


def _parse_multi_tokens(line):
    """解析空格分隔的多个键值对。返回 (字段, 无法解析的 token)。

    裸词（不含冒号）视为上一个键值的续行——这样
    `description: 一些说明文字` 在空格分隔形态下不会被切碎。
    """
    fields = {}
    bad = []
    last = None
    for tok in line.split():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):(.*)$", tok)
        if m:
            key, val = m.group(1), m.group(2)
            fields[key] = val
            last = key
        elif last is not None:
            fields[last] = (fields[last] + " " + tok).strip()
        else:
            bad.append(tok)
    return fields, bad


def parse_frontmatter(text):
    """解析文件头 frontmatter，返回 (字段, 去掉 frontmatter 的正文, 无法解析的行)。

    写法两种都认：

        ---                  ---                  alwaysApply: false
        scope: a/**    或    alwaysApply: false  globs: a/**
        ---                  ---                  ---

    左侧是逐行写法（值里可以有空格）；右侧是空格分隔写法——
    **某些平台按空格切分键值对**（见 projectors/trae.py 的说明），
    源码若沿用那种写法，逐行解析会把后一个键吞进前一个键的值里，静默丢掉一条声明。

    只支持 `key: value` 与 `key: a, b`——本框架不引入 YAML 依赖，
    嵌套结构一律不支持。无法解析的行原样返回，由调用方决定拒收还是忽略：
    **静默丢掉一行 frontmatter 等于静默丢掉一条作用域声明**，比报错严重。

    frontmatter 只在文件最开头（允许一行 BOM）才认。正文中间出现的 `---`
    是 Markdown 分隔线，不是 frontmatter。
    """
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text, []
    fields = {}
    bad = []
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if FRONTMATTER_MULTI_RE.match(line):
            f, b = _parse_multi_tokens(line)
            for k, v in f.items():
                fields.setdefault(k, v.strip())
            bad.extend(b)
            continue
        lm = FRONTMATTER_LINE_RE.match(line)
        if not lm:
            bad.append(line)
            continue
        fields.setdefault(lm.group(1), lm.group(2).strip())
    return fields, text[m.end():], bad


def frontmatter_active(text):
    """文件是否带 frontmatter 块（哪怕里面是空的）。"""
    return bool(FRONTMATTER_RE.match(text))


def load_facts(facts_dir):
    """按 kind 归组加载事实。

    返回 {kind: [doc, ...]}。同 kind 多 scope 时保留全部，供契约比对配对。
    """
    out = {}
    if not os.path.isdir(facts_dir):
        return out
    for fn in sorted(os.listdir(facts_dir)):
        if not fn.endswith(".json"):
            continue
        try:
            doc = load_json(os.path.join(facts_dir, fn))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and "kind" in doc:
            out.setdefault(doc["kind"], []).append(doc)
    return out


def block_spans(text):
    """把文档按 `##` 切成 (标题, 起点, 终点)。终点不含下一节。"""
    marks = [(m.start(), m.group(1).strip()) for m in HEADING_RE.finditer(text)]
    out = []
    for i, (pos, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        out.append((title, pos, end))
    return out


def iter_blocks(text):
    """把文档按 `##` 切成 (标题, 正文)。"""
    return [(title, text[pos:end]) for title, pos, end in block_spans(text)]


def is_skipped(filename, skip=()):
    """该文件是否不参与门禁与投影。

    - 文件名以下划线开头：示例、模板
    - 配置里显式列出的跳过项

    门禁、审计、证据校验、投影共用这一条规则。
    否则会出现"门禁跳过示例文件、投影却把它下发"的错位——
    agent 读到一条不满足双判据的示例约束，就是这么来的。
    """
    if filename.startswith("_"):
        return True
    return filename in set(skip or ())


def content_files(directory, skip=()):
    """列出目录里参与门禁/投影的内容文件。

    跳过规则见 is_skipped。
    """
    if not os.path.isdir(directory):
        return []
    out = []
    for fn in sorted(os.listdir(directory)):
        if not fn.endswith(".md"):
            continue
        if is_skipped(fn, skip):
            continue
        out.append(fn)
    return out


def parse_fields(body):
    """解析 `key: value` 形式的字段行，返回 {key: value}。

    只认小写字母加下划线的键，避免把正文里的冒号当成字段。
    """
    fields = {}
    for line in body.splitlines():
        m = FIELD_RE.match(line)
        if m:
            fields.setdefault(m.group(1), m.group(2).strip())
    return fields


def parse_enforcer(value):
    """解析 `enforcer` 字段，返回 (名称, 模式)。

    模式 ∈ {"block", "warn", "manual"}。
    写法：`插件名（阻断）` / `插件名(警告)` / `插件名` / `人工`。

    `人工` 的含义是"这条约束没有物理执行器"，不是"由人来执行"，
    更不是"这条约束由人写的"——enforcer 描述执行方式，与作者无关。

    名字里允许带路径与 .py 后缀（`checks/foo.py`），取最后一段去后缀，
    与插件注册名比对——写法宽松，但指向必须唯一。
    """
    if not value:
        return "", ""
    text = value.strip()
    mode = ""
    m = re.search(r"[（(]\s*([^）)]*)\s*[）)]", text)
    if m:
        mode = m.group(1).strip()
        text = text[:m.start()].strip()
    if text in ("人工", "人工遵守", "manual", "-"):
        return "人工", "warn"
    name = text.replace("\\", "/").split("/")[-1]
    if name.endswith(".py"):
        name = name[:-3]
    if mode in ("阻断", "block", "fail"):
        mode = "block"
    elif mode in ("警告", "告警", "warn", "warning"):
        mode = "warn"
    else:
        mode = "block" if name else ""
    return name, mode


def constraint_index(ctx):
    """索引项目层的全部约束。

    返回 {约束ID: {"file":..., "title":..., "fields":{...},
                   "enforcer": 名, "enforcer_mode": 模式}}。

    门禁校验 enforcer 是否真实存在、插件结果按约束归因、删除测试统计信号，
    都靠这份索引。
    """
    out = {}
    rdir = ctx.get("rules_dir")
    if not rdir or not os.path.isdir(rdir):
        return out
    for fn in content_files(rdir, ctx.get("rule_files_skip")):
        text = read_text(os.path.join(rdir, fn))
        for title, body in iter_blocks(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            fields = parse_fields(body)
            cid = block_id(title)
            if not cid:
                continue
            name, mode = parse_enforcer(fields.get("enforcer"))
            out[cid] = {
                "file": fn,
                "title": title,
                "fields": fields,
                "enforcer": name,
                "enforcer_mode": mode,
            }
    return out


def block_id(title):
    """从标题里取 ID。支持 `API-03`、`R6`、`E12` 三种写法。"""
    m = re.match(r"^([A-Za-z]+-?\d+)", title)
    return m.group(1) if m else ""


def prose(body):
    """去掉标题行与字段行后剩下的正文。

    约束的 `statement` 允许写成正文而不必加字段名——
    要求每条规则都写 `statement:` 只是形式主义，正文同样是可读的陈述。
    """
    lines = []
    for line in body.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if FIELD_RE.match(line):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def build_context(cfg_path):
    """构造检查/抽取共用的上下文。

    路径基准见 CHARTER.md §2：
        facts_dir / rules_dir / knowledge_dir / ledger_dir → 相对配置文件所在目录
        adapters[].root / projection targets              → 相对项目根
    """
    cfg_path = os.path.abspath(cfg_path)
    cfg_dir = os.path.dirname(cfg_path)
    cfg = load_json(cfg_path)

    project_root = os.path.abspath(os.path.join(cfg_dir, cfg.get("root", ".")))

    facts_dir = os.path.join(cfg_dir, cfg.get("facts_dir", "facts"))
    rules_dir = os.path.join(cfg_dir, cfg.get("rules_dir", "rules"))
    knowledge_dir = os.path.join(cfg_dir, cfg.get("knowledge_dir", "knowledge"))
    ledger_dir = os.path.join(cfg_dir, cfg.get("ledger_dir", "ledger"))

    ctx = dict(cfg)
    ctx.update({
        "config_path": cfg_path,
        "config_dir": cfg_dir,
        "project_root": project_root,
        "facts_dir": facts_dir,
        "rules_dir": rules_dir,
        "knowledge_dir": knowledge_dir,
        "ledger_dir": ledger_dir,
        "facts": load_facts(facts_dir),
    })
    return ctx


def resolve(ctx, rel):
    """把配置里的项目相对路径解析成绝对路径。"""
    return os.path.abspath(os.path.join(ctx["project_root"], rel))
