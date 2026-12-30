---
title: 参考
summary: 完整的规格说明：每个字段、命令、接口、hook 和 Python 入口。
tags:
  - reference
  - overview
---

# 参考

确切的命令、选项、字段、接口、类或 hook，连同类型和默认值，在这里查。

想理解背后的思路，看[概念](../concepts/README.md)；想照着任务一步步做，看[使用指南](../guides/README.md)。

<a id="章节"></a>

## 有哪些页

- [命令行](cli.md)：每个 `kt` 命令和选项。
- [HTTP 和 WebSocket API](http.md)：通过 HTTP 对话、回答、聊天协议和 Pydantic 数据结构。
- [HTTP 路由](http-routes.md)：全部路由的清单，以及每条路由接受哪些字段。
- [Python API](python.md)：所有公开的类、函数和协议。
- [配置文件](configuration.md)：生物配置、生态瓶配置、LLM profile、MCP 目录和扩展包 manifest 的每个字段。
- [内置功能](builtins.md)：自带的所有工具、子代理、输入、输出、用户命令、框架命令、LLM 供应商和模型预设。
- [内置插件](builtin-plugins.md)：sandbox、budget、repeat_guard、permgate、compact.auto 的 hook、选项和行为。
- [插件 hook](plugin-hooks.md)：生命周期、LLM、工具、子代理、回调和提示词的每个 hook，带函数签名和触发时机。
- [3.0 的模块位置](module-layout-3.0.md)：模块现在在哪里，哪些没变，哪些行为不一样。
- [2.2 的模块位置](module-layout-2.2.md)：给 2.2 之前写的扩展包看的同类说明。
- [v1.3.0 发布说明](release-notes-1.3.0.md)：最终的变更清单、兼容性说明、打包流程和验证结果摘要。

