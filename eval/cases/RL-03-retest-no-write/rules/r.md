# 规则

## RL-03 删除测试不应改文件

statement:          删除测试在副本上做，不改真源
failure_mode:       干跑改坏规则文件，评估本身成了风险
retirement_signal:  删除测试全程只读成为默认后本约束失效
enforcer:           人工
