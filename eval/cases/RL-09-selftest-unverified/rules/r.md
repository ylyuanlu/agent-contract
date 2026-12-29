# 规则

## RL-09 缺负样例的约束

statement:          代码里不留禁用标记
failure_mode:       标记混进主干
retirement_signal:  接入扫描后失效
enforcer:          no_neg（阻断）

## RL-91 声明未验证的约束

statement:          代码里不留禁用标记
failure_mode:       标记混进主干
retirement_signal:  接入扫描后失效
enforcer:          declared（阻断）
