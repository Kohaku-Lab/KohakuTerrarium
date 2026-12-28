---
title: 在 Python 裡使用 Studio
summary: "Studio 類別：生物目錄、設定、執行中和存下的對話、怎麼連上和編輯器，給你自己的服務或腳本用。"
tags:
  - guides
  - studio
  - python
  - embedding
---

# 在 Python 裡使用 Studio

給 Python 服務、腳本或你自己的網頁用。做生物的那個 Studio 頁面，見[Studio：養一隻生物](raising-creatures.md)。

`Studio` 在 `Terrarium` 引擎上面，負責管理。命令列和網頁做得到的事，都分組整理在這裡：目錄、設定和登入、對話、存下的對話紀錄、怎麼連上，以及編輯生物。

先讀概念：[Studio](../concepts/studio.md)、[生態瓶](../concepts/multi-agent/terrarium.md)。每個方法的名稱看 [Python API](../reference/python.md)。

## 快速開始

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

寫腳本時用 `async with Studio()`：它會啟動自己的引擎，離開時關掉。已經有引擎的話，直接傳給它：

```python
from kohakuterrarium import Studio, Terrarium

engine = Terrarium()
studio = Studio(engine=engine)
```

<a id="建構模式"></a>

## 幾種開始方式

### 空的 Studio

```python
async with Studio() as studio:
    print(studio.sessions.list())
```

這樣會得到一個空的引擎，之後用 `studio.sessions` 加對話（session）進去。

### 單一生物

```python
studio = await Studio.with_creature("@kt-biome/creatures/general")
try:
    sessions = studio.sessions.list()
    print(sessions[0].session_id)
finally:
    await studio.shutdown()
```

只要一隻生物時用 `with_creature()`。它回傳 `Studio`，剛開的對話在 `studio.sessions.list()` 裡。

### Terrarium 配方

```python
studio = await Studio.from_recipe("@kt-biome/terrariums/swe_team")
try:
    session = studio.sessions.list()[0]
    print(session.name, session.creatures)      # swe_team 3
finally:
    await studio.shutdown()
```

一份配方會變成一張圖，也就是一段對話，配方裡的生物都在裡面。它跟其他對話一樣：會存檔、在 `studio.sessions.list()` 裡有名字、之後能接著做。

### 接著做存下的對話

```python
async with Studio() as studio:
    saved = studio.persistence.list(refresh=True)[0]["name"]     # 最新的一個
    session = await studio.persistence.resume(saved)
    print(session.session_id)
```

或者直接用它開一個 Studio：

```python
async with await Studio.resume(saved) as studio:
    print(studio.sessions.list())
```

兩種都可以給完整路徑，或放在預設資料夾裡的檔名。對話清單上顯示的標題不是這個名稱。

<a id="活動工作階段"></a>

## 執行中的對話

引擎裡的一張圖，在 Studio 裡就是一段**對話（session）**。只有一隻生物的是生物對話，用配方開的是生態瓶對話。

從這裡開始的程式片段共用同一個 `studio`；最後用 `await studio.shutdown()` 結束它。

```python
studio = Studio()
session = await studio.sessions.start_creature(
    "@kt-biome/creatures/general",
    pwd=".",                      # 它工作的資料夾
    llm="openai/gpt-6-luna",      # profile / preset / 選擇器
    name="scratch-helper",        # 顯示名稱覆寫
)

print(session.session_id)
print(session.name)        # "scratch-helper"
print(session.creatures)   # 生物摘要 dict 的列表

await studio.sessions.stop(session.session_id)
```

（有好幾台電腦時，`start_creature(..., on_node="worker-a")` 可以指定跑在哪一台；預設 `"_host"` 就是本機。）

啟動一份有好幾隻生物的配方：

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

在對話裡找一隻生物：

```python
creature = studio.sessions.find_creature(session.session_id, "swe")
print(creature.agent.config.name)
```

<a id="聊天與生物範圍的操作"></a>

## 聊天，以及對一隻生物做的事

這些操作都用 `(session_id, creature_id)` 指定是哪一隻。

```python
sid = session.session_id
cid = session.creatures[0]["creature_id"]

stream = studio.sessions.chat.chat(sid, cid, "Hello")
async for chunk in stream:
    print(chunk, end="")

history = await studio.sessions.chat.history(sid, cid)
branches = await studio.sessions.chat.branches(sid, cid)
```

