---
title: 教程
summary: 循序渐进的引导流程，带你从零搭建可运行的 Agent。
tags:
  - tutorials
  - overview
---
# 教程

这里收录的是分步骤的上手教程。

如果你想先建立整体心智模型，请看 [概念](../concepts/README.md)。
如果你想查询字段和参数，请看 [参考](../reference/README.md)。
如果你想按任务查找操作方法，请看 [指南](../guides/README.md)。

## 开始

- [从这里开始](start-here.md)：直接使用、自己做一只，或放进你的程序，选一条路。
- [从零做一只生物](creature-from-scratch.md)：从一个只有名字和说明的文件开始，每次加一样。
- [行为该放在哪里](thinking-in-modules.md)：分清楚听到、决定要不要说、说出去了没有，以及每次都要发生的事。
- [第一个 Trigger](first-trigger.md)：有新文件时叫醒生物。
- [第一只生物](first-creature.md)：拿一只现成的生物来运行，再改成自己的。
- [第一个生态瓶（Terrarium）](first-terrarium.md)：连接两只生物，并配置 Channel。
- [第一个 Python 嵌入](first-python-embedding.md)：在 Python 代码中运行 Agent。
- [第一个自定义工具](first-custom-tool.md)：编写自己的 Tool 类。
- [第一个插件](first-plugin.md)：拦截工具调用并添加审计。
- [第一个包](first-package.md)：把工具、有设置的插件和生物放进一个用 `kt install` 安装的文件夹。
- [在 Studio 做第一个包](first-package-in-studio.md)：在网页上做一只有自己工具的生物，带到另一台电脑。
- [分享包](sharing-a-package.md)：用 git 地址给别人、发布下一个版本、上架到市场。

## 在服务器上跑起来之后

- [给你的主机加锁](locking-down-your-host.md)：四个递进的认证级别,
  每个 30 秒就能配好。从 Level 0（桌面什么都不用做）开始,按需要
  爬到主机令牌 / 管理员密码 / 多用户。跳过
  [身份验证](../guides/authentication.md) 里的理论，这篇教程就是
  复制粘贴的捷径。

每篇教程都默认你已经完成 [快速开始](../guides/getting-started.md)。

## 参考

- [指南](../guides/README.md)：面向任务的文档。
- [概念](../concepts/README.md)：用于建立心智模型。
- [参考](../reference/README.md)：用于精确查阅字段和接口。
