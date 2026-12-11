# 约束示例（不参与门禁：文件名以下划线开头）

复制下面这块到自己的规则文件，改掉 ID、语句和指针。两条必填字段缺一即拒收。

## API-01 新增业务接口必须走统一返回包装

statement:           Controller 方法返回统一包装对象，不直接返回裸对象
failure_mode:        客户端统一按包装体内的 code 判定成功，裸对象会让判定恒为假，页面静默不刷新
enforcer:           example（警告）
escalation:         流式导出等无法包装的场景，在方法上标注例外注解并在此登记
retirement_signal:  客户端改为按 HTTP 状态码判定成功
evidence:           CommonController.java#page
provenance:         联调问题复盘

## API-02 提交信息必须写清动机

statement:           提交信息说明这次改动为什么做，不只是改了什么
failure_mode:        动机不清的提交半年后无人敢动，只能重写一遍
enforcer:           人工
retirement_signal:  仓库接入强制模板并自动校验后，本约束失效
provenance:         2026-02 复盘
