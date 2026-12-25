---
title: Studio
summary: 在 Python 里使用 Studio：生物目录、设置、运行中的和存下的会话，以及编辑生物。
tags:
  - guides
  - studio
  - python
  - embedding
---

# 在 Python 里使用 Studio

这一页给想把 KohakuTerrarium 放进 Python 服务、自动化程序或自己的网页的人。

`Studio` 在 `Terrarium` 引擎上面，负责管理。命令行和网页做得到的事，都整理成几组放在这里：目录、设置与登录、会话、存下的对话、怎么连上，以及编辑生物。

先读概念：[Studio](../concepts/studio.md)、[Terrarium](../concepts/multi-agent/terrarium.md)。每个方法的名称见 [Python API](../reference/python.md)。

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

写脚本时用 `async with Studio()`：它会启动自己的引擎，离开时关掉。已经有引擎的话，传给它就好：

```python
from kohakuterrarium import Studio, Terrarium

engine = Terrarium()
studio = Studio(engine=engine)
```

<a id="构造方式"></a>

## 几种开始的方式

### 空 Studio

```python
async with Studio() as studio:
    print(studio.sessions.list())
```

这样会有一个空的引擎，之后用 `studio.sessions` 加入会话。

### 单只生物

```python
studio = await Studio.with_creature("@kt-biome/creatures/general")
try:
    sessions = studio.sessions.list()
    print(sessions[0].session_id)
finally:
    await studio.shutdown()
```

`with_creature()` 适合只要一只生物的时候。它返回 `Studio`，刚创建的会话在 `studio.sessions.list()` 里。

### Terrarium 配方

```python
studio = await Studio.from_recipe("@kt-biome/terrariums/swe_team")
try:
    session = studio.sessions.list()[0]
    print(session.name, session.creatures)      # swe_team 3
finally:
    await studio.shutdown()
```

一份配方会变成一张图，也就是一个会话，配方里的生物都在里面。它和其他会话一样：会存档、在 `studio.sessions.list()` 里有名字、之后可以恢复。

### 恢复已保存的会话

```python
async with Studio() as studio:
    saved = studio.persistence.list(refresh=True)[0]["name"]     # 最新的一个
    session = await studio.persistence.resume(saved)
    print(session.session_id)
```

或者直接用它开一个 Studio：

```python
async with await Studio.resume(saved) as studio:
    print(studio.sessions.list())
```

两者都可以给完整的路径，或平常存放的文件夹里的文件名。会话在列表上的标题不是这个名称。

<a id="活动会话"></a>

## 运行中的会话

引擎里的一张图，在 Studio 里就是一个**会话**。只有一只生物的是生物会话，用配方创建的是生态瓶会话。

从这里开始的代码片段都用同一个 `studio`；最后用 `await studio.shutdown()` 结束它。

```python
studio = Studio()
session = await studio.sessions.start_creature(
    "@kt-biome/creatures/general",
    pwd=".",                      # 它工作的文件夹
    llm="openai/gpt-6-luna",      # profile / preset / 选择器
    name="scratch-helper",        # 显示名称覆写
)

print(session.session_id)
print(session.name)        # "scratch-helper"
print(session.creatures)   # 生物摘要 dict 的列表

await studio.sessions.stop(session.session_id)
```

（有好几台机器时，`start_creature(..., on_node="worker-a")` 可以指定在哪一台运行；默认 `"_host"` 就是这一台。）

启动有好几只生物的配方：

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

在会话里找一只生物：

```python
creature = studio.sessions.find_creature(session.session_id, "swe")
print(creature.agent.config.name)
```

<a id="聊天与生物级操作"></a>

## 聊天和对一只生物做的事

这些操作都用 `(session_id, creature_id)` 指出是哪一只。

