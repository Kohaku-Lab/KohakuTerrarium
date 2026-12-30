---
title: 用 Python 操作 Studio
summary: "Studio 类：目录、设置、运行中和保存的对话、连接策略和编辑器，给你自己的服务或脚本用。"
tags:
  - guides
  - studio
  - python
  - embedding
---

# 用 Python 操作 Studio

写给 Python 服务、脚本或你自己的页面。在页面上养生物的 Studio，见 [Studio：养一只生物](raising-creatures.md)。

`Studio` 是架在 `Terrarium` 运行引擎之上的管理层。它包住一个引擎，把命令行和 HTTP 路由也在用的操作分成几组：目录、身份、对话、持久化、连接策略和编辑器。

相关概念：[Studio](../concepts/studio.md)、[生态瓶](../concepts/multi-agent/terrarium.md)。方法的准确名字见 [Python API](../reference/python.md)。

## 快速开始

```python
import asyncio
from kohakuterrarium import Studio

async def main():
    async with Studio() as studio:
        session = await studio.sessions.start_creature(
            "@kt-biome/creatures/general"
        )
        cid = session.creatures[0]["creature_id"]

        stream = studio.sessions.chat.chat(
            session.session_id,
            cid,
            "Explain what KohakuTerrarium is in one paragraph.",
        )
        async for chunk in stream:
            print(chunk, end="", flush=True)

asyncio.run(main())
```

写脚本就用 `async with Studio()`：它启动并持有一个 `Terrarium` 引擎，退出时关掉。手上已经有引擎的话，直接传进去：

```python
from kohakuterrarium import Studio, Terrarium

engine = Terrarium()
studio = Studio(engine=engine)
```

<a id="构造方式"></a>

## 几种创建方式

### 空 Studio

```python
async with Studio() as studio:
    print(studio.sessions.list())
```

得到一个空引擎。用 `studio.sessions` 往里面加对话。

### 单只生物

```python
studio = await Studio.with_creature("@kt-biome/creatures/general")
try:
    sessions = studio.sessions.list()
    print(sessions[0].session_id)
finally:
    await studio.shutdown()
```

只想简单嵌入时，`with_creature()` 最方便。它返回一个 `Studio`，刚创建的对话从 `studio.sessions.list()` 里取。

<a id="terrarium-配方"></a>

### 生态瓶配方

```python
studio = await Studio.from_recipe("@kt-biome/terrariums/swe_team")
try:
    session = studio.sessions.list()[0]
    print(session.name, session.creatures)      # swe_team 3
finally:
    await studio.shutdown()
```

一份配方建出一个团队（一个对话），配置里声明的生物全在里面。这个对话是正式登记过的：有自己的记录文件（session store），按名字出现在 `studio.sessions.list()` 里，以后能继续。`start_terrarium` 走的也是同一条路径。

### 继续存下的对话

```python
async with Studio() as studio:
    saved = studio.persistence.list(refresh=True)[0]["name"]     # the newest one
    session = await studio.persistence.resume(saved)
    print(session.session_id)
```

也可以直接围着它建一个 Studio：

```python
async with await Studio.resume(saved) as studio:
    print(studio.sessions.list())
```

两种写法都接受完整路径，或默认对话目录里的文件名。对话列表里显示的标题不是它的名字。

<a id="活动会话"></a>

## 运行中的对话

Studio 把一个运行中的 `Terrarium` 团队叫做一个**对话**。只有一只生物的团队是生物对话，按配方建出来的是生态瓶对话。

下面的代码片段都用同一个 `studio`，用完用 `await studio.shutdown()` 结束它。

```python
studio = Studio()
session = await studio.sessions.start_creature(
    "@kt-biome/creatures/general",
    pwd=".",                      # the folder it works in
    llm="openai/gpt-6-luna",      # profile / preset / selector
    name="scratch-helper",        # display-name override
)

print(session.session_id)
print(session.name)        # "scratch-helper"
print(session.creatures)   # list of creature summary dicts

await studio.sessions.stop(session.session_id)
```

（多节点的 lab 部署里，`start_creature(..., on_node="worker-a")` 把生物放到指定的 worker 上；默认的 `"_host"` 表示在本机运行。）

启动一份多生物配方：

```python
session = await studio.sessions.start_terrarium(
    "@kt-biome/terrariums/swe_team",
    pwd=".",
    llm="openai/gpt-6-luna",
)
```

列出和查看：

```python
for item in studio.sessions.list():
    print(item.session_id, item.name, item.creatures, item.running)

handle = studio.sessions.get(session.session_id)
```

在对话里找一只生物：

```python
creature = studio.sessions.find_creature(session.session_id, "swe")
print(creature.agent.config.name)
```

<a id="聊天与生物级操作"></a>

## 聊天和针对一只生物的操作

针对生物的操作，都用 `(session_id, creature_id)` 指定是哪一只。

