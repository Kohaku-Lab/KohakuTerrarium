---
title: 教程
summary: 一步步带你从零跑起一个 Agent。
tags:
  - tutorials
  - overview
---
# 教程

教程是上手 KohakuTerrarium 的引导路线。每一篇只讲一项能力，从头到尾做一遍。一次读一篇，边读边敲命令。

指南回答“某件事怎么做”，参考用来查，概念文档解释为什么设计成这样。教程是把它们串起来的桥：亲手做出一个具体的东西，一个想法就真正想通了。

## 阅读顺序

不知道从哪里开始？看[从这里开始](start-here.md)：直接使用、自己做一只，或放进你的程序。

自己做一只生物，弄清每个部分管什么：

1. [从零做一只生物](creature-from-scratch.md)：从一个只有名字和说明的文件开始，每次加一样。
2. [行为该放在哪里](thinking-in-modules.md)：哪些可以让模型决定，哪些必须每次都发生。
3. [第一个触发器](first-trigger.md)：有新文件时叫醒生物。

或者一次学一项能力：

1. [第一只生物](first-creature.md)：安装、登录、运行、继续对话、改成自己的、加一个工具。单个 Agent 的完整流程走一遍。
2. [第一个生态瓶](first-terrarium.md)：用频道把两只生物连起来，看消息怎么流动，也见识一下实实在在的局限。
3. [第一次从 Python 使用](first-python-embedding.md)：在 Python 脚本里驱动一只生物。Agent 是程序里的对象，不只是命令行工具。
4. [第一个自定义工具](first-custom-tool.md)：写一个 `BaseTool` 子类，在配置里注册，让模型调用它。
5. [第一个插件](first-plugin.md)：在框架的接缝处加行为：一个往提示词里注入内容，一个给工具调用把关。
6. [第一个包](first-package.md)：把一个工具、一个带设置项的插件和一只生物放进同一个文件夹，让 `kt install` 能装。
7. [在 Studio 做第一个包](first-package-in-studio.md)：在网页上做一只带自有工具的生物，搬到另一台电脑上。
8. [分享包](sharing-a-package.md)：用 git 地址发给别人、发布下一个版本、上架到市场。

## 跑到服务器上以后

[给你的主机加锁](locking-down-your-host.md)：四个级别的认证，从自己电脑上什么都不设，到主机 Token、管理员密码和账号。[登录与 Token](../guides/authentication.md)里的原理可以跳过；这篇教程照着复制粘贴就行。

<a id="参考"></a>

## 接着看

- [生物](../guides/creatures.md)：全部配置项。
- [生态瓶](../guides/terrariums.md)：更复杂的拓扑。
- [自定义模块](../guides/custom-modules.md)：不止写一个工具。
- [插件](../guides/plugins.md)：每一个 hook，各自什么时候用。
- [从 Python 使用](../guides/programmatic-usage.md)：完整的 Python 接口。
- [概念](../concepts/README.md)：这一切背后的思路。
