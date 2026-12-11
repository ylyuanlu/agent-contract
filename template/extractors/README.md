# 项目层抽取器

契约层内置的抽取器只覆盖 Java/Spring 与 Next.js。**其它技术栈由项目自己写**，
放在这个目录，在 `project.json` 的 `extractors` 数组里登记：

```json
"extractors": [
  { "name": "py_api", "module": "extractors/py_api.py" }
]
```

抽取器必须暴露 `NAME` 与 `extract(ctx) -> list[dict]`。接口见 README「加一个新技术栈」。

放这里是刻意的：**"这个项目的代码长什么样"是项目语义，契约层不该知道。**
