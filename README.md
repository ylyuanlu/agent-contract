# agent-framework

让 AI agent 在软件项目上干得更好的通用工作框架。

**定位**：不是造 agent，是给已有的 agent（Trae / Claude Code / Cursor 等）装上
**可信的事实供给、可执行的规则、发现漂移的能力**。

## 四层结构

```
L3 项目层   各项目自己        事实 / 规则 / 技能 / 偏差台账      换项目时新建
   │ 依赖
L2 适配层   adapters/         把技术栈翻译成统一事实 schema      按技术栈扩展
   │ 依赖
L1 机制层   engine/           抽取 / 校验 / 同步 / 演进 / 查询    零项目引用
   │ 依赖
L0 理念层   core/             原则与判据                          随业界演进
```

**依赖只允许自上而下。** L1 代码里不应出现任何项目名或技术栈标识——
这条约束可机械检查，违反即分层失败。

| 层 | 变化速率 | 换项目 | 换技术栈 | 理念进步 |
|---|---|---|---|---|
| L3 项目层 | 快 | **重写** | 不变 | 不变 |
| L2 适配层 | 中 | 不变 | **扩展** | 不变 |
| L1 机制层 | 慢 | 不变 | 不变 | **演进** |
| L0 理念层 | 极慢 | 不变 | 不变 | **演进** |

## 目录

```
agent-framework/
├── core/
│   ├── PRINCIPLES.md       L0 八条原则
│   └── LAYERING.md         分层判据与职责边界
├── schema/
│   └── facts.schema.json   L1↔L2 契约：统一事实 schema
├── engine/                 L1 机制层（零项目引用）
│   ├── extract.py          抽取引擎：调度适配器，产出统一 schema
│   ├── verify.py           校验引擎：漂移 / 指针 / 契约 / 同步 / 体积 / 插件
│   ├── sync.py             同步引擎：真源 → 多平台加载点
│   ├── evolve.py           演进引擎：lesson → promote
│   └── query.py            查询工具：按需取事实，不灌入上下文
├── adapters/               L2 适配层
│   ├── java_spring.py      注解、继承链、Mapper、profile、SQL 方言
│   └── nextjs.py           API 字面量、页面目录、依赖版本
└── project-template/
    └── agent.config.json   新项目接入模板
```

## 接入新项目

1. 复制 `project-template/agent.config.json` 到项目根目录
2. 填 `name`、`adapters[].root`、`module_roots`、`base_classes`
3. 创建 `scripts/af`（参考 ACM 项目的实现），指向本仓
4. 运行 `./scripts/af extract` 产出事实
5. 写 `rules/`（每条带 `evidence` 指针）
6. 运行 `./scripts/af verify`

L0/L1/L2 一行不改。

## 新增技术栈适配器

在 `adapters/` 下新建模块，暴露两个符号：

```python
NAME = "your_stack"

def extract(ctx):
    """ctx 提供：path()/scope_path()/read()/walk()/rel()/opt()/warn()
    返回符合 schema/facts.schema.json 的事实文档列表。
    """
    return [{"kind": "routes", "scope": "backend", "items": [...]}]
```

**约束**：适配器只认识技术栈，不认识具体项目。目录布局、模块命名、
要观察的类，全部来自 `ctx.opt()`（即项目配置）。

## 统一事实 schema

L1 与 L2 之间唯一的接口。`kind` 决定字段含义：

| kind | 含义 | 用途 |
|---|---|---|
| `routes` | 服务端 HTTP 路由 | 契约比对、路径反查 |
| `api_literals` | 客户端接口调用字面量 | 契约比对 |
| `classes` | 类型/基类的真实结构 | 规则指针校验 |
| `tree` | 模块分层与继承 | 判断代码该放哪 |
| `stack` | 技术栈实测值 | 规则的依据 |
| `env` | 环境约束 | profile、方言、编译障碍 |

完整定义见 `schema/facts.schema.json`。

## 设计要点

**事实必须可重算**（P1）。事实层由脚本产出，脚本是唯一写入者。
手写文档必然漂移——实测某遗留项目 12 份手写文档中 9 处与代码直接矛盾。

**校验器要能发现规则自身的失效**（P2）。规则带 `evidence` 指针，
指向的代码被删或成员不存在时，校验器报错。

**事实层可查询而非可通读**（P3）。7000+ 条路由塞不进上下文，
用 `query.py` 按需取。

**适配器解析前先去注释**。实测某项目有 223 条路由是从注释掉的代码里抽出来的假事实，
另有成员来自被注释掉的方法。注释里的声明不算事实。

## 验证

本框架在 ACM 项目（Java 8 + Spring Cloud 后端、Next.js 12 前端）上验证：

- 抽取 6884 条路由、865 条前端调用、10 个基类、25 个后端模块
- 规则层 33 条指针全部有效
- 检出 135 条真实的前后端契约不一致
- 检出 9 处子仓文档与代码矛盾
- 两个子仓 `git status` 保持干净（框架只读子仓）
