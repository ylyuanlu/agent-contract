# 事实指针的三种键形态

## EV-03 锚点指向 item 的 key 值

statement:          新增接口必须走统一返回包装
failure_mode:       客户端按包装体内的 code 判定成功，裸对象会让判定恒为假
retirement_signal:  客户端改为按 HTTP 状态码判定成功
evidence:           facts/demo-counters.json#files

## EV-04 锚点指向 item 的 name 值

statement:          删除操作必须软删除
failure_mode:       物理删除会让历史引用找不到目标，数据出现悬空引用
retirement_signal:  所有查询都改为走历史快照时本约束失效
evidence:           facts/demo-counters.json#Widget

## EV-05 锚点指向文档顶层键

statement:          分页参数必须走统一封装
failure_mode:       自行拼 pageSize 会漏掉默认值，列表返回条数与请求不一致
retirement_signal:  后端改为按请求头协商分页时本约束失效
evidence:           facts/demo-counters.json#stats