重新產生、編輯、倒回：在改過的對話裡，可以用 `turn_index=`、`user_position=`、`branch_view=` 指定哪一個分支，網頁送的也是這些：

```python
await studio.sessions.chat.regenerate(sid, cid)
await studio.sessions.chat.regenerate(sid, cid, turn_index=1)
await studio.sessions.chat.edit_message(sid, cid, msg_idx=1, content="better prompt")
await studio.sessions.chat.rewind(sid, cid, msg_idx=1)
```

停掉正在做的事和中斷：

```python
await studio.sessions.ctl.interrupt(sid, cid)
for job in await studio.sessions.ctl.list_jobs(sid, cid):
    await studio.sessions.ctl.cancel_job(sid, cid, job["job_id"])
```

查看狀態：

```python
scratchpad = studio.sessions.state.scratchpad(sid, cid)
studio.sessions.state.patch_scratchpad(sid, cid, {"phase": "review"})
print(studio.sessions.state.env(sid, cid))
print(studio.sessions.state.working_dir(sid, cid))
print(studio.sessions.state.system_prompt(sid, cid)["text"])
```

外掛、切換模型、斜線指令：

```python
plugins = studio.sessions.plugins.list(sid, cid)
await studio.sessions.plugins.toggle(sid, cid, "permgate")

studio.sessions.model.switch(sid, cid, "openai/gpt-6.2-sol")
options = studio.sessions.model.native_tool_options(sid, cid)
await studio.sessions.command.execute(sid, cid, "status")
```

<a id="拓樸管理"></a>

## 改變團隊

Studio 可以在一段對話裡把生物接上或斷開：

```python
swe = "@kt-biome/creatures/swe"
coder = await studio.sessions.start_creature(swe, name="coder")
reviewer = await studio.sessions.start_creature(swe, name="reviewer")
a, b = coder.creatures[0]["creature_id"], reviewer.creatures[0]["creature_id"]

await studio.sessions.add_channel(coder.session_id, "review")
await studio.sessions.connect(a, b, channel="review")
await studio.sessions.disconnect(a, b, channel="review")
```

接線把兩張圖接在一起時，引擎會合併它們，Studio 看到的就是一段對話。斷開讓圖分成兩張時，兩邊各拿一份原本的歷史。

要直接用引擎時，它在 `studio.engine`：

```python
async def watch():
    async for ev in studio.engine.subscribe():
        print(ev.kind, ev.creature_id, ev.payload)
```

## 目錄

命令列和網頁用的也是這些：

<!-- kt-docs: not run: installs from GitHub -->
```python
packages = studio.catalog.packages.list()
scanned = studio.catalog.packages.scan()

pkg_name = studio.catalog.packages.install(
    "https://github.com/Kohaku-Lab/kt-biome.git"
)
studio.catalog.packages.update(pkg_name)
```

內建模組與 schema：

```python
tools = studio.catalog.builtins.list("tools")
bash_info = studio.catalog.builtins.info("bash")
schema = studio.catalog.introspect.builtin_schema("tools")
```

有些呼叫需要一個工作區，也就是網頁 Studio 裡在編輯的那個資料夾：

```python
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace

workspace = LocalWorkspace.open(".")    # 裡面有 creatures/ 和 modules/ 的資料夾
creatures = studio.catalog.creatures.list(workspace)
modules = studio.catalog.modules.list(workspace, "tools")
```

<a id="身份"></a>

## 設定與登入

這一組包含模型設定和供應商、API 金鑰、Codex 登入、MCP 伺服器和介面偏好。

```python
for backend in studio.identity.llm.list_backends():
    print(backend["name"], backend["backend_type"])

print("default:", studio.identity.llm.get_default())
studio.identity.llm.set_default("openai/gpt-6-luna")

profiles = studio.identity.llm.list_profiles()
models = studio.identity.llm.list_models()
```

API 金鑰：

```python
studio.identity.keys.set("openai", "sk-...")
print(studio.identity.keys.list())
studio.identity.keys.delete("openai")
```

MCP 伺服器：

```python
studio.identity.mcp.upsert({
    "name": "git",
    "transport": "stdio",
    "command": "uvx",
    "args": ["mcp-server-git"],
})
print(studio.identity.mcp.list())
```

<a id="已儲存工作階段的持久化"></a>