```python
sid = session.session_id
cid = session.creatures[0]["creature_id"]

stream = studio.sessions.chat.chat(sid, cid, "Hello")
async for chunk in stream:
    print(chunk, end="")

history = await studio.sessions.chat.history(sid, cid)
branches = await studio.sessions.chat.branches(sid, cid)
```

重新生成、编辑和回退都支持分支参数（`turn_index=`、`user_position=`、`branch_view=`），和网页查看器发送的一样，所以脚本能对编辑过的聊天记录指定某个分支：

```python
await studio.sessions.chat.regenerate(sid, cid)
await studio.sessions.chat.regenerate(sid, cid, turn_index=1)
await studio.sessions.chat.edit_message(sid, cid, msg_idx=1, content="better prompt")
await studio.sessions.chat.rewind(sid, cid, msg_idx=1)
```

中断和管理任务：

```python
await studio.sessions.ctl.interrupt(sid, cid)
for job in await studio.sessions.ctl.list_jobs(sid, cid):
    await studio.sessions.ctl.cancel_job(sid, cid, job["job_id"])
```

查看状态：

```python
scratchpad = studio.sessions.state.scratchpad(sid, cid)
studio.sessions.state.patch_scratchpad(sid, cid, {"phase": "review"})
print(studio.sessions.state.env(sid, cid))
print(studio.sessions.state.working_dir(sid, cid))
print(studio.sessions.state.system_prompt(sid, cid)["text"])
```

插件、切换模型和斜杠命令：

```python
plugins = studio.sessions.plugins.list(sid, cid)
await studio.sessions.plugins.toggle(sid, cid, "permgate")

studio.sessions.model.switch(sid, cid, "openai/gpt-6.2-sol")
options = studio.sessions.model.native_tool_options(sid, cid)
await studio.sessions.command.execute(sid, cid, "status")
```

<a id="拓扑管理"></a>

## 改变团队

Studio 在引擎之上提供一组按对话划分的拓扑操作：

```python
swe = "@kt-biome/creatures/swe"
coder = await studio.sessions.start_creature(swe, name="coder")
reviewer = await studio.sessions.start_creature(swe, name="reviewer")
a, b = coder.creatures[0]["creature_id"], reviewer.creatures[0]["creature_id"]

await studio.sessions.add_channel(coder.session_id, "review")
await studio.sessions.connect(a, b, channel="review")
await studio.sessions.disconnect(a, b, channel="review")
```

把原本分开的两个团队连起来时，`Terrarium` 引擎会合并它们，Studio 看到的就只剩一个对话。断开连接让团队一分为二时，引擎把原对话的历史复制到两边各自的记录里。

要更底层的引擎访问，直接用 `studio.engine`：

```python
async def watch():
    async for ev in studio.engine.subscribe():
        print(ev.kind, ev.creature_id, ev.payload)
```

## 目录

目录这一组是命令行和 HTTP 共用的读取和管理操作。

<!-- kt-docs: not run: installs from GitHub -->
```python
packages = studio.catalog.packages.list()
scanned = studio.catalog.packages.scan()

pkg_name = studio.catalog.packages.install(
    "https://github.com/Kohaku-Lab/kt-biome.git"
)
studio.catalog.packages.update(pkg_name)
```

内置组件和 schema：

```python
tools = studio.catalog.builtins.list("tools")
bash_info = studio.catalog.builtins.info("bash")
schema = studio.catalog.introspect.builtin_schema("tools")
```

依赖工作区的目录调用要传入一个工作区，也就是网页版 Studio 里编辑的那个目录：

```python
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace

workspace = LocalWorkspace.open(".")    # the folder that holds creatures/ and modules/
creatures = studio.catalog.creatures.list(workspace)
modules = studio.catalog.modules.list(workspace, "tools")
```

<a id="身份"></a>

## 模型、密钥和登录

`identity` 这一组管的是：LLM 配置和后端、API 密钥、Codex OAuth、MCP 服务器和界面偏好。

```python
for backend in studio.identity.llm.list_backends():
    print(backend["name"], backend["backend_type"])

print("default:", studio.identity.llm.get_default())
studio.identity.llm.set_default("openai/gpt-6-luna")

profiles = studio.identity.llm.list_profiles()
models = studio.identity.llm.list_models()
```

API 密钥：

```python
studio.identity.keys.set("openai", "sk-...")
print(studio.identity.keys.list())
studio.identity.keys.delete("openai")
```

MCP 服务器列表：

```python
studio.identity.mcp.upsert({
    "name": "git",
    "transport": "stdio",
    "command": "uvx",
    "args": ["mcp-server-git"],
})
print(studio.identity.mcp.list())
```

<a id="已保存会话的持久化"></a>

## 存下的对话

列出存下的对话：

