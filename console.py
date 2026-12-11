#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
输出编码 —— 让中文在任何 locale 下都打得出来。

Windows 上 Python 按 **locale 编码** 写 stdout（英文环境是 cp1252，
中文环境是 cp936）。而 stdout 一旦不是终端而是**管道**（CI 抓日志、
`agentc check > out.txt`、子进程捕获输出），就编码不了，报
`UnicodeEncodeError`——命令不是"失败"，是**根本没跑完**。

两件事一起做：

    1. 把当前进程的 stdout/stderr 切成 UTF-8
    2. 把 PYTHONIOENCODING 写进环境，让子进程也用 UTF-8

第 2 步不能省：`cli.py` 会 spawn `core/extract.py`、`core/query.py`，
子进程是**新的解释器**，各自按 locale 重新决定编码——父进程改了没用。

本文件属于**运行时基础设施**，不是契约层机制：它不判任何东西，
只是让所有入口的输出别在半路崩掉。
"""

import os
import sys


def enable_utf8_output():
    """把标准输出与标准错误切到 UTF-8，并让子进程继承。

    幂等：重复调用无副作用。
    """
    # 子进程从启动就是 UTF-8，不用等它自己想起来改
    os.environ["PYTHONIOENCODING"] = "utf-8"

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            # 流被替换过（测试框架捕获等）：没有可改的属性，跳过
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            # 流已关闭：无处可改，但也不该因此崩掉
            pass
