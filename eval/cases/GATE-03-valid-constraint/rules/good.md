# 合规的约束

## GATE-03 这条约束写全了

statement:          新增接口必须走统一返回包装
failure_mode:       客户端按包装体内的 code 判定成功，裸对象会让判定恒为假
retirement_signal:  客户端改为按 HTTP 状态码判定成功
