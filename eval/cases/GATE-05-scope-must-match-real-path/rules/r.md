# 作用域写错路径

## GATE-05 这条约束的 scope 打错了字

statement:         该目录下的服务不得直接依赖仓储
failure_mode:      依赖方向反转，领域层被基础设施绑死，换存储要改业务代码
retirement_signal: 引入依赖检查工具后本约束改为工具执行
scope:             no/such/path/**
