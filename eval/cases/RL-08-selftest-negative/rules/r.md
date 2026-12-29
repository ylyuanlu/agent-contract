# 规则

## RL-08 有负样例的约束

statement:          代码里不留禁用标记
failure_mode:       标记混进主干
retirement_signal:  接入扫描后失效
enforcer:          scanner_good（阻断）

## RL-81 空壳插件的约束

statement:          代码里不留禁用标记
failure_mode:       标记混进主干
retirement_signal:  接入扫描后失效
enforcer:          scanner_empty（阻断）
