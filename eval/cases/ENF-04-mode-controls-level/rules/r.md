# 只告警的约束

## ENF-04 这条约束的插件发现只告警

statement:          代码里可以留禁用标记，但别留太多
failure_mode:       标记太多会让真正要处理的那几处被淹没
retirement_signal:  仓库接入 CI 自动扫描后本约束失效
enforcer:          scanner（警告）
