---
scope: src/**
---

# 后端约束

## PROJ-07 这条约束只对 src/ 生效

statement:         服务实现必须继承项目基类
failure_mode:      绕过基类会丢掉统一的分页与审计字段
retirement_signal: 框架改为注解驱动的统一拦截后本约束失效
