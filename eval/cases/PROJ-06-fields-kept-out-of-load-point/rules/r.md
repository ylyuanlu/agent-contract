# 带维护字段的约束

## PROJ-06 这条约束的维护字段不该进加载点

statement:         服务实现必须继承项目基类
failure_mode:      绕过基类会丢掉统一的分页与审计字段
retirement_signal: 框架改为注解驱动的统一拦截后本约束失效
enforcer:          人工
provenance:        架构决策
