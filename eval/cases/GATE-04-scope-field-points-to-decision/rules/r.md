# 带作用域的约束

## GATE-04 这条约束想只对某个目录生效

statement:         接口层不得直接调用数据层
failure_mode:      跳过数据层的默认值校验，脏数据会一路返回给调用方
retirement_signal: 数据层支持在调用点声明校验后，本约束转为知识
scope:             src/api
