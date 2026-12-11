# 被扫描拦住的约束

## ENF-03 代码里不许留禁用标记

statement:          代码里不留禁用标记
failure_mode:       禁用标记混进主干，半年后无人知道那半截逻辑是干什么的
retirement_signal:  仓库接入 CI 自动扫描后本约束失效
enforcer:          scanner（阻断）
