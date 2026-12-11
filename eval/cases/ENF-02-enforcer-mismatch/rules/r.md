# 指向一致但插件没声明的约束

## ENF-02 这条约束的插件没声明它

statement:          提交前必须跑静态检查
failure_mode:       静态检查缺失会让类型错误流到主干
retirement_signal:  仓库接入 CI 自动检查后本约束失效
enforcer:          scanner（阻断）