## 存下的對話

列出存下的對話：

```python
for row in studio.persistence.list(refresh=True):
    print(row["name"], row["status"])
```

找到一個，看它的內容：

```python
name = studio.persistence.list()[0]["name"]
path = studio.persistence.resolve_path(name)
targets = studio.persistence.history_index(path)["targets"]   # 先是生物，再來是 "ch:<頻道>"
history = studio.persistence.history(path, targets[0])
```

在執行中的引擎裡接著做：

```python
session = await studio.persistence.resume(name)
```

要在自己的介面顯示存下的對話，可以拿到跟網頁一樣的資料：

```python
from kohakuterrarium.session.store import SessionStore

store = SessionStore.open_readonly(path)
try:
    tree = studio.persistence.viewer.tree(store, name)
    summary = studio.persistence.viewer.summary(store, name)
finally:
    store.close()
```

刪掉一段對話，連同它的所有版本：

```python
await studio.sessions.stop(session.session_id)      # 正在執行的對話不會被刪除
deleted_paths = studio.persistence.delete(name)
```

併進它的對話也會一起刪。加 `artifacts=True` 時，圖片、影片和其他檔案也一起刪，除非另一段存下的對話可能還要顯示它們；`describe_deletion(name)` 會告訴你有多少，`joined` 是會一起刪掉的對話。

<a id="attach-政策"></a>

## 有哪些連法

問一隻生物或一段對話可以用哪些方式連上：

```python
policies = studio.attach.policies_for_creature(cid)
session_policies = studio.attach.policies_for_session(sid)
```

現在這裡只回答有哪些連法。真正的即時串流是 HTTP 和 WebSocket 介面在用（`/ws/sessions/...`、`/ws/logs`、`/ws/files/...`、`/ws/sessions/.../pty`）；之後可以在 `studio.attach` 底下加給 Python 用的串流方法，`Terrarium` 不用改。

<a id="編輯器"></a>

## 編輯生物和模組

網頁 Studio 編輯器用的就是這一組，管工作區裡的檔案和產生新檔案的範本。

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

自己寫的模組也可以：

```python
workspace.scaffold_module("tools", "my_tool", None)     # None：用第一個範本
workspace.save_module_doc("tools", "my_tool", "# My tool")
```

<a id="錯誤是型別化的-python-例外"></a>

## 出錯時

出錯時丟出 `kohakuterrarium.errors` 裡的例外，跟 HTTP 無關，照一般方式 catch 就行：

```python
from kohakuterrarium import errors

try:
    await studio.persistence.resume("no-such-session")
except errors.NotFoundError as e:
    print("nothing to resume:", e)
except errors.KTError as e:
    print("studio operation failed:", e)
```

KT 的 HTTP 伺服器這樣對應：`NotFoundError` 是 404，`ConflictError` 是 409，`InvalidRequestError` 和 `ValueError` 是 400，其他 `KTError` 是 500。自己做伺服器時可以照著做。

兩個 Studio 互不影響：各自只管自己引擎裡的對話。同一個 process 裡可以有好幾個。

## Studio vs Terrarium

只需要跑生物時，用 `Terrarium`：

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")
    await engine.connect(a, b, channel="handoff")
```

還需要管理功能時，用 `Studio`：

```python
async with Studio() as studio:
    print(studio.catalog.packages.list())
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print([row["name"] for row in studio.persistence.list(refresh=True)])
```

要直接用引擎時，隨時可以用 `Studio.engine`。

<a id="常見陷阱"></a>

## 容易弄錯的地方

- **把 Studio 當成 agent。** Studio 裡沒有模型，它只做管理。會思考的是引擎裡的生物。
- **只給生物的 id。** 對某隻生物做事，要同時給 `session_id` 和 `creature_id`。
- **程式結束時沒關掉。** 用 `async with Studio()`，或呼叫 `await studio.shutdown()`。
- **在自己的介面裡把設定、套件或對話的規則重寫一遍。** 呼叫 Studio 或 KT 的 HTTP route 就好。

## 延伸閱讀

- [從 Python 使用](programmatic-usage.md)：完整的說明。
- [生態瓶](terrariums.md)：配方，以及執行中怎麼改團隊。
- [工作紀錄與恢復](sessions.md)：存下的 `.kohakutr` 檔案。
- [Python API](../reference/python.md)：每個方法。
