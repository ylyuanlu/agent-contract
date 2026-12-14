# 跨域写在一个文件里

## GATE-06 这条只对 a/ 生效

statement:         a 目录下不得出现同步阻塞调用
failure_mode:      请求线程被占满，整条链路超时
retirement_signal: 全站改为异步执行模型后本约束失效
scope:             a/**

## GATE-07 这条只对 b/ 生效

statement:         b 目录下不得直接读环境变量
failure_mode:      配置来源分散，部署时漏配导致启动即失败
retirement_signal: 统一配置中心接管后本约束失效
scope:             b/**
