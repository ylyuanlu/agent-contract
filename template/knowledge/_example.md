# 知识示例（不参与门禁：文件名以下划线开头）

## 报表模块 导出走异步任务而非同步响应

claim:           报表导出统一创建异步任务，前端轮询任务状态取结果
trigger:         改动导出相关接口、或新增大批量数据下载时
source:          ReportExportService.java#submit
applicability:   仅限报表模块；其它模块的单表导出仍走同步响应
confidence:      confirmed
expires:         2027-06
provenance:      大数据量导出超时后改为异步
