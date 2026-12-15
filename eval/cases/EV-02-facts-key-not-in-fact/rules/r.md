# 事实指针的键写错

## EV-02 这条约束的锚点指向事实里不存在的键

statement:          新增接口必须走统一返回包装
failure_mode:       客户端按包装体内的 code 判定成功，裸对象会让判定恒为假
retirement_signal:  客户端改为按 HTTP 状态码判定成功
evidence:           facts/demo-counters.json#files_typo
