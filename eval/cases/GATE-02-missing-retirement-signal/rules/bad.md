# 缺退役条件的约束

## GATE-02 这条约束没写退役条件

statement:      新增接口必须走统一返回包装
failure_mode:   客户端按包装体内的 code 判定成功，裸对象会让判定恒为假
