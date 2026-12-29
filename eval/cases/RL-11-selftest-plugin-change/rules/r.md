# 规则

## RL-11 插件变更要求自检

statement:          插件改动后必须重新证明会拦
failure_mode:       插件被改成空壳，门禁看着通过实际不拦
retirement_signal:  接入插件签名校验后本约束失效
enforcer:          scanner（阻断）
