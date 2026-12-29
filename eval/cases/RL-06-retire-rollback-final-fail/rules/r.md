# 规则

## RL-06 待退役的弱约束

statement:          这条约束可以退役
failure_mode:       留着占位置
retirement_signal:  信号出现后退役
enforcer:           人工

## RL-61 仍在拦真实问题

statement:          代码里不留禁用标记
failure_mode:       禁用标记混进主干
retirement_signal:  仓库接入 CI 自动扫描后本约束失效
enforcer:          scanner（阻断）