```python
for row in studio.persistence.list(refresh=True):
    print(row["name"], row["status"])
```

定位并查看一个存下的对话：

```python
name = studio.persistence.list()[0]["name"]
path = studio.persistence.resolve_path(name)
targets = studio.persistence.history_index(path)["targets"]   # creatures, then "ch:<channel>"
history = studio.persistence.history(path, targets[0])
```

在运行中的引擎里继续：

```python
session = await studio.persistence.resume(name)
```

`viewer` 下的方法生成网页对话查看器用的那些数据：

```python
from kohakuterrarium.session.store import SessionStore

store = SessionStore.open_readonly(path)
try:
    tree = studio.persistence.viewer.tree(store, name)
    summary = studio.persistence.viewer.summary(store, name)
finally:
    store.close()
```

删除一个对话的所有版本：

```python
await studio.sessions.stop(session.session_id)      # a session that runs is not deleted
deleted_paths = studio.persistence.delete(name)
```

并进它的那些对话会一起删掉。加 `artifacts=True` 时，图片、视频和其他文件也一起删，但别的已保存对话可能还要显示的除外。`describe_deletion(name)` 告诉你这样的文件有多少个，`joined` 里是会一并删除的内容。

<a id="挂载策略"></a>

## 连接策略

查一只生物或一个对话适合用哪些方式连上去：

```python
policies = studio.attach.policies_for_creature(cid)
session_policies = studio.attach.policies_for_session(sid)
```

目前这一层只告诉你支持哪些方式。真正的实时流由 HTTP/WebSocket 适配层使用（`/ws/sessions/...`、`/ws/logs`、`/ws/files/...`、`/ws/sessions/.../pty`）。以后可以在 `studio.attach` 下加给程序用的流式辅助方法，`Terrarium` 不用改。

<a id="编辑器"></a>

## 编辑生物和模块

`editors` 这一组管工作区里的文件和脚手架，是网页版 Studio 编辑器下面的那层 Python 代码。

```python
from pathlib import Path

creatures_dir = Path("./creatures")
path = studio.editors.creatures.scaffold(creatures_dir, "my-agent")
studio.editors.creatures.write_prompt(
    creatures_dir,
    "my-agent",
    "prompts/system.md",
    "You are a concise assistant.",
)
```

模块相关的方法和自定义模块编辑器里的操作一一对应：

```python
workspace.scaffold_module("tools", "my_tool", None)     # None: the first starter
workspace.save_module_doc("tools", "my_tool", "# My tool")
```

<a id="错误是类型化的-python-异常"></a>

## 出错时抛的是 Python 异常

Studio 就是普通的 Python 代码，从不抛 HTTP 错误。失败时抛 `kohakuterrarium.errors` 这套异常，嵌入方按真实的异常类型捕获：

```python
from kohakuterrarium import errors

try:
    await studio.persistence.resume("no-such-session")
except errors.NotFoundError as e:
    print("nothing to resume:", e)
except errors.KTError as e:
    print("studio operation failed:", e)
```

HTTP 层（`api/`）在一个适配器里做转换：`NotFoundError` → 404，`ConflictError` → 409，`InvalidRequestError`/`ValueError` → 400，其他 `KTError` → 500。如果你在 Studio 之上做自己的传输层，在边界上照这样映射。

两个 Studio 实例互不相干：对话登记表挂在实例上（跟着它的引擎），所以一个进程里嵌几个 Studio（或在多用户服务器里每个请求一个）不会串数据。

<a id="studio-与-terrarium-怎么选"></a>

## Studio 与生态瓶怎么选

只需要运行时本身的能力，用 `Terrarium`：

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")
    await engine.connect(a, b, channel="handoff")
```

还要做管理，用 `Studio`：

```python
async with Studio() as studio:
    print(studio.catalog.packages.list())
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print([row["name"] for row in studio.persistence.list(refresh=True)])
```

需要下到原始的运行时操作时，有 `Studio.engine`。

<a id="常见误区"></a>

## 容易踩的坑

- **把 Studio 当 Agent 用。** Studio 里没有 LLM。它只管理对话；跑 LLM 控制器的是引擎里的生物。
- **忘了对话这一层。** 针对单只生物的操作要同时给 `session_id` 和 `creature_id`。
- **脚本里一直不关 Studio。** 用 `async with Studio()`，或者调用 `await studio.shutdown()`。
- **在界面里把设置、扩展包、对话的逻辑重写一遍。** 调用 Studio，或调用转给 Studio 的 HTTP 路由；别把这些规则复制一份。

## 延伸阅读

- [从 Python 使用](programmatic-usage.md)：完整的 Python 嵌入指南。
- [生态瓶](terrariums.md)：运行时拓扑和配方。
- [对话与继续](sessions.md)：存下的 `.kohakutr` 记录文件和怎么继续。
- [Python API](../reference/python.md)：方法参考。
