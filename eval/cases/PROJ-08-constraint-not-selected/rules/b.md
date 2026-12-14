# 没被选中的约束

## PROJ-09 这一条谁也没投出去

statement:         前端不得直接引用后端常量
failure_mode:      常量两边不一致，运行时才发现，编译期无提示
retirement_signal: 前后端共享同一份契约产物后本约束失效
