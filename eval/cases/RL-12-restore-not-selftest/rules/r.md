# 规则

## RL-12 存量机器约束

statement:          存量机器约束恢复后不应被要求补负样例
failure_mode:       误删恢复导致门禁误拦
retirement_signal:  全部存量约束补齐负样例后本约束失效
enforcer:          scanner（阻断）
