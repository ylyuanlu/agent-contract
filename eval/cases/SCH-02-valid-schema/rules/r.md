# 字段齐全的约束

## SCH-02 这条约束字段齐全

statement:          新增接口必须走统一返回包装
failure_mode:       客户端按包装体内的 code 判定成功，裸对象会让判定恒为假
retirement_signal:  客户端改为按 HTTP 状态码判定成功
escalation:         流式导出等无法包装的场景，标注例外并在此登记
provenance:         联调问题复盘