```python
sid = session.session_id
cid = session.creatures[0]["creature_id"]

stream = studio.sessions.chat.chat(sid, cid, "Hello")
async for chunk in stream:
    print(chunk, end="")

history = await studio.sessions.chat.history(sid, cid)
branches = await studio.sessions.chat.branches(sid, cid)
```

重新生成、编辑、倒带：可以用 `turn_index=`、`user_position=`、`branch_view=` 指定编辑过的对话里的哪一个分支，网页送的也是这些：

```python
await studio.sessions.chat.regenerate(sid, cid)
await studio.sessions.chat.regenerate(sid, cid, turn_index=1)
await studio.sessions.chat.edit_message(sid, cid, msg_idx=1, content="better prompt")
await studio.sessions.chat.rewind(sid, cid, msg_idx=1)
```

停止工作和中断：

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

插件、切换模型、斜线命令：

```python
plugins = studio.sessions.plugins.list(sid, cid)
await studio.sessions.plugins.toggle(sid, cid, "permgate")

studio.sessions.model.switch(sid, cid, "openai/gpt-6.2-sol")
options = studio.sessions.model.native_tool_options(sid, cid)
await studio.sessions.command.execute(sid, cid, "status")
```

<a id="拓扑管理"></a>

## 改变团队

Studio 可以在一个会话里连接和断开生物：

```python
swe = "@kt-biome/creatures/swe"
coder = await studio.sessions.start_creature(swe, name="coder")
reviewer = await studio.sessions.start_creature(swe, name="reviewer")
a, b = coder.creatures[0]["creature_id"], reviewer.creatures[0]["creature_id"]

await studio.sessions.add_channel(coder.session_id, "review")
await studio.sessions.connect(a, b, channel="review")
await studio.sessions.disconnect(a, b, channel="review")
```

连接把两张图接在一起时，引擎会合并它们，Studio 看到的就是一个会话。断开而分成两张图时，两边各有一份原来的历史。

要直接用引擎时，它在 `studio.engine`：

```python
async def watch():
    async for ev in studio.engine.subscribe():
        print(ev.kind, ev.creature_id, ev.payload)
```

## 目录

命令行和网页用的也是这些：

<!-- kt-docs: not run: installs from GitHub -->
```python
packages = studio.catalog.packages.list()
scanned = studio.catalog.packages.scan()

pkg_name = studio.catalog.packages.install(
    "https://github.com/Kohaku-Lab/kt-biome.git"
)
studio.catalog.packages.update(pkg_name)
```

内置组件与 schema：

```python
tools = studio.catalog.builtins.list("tools")
bash_info = studio.catalog.builtins.info("bash")
schema = studio.catalog.introspect.builtin_schema("tools")
```

有些调用需要一个工作区，也就是在网页的 Studio 里编辑的那个文件夹：

```python
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace

workspace = LocalWorkspace.open(".")    # 里面有 creatures/ 和 modules/ 的文件夹
creatures = studio.catalog.creatures.list(workspace)
modules = studio.catalog.modules.list(workspace, "tools")
```

<a id="身份"></a>

## 设置与登录

这一组包括模型设置和供应商、API 密钥、Codex 登录、MCP 服务器和界面偏好。

```python
for backend in studio.identity.llm.list_backends():
    print(backend["name"], backend["backend_type"])

print("default:", studio.identity.llm.get_default())
studio.identity.llm.set_default("openai/gpt-6-luna")

profiles = studio.identity.llm.list_profiles()
models = studio.identity.llm.list_models()
```

API key：

```python
studio.identity.keys.set("openai", "sk-...")
print(studio.identity.keys.list())
studio.identity.keys.delete("openai")
```

MCP 服务器：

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

## 存下的会话

列出存下的会话：

```python
for row in studio.persistence.list(refresh=True):
    print(row["name"], row["status"])
```

找到一个，看它的内容：

```python
name = studio.persistence.list()[0]["name"]
path = studio.persistence.resolve_path(name)
targets = studio.persistence.history_index(path)["targets"]   # 先是生物，再来是 "ch:<频道>"
history = studio.persistence.history(path, targets[0])
```

