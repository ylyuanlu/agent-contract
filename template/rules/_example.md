# 约束示例（不参与门禁：文件名以下划线开头）

复制下面这块到自己的规则文件，改掉 ID、语句和指针。两条必填字段缺一即拒收。

想让门禁**真的拦住违规**，把 `enforcer` 换成你自己的插件名，并在 `project.json` 的
`checks` 数组登记该插件、让插件的 `ENFORCES` 包含这里的 ID。两处对不上会阻断——
示例里先写 `人工`，是因为模板自带的 `checks/example.py` 并不执行任何约束。

## ARCH-01 控制器不得直接访问数据访问层

statement:           控制器只调服务层，不直接访问数据访问层
failure_mode:        绕过服务层校验，写入未经校验的数据；同类校验要在多处重复，漏改一处就出错
enforcer:            人工
escalation:          无法用服务层表达时，先在服务层加方法，不改调用方向
retirement_signal:   持久层支持在调用点声明校验后，本约束转为知识
evidence:            src/app/handlers.py#list
provenance:          缺陷复盘

## DOC-02 提交信息必须写清动机

statement:           提交信息说明这次改动为什么做，不只是改了什么
failure_mode:        动机不清的提交半年后无人敢动，只能重写一遍
enforcer:            人工
retirement_signal:   仓库接入强制模板并自动校验后，本约束失效
provenance:          2026-02 复盘
