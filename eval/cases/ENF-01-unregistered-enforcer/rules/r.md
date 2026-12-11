# 指向不存在插件的约束

## ENF-01 这条约束指向一个没登记的插件

statement:          提交前必须跑静态检查
failure_mode:       静态检查缺失会让类型错误流到主干
retirement_signal:  仓库接入 CI 自动检查后本约束失效
enforcer:          nonexistent_plugin（阻断）
