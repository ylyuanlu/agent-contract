# 知识示例（不参与门禁：文件名以下划线开头）

复制下面这块到自己的知识文件，改掉主题、结论和来源。知识不进阻断门禁，但要有边界。

## 长耗时操作 走异步执行而非同步响应

claim:           耗时超过数十秒的操作统一创建异步任务，调用方轮询任务状态取结果
trigger:         改动长耗时接口、或新增大批量数据处理时
source:          YourService#submit
applicability:   仅限长耗时操作；普通增删改查仍走同步响应
confidence:      confirmed
expires:         2027-06
provenance:      2026-04 同步响应超时后改为异步
