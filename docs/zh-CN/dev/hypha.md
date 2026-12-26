---
title: 在别处工作的生物
summary: 生物留在这里时，它的工具怎么在另一个地方运行，以及添加工具或读取工作文件夹时要注意什么。
tags:
  - dev
  - tools
---

# 在别处工作的生物

设了 `works_at` 的生物住在这个进程里，[在另一台电脑上工作](../guides/work-elsewhere.md)。代码里叫 `hypha/`，取自真菌伸到远处的菌丝。用户不会看到这个词。

## 想法

KT 自己的工具是纯 Python，所以同样的类就在那边运行：KT 开一条连接到那边的一个 Python，把需要的源代码送进它的内存，之后每次调用是去一条、回一条消息。工具没有第二份，那边也没有东西要安装或更新：每条连接都带着打开它的那个 KT 的代码。

```
executor ── hands.run_of(tool) ──► 这里 │ 这里，带文件过来 │ 那边 │ 拒绝
                                                              │
                          pool：每个地点一个 Lead ── Link ── Line ══ ssh │ docker exec │ WebSocket
                                                                              │
                                             there/boot.py ► there/hand.py ► there/calls.py ► 工具
```

## 什么在哪里运行

由工具类的 `works` 决定（`hypha/works.py`），各个词的意思见[自定义模块](../guides/custom-modules.md)。KT 自己的类一定会写。外来的工具没写就不能用，除非设了 `package_tools_here`。包的类如果继承 KT 的工具，不会因此得到那个词。

`JobExecutor` 在所有插件 hook 之后才问 `hands`，子代理也一样。没有地点时 `hands` 是 `None`，其他生物的代价就只有这一次比较。它是字段而不是插件，因为失败的 hook 会被跳过，命令就会在这台电脑上运行。

**没有连接就不运行。** 一次调用会尝试连接一次，最多 20 秒，连不上就失败。运行到一半断线的调用也会失败，并说明不知道做到哪里。没有任何东西会退回这台电脑运行。

## 工作文件夹

`executor._working_dir` 指向 `<config>/hypha/places` 下 KT 自己的一个空文件夹。没考虑到这件事的代码在里面什么都找不到，不会误拿这里同名的文件。那边的文件夹是文本：`hands.folder`。所以：

- 要把文件夹显示给人看时，有 `hands` 就读 `hands.folder`。
- 要打开生物的文件时，用 `hands` 的 `brought`、`fetch`、`put`、`ask`。
- 网页需要的东西走 `studio/node/at_place/`：生物的 `files_node` 是像 `at:_host/dev@vps.example` 的文本，网页把它拆成 `place` 和 `node` 发出，操作在生物住的地方运行。

`hands.project` 放着 KT 为了提示词而读的项目内容的副本（context 文件、技能、项目的子代理）。

## 连接

`Line` 是两条字节流。`lines/ssh.py` 启动用户自己的 `ssh`，不问问题，也不转发 agent、端口或 X；`lines/docker.py` 启动 `docker exec`；`lines/called.py` 接收连过来的机器的 WebSocket。`lines/python.py` 在那边找 Python 3.10 以上的版本，找不到就带一份过去，用哈希检查，放在 `~/.cache/kohakuterrarium`。

每个 frame 是一段 JSON 开头，后面接字节（`frames.py`）。KT 可以要求那边做任何事；那边只能向 KT 要可以送过去的模块源代码（`code.py`）。它发来的东西不会被当成请求，不能决定这里写到哪个路径，大小也有限制。

在同一个地点工作的生物共用一条连接，最后一只离开后再开一分钟。任一边太久没有动静，另一边就放弃：KT 等 45 秒，那边等 60 秒，并结束还在为调用运行的程序。已经结束的命令留下的程序不会被动到。

## 自己连过来的机器

`/hand/<code>` 给出一个 shell 脚本，里面有 `calling/caller.py`；脚本再对同一个入口开 WebSocket（`api/places/door.py`），这个入口在登录之前。这个码五分钟内能用一次；断线的机器用一把只存在两边内存里的 token 回来。从外面使用 KT 的入口只放行这些路径，不会因此开放 KT 的其他路径。

## 改东西时要看什么

| 你加了 | 接着 |
|---|---|
| 内置工具 | 写 `works`。列表里有工具没写时，测试会失败 |
| 文件工具、`bash` 或 `python` 开头的 import | 它会送过去，所以要能在 Python 3.10 只用标准库运行，而且每条新连接都会变慢 |
| 读取 `_working_dir` 的代码 | 先看有没有 `hands` |
| 调用前的询问 | 要写出地点：`permgate` 的卡片和 `ask` 里的 `at` |
