# 字段写错的约束

## SCH-01 这条约束把 retirement_signal 拼错了

statement:         新增接口必须走统一返回包装
failure_mode:      客户端按包装体内的 code 判定成功，裸对象会让判定恒为假
retirement_signla: 客户端改为按 HTTP 状态码判定成功