在运行中的引擎里恢复：

```python
session = await studio.persistence.resume(name)
```

要在自己的界面里显示存下的会话，可以取得和网页一样的数据：

```python
from kohakuterrarium.session.store import SessionStore

store = SessionStore.open_readonly(path)
try:
    tree = studio.persistence.viewer.tree(store, name)
    summary = studio.persistence.viewer.summary(store, name)
finally:
    store.close()
```

删除一个会话，连同它的所有版本：

```python
await studio.sessions.stop(session.session_id)      # 正在运行的会话不会被删除
deleted_paths = studio.persistence.delete(name)
```

并入它的会话会一起删除。加上 `artifacts=True` 时，图片、视频和其他文件也会删除，除非另一个已保存的会话可能还要显示它们；`describe_deletion(name)` 会告诉你有多少，`joined` 则是会一起删除的会话。

<a id="挂载策略"></a>

## 可以怎么连上

问问看一只生物或一个会话可以用哪些方式连上：

```python
policies = studio.attach.policies_for_creature(cid)
session_policies = studio.attach.policies_for_session(sid)
```

这里只回答可不可以。真正的实时内容在 HTTP 服务器的 WebSocket（`/ws/sessions/...`、`/ws/logs`、`/ws/files/...`、`/ws/sessions/.../pty`）；在 Python 里请用生物的 `run_stream()` 和 `attach()`。

<a id="编辑器"></a>

## 编辑生物和模块

网页的 Studio 编辑器用的就是这一组，负责工作区里的文件和生成新文件的模板。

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

自己写的模块也可以：

```python
workspace.scaffold_module("tools", "my_tool", None)     # None：用第一个模板
workspace.save_module_doc("tools", "my_tool", "# My tool")
```

<a id="错误是类型化的-python-异常"></a>

## 出错时

出错时会抛出 `kohakuterrarium.errors` 里的异常，和 HTTP 无关，照一般的方式接住就好：

```python
from kohakuterrarium import errors

try:
    await studio.persistence.resume("no-such-session")
except errors.NotFoundError as e:
    print("nothing to resume:", e)
except errors.KTError as e:
    print("studio operation failed:", e)
```

KT 的 HTTP 服务器这样对应：`NotFoundError` 是 404，`ConflictError` 是 409，`InvalidRequestError` 和 `ValueError` 是 400，其他 `KTError` 是 500。自己做服务器时可以照着做。

两个 Studio 互不影响：每个只管自己引擎里的会话。同一个进程里可以有好几个。

## Studio 与 Terrarium 怎么选

只需要运行生物时，用 `Terrarium`：

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")
    await engine.connect(a, b, channel="handoff")
```

还需要管理的功能时，用 `Studio`：

```python
async with Studio() as studio:
    print(studio.catalog.packages.list())
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print([row["name"] for row in studio.persistence.list(refresh=True)])
```

要直接用引擎时，随时可以用 `Studio.engine`。

<a id="常见误区"></a>

## 容易弄错的地方

- **把 Studio 当成 Agent。** Studio 里没有模型，它只管理。会思考的是引擎里的生物。
- **只给生物的 id。** 对一只生物做的事，要同时给 `session_id` 和 `creature_id`。
- **程序结束时没有关掉。** 用 `async with Studio()`，或调用 `await studio.shutdown()`。
- **在自己的界面里重写一遍设置、包或会话的规则。** 调用 Studio 或 KT 的 HTTP 路由就好。

## 另请参阅

- [从 Python 使用](programmatic-usage.md)：完整的说明。
- [生态瓶](terrariums.md)：配方，以及运行中怎么改变团队。
- [会话与恢复](sessions.md)：存下的 `.kohakutr` 文件。
- [Python API](../reference/python.md)：每个方法。
