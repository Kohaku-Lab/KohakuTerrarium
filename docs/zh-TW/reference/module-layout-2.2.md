---
title: 2.2 的模組位置
summary: 2.2 把哪些模組搬到哪裡，以及外掛、工具和套件的 import 要怎麼改。
tags:
  - reference
  - migration
---

# 2.2 的模組位置

2.2 版重新整理了 `src/kohakuterrarium/`，讓每個資料夾裡不再有一長串同樣開頭的檔案。舊路徑沒有留相容的替身：把套件升到 2.2 時要改 import。要求 2.2、在 3.0 上也能跑的套件，在 `kohaku.yaml` 寫 `framework: ">=2.2.0,<4.0.0"`，相依套件寫 `kohakuterrarium>=2.2.0`。

從 2.2 到 3.0 改了什麼，看[從 2.2 到 3.0](../guides/from-2-to-3.md)。

## 規則

原本同樣開頭的一組檔案，現在是一個以那個開頭命名的套件，檔名拿掉開頭，所以 `core/agent_compact.py` 變成 `core/agent/history/compact.py`。一個檔案裝不下的大類別，按不同職責拆成 mixin，再在一個模組裡組起來（`core/agent/assembly.py`、`session/store/assembly.py`）；你 import 的類別名稱不變。

## 外部程式常 import 的路徑

| 以前 | 現在 |
|---|---|
| `core.config_types` | `core.config.types` |
| `core.config.load_agent_config` | `core.config.load.load_agent_config` |
| `core.agent_compact`、`core.agent_model` | `core.agent.history.compact`、`core.agent.model` |
| `llm.anthropic_provider` | `llm.anthropic.provider` |
| `llm.anthropic_format` | `llm.anthropic.format` |
| `llm.openai.OpenAIProvider` | `llm.openai.provider.OpenAIProvider` |
| `llm.openai_sanitize` | `llm.openai.sanitize` |
| `llm.codex_auth`、`llm.codex_provider` | `llm.codex.auth`、`llm.codex.provider` |
| `llm.api_keys`、`llm.backends` | `llm.profiles.api_keys`、`llm.profiles.backends` |
| `llm.profiles.resolve_controller_llm` | `llm.profiles.resolve.resolve_controller_llm` |
| `llm.recovery.{ErrorClass,RetryPolicy,classify_openai_error,backoff_delay}` | `llm.recovery.errors.*` |
| `llm.stream_replay`、`llm.turn_segments` | `llm.stream.replay`、`llm.stream.segments` |
| `terrarium.autosession` | `terrarium.session.autosession` |
| `terrarium.channels.TERRARIUM_ENGINE_KEY` | `terrarium.channels.channels.TERRARIUM_ENGINE_KEY` |
| `session.embedding` | `session.memory.embedding` |
| `session.memory.SessionMemory` | `session.memory.index.SessionMemory` |
| `modules.plugin.manager.PluginManager` | `modules.plugin.manager.manager.PluginManager` |
| `builtins.tools.grep`、`builtins.tools.read` | `builtins.tools.files.grep`、`builtins.tools.files.read` |
| `builtins.tools.bash.ShellTool` | `builtins.tools.bash.bash.ShellTool` |
| `laboratory.ClientConnector` | `laboratory._internal.client.ClientConnector` |

路徑都從 `kohakuterrarium` 算起。要找以前 import 過的類別，在 `src/kohakuterrarium/` 底下搜它的名稱；各套件的 `README.md` 說明每一組檔案。

## 不靠模組路徑找工具

想拿內建工具、又不想依賴它的檔案放在哪裡，向目錄要：`kohakuterrarium.builtins.tool_catalog.get_builtin_tool("bash")`。

## 測試用的工具

測試需要結果固定的模型時，用 `kohakuterrarium.testing.llm`（`ScriptedLLM`）和 `kohakuterrarium.testing.llm_seam`（`install_llm_seam`、`forbid_real_providers`、`LLM_FACTORY_TARGETS`），不用一個一個去改各供應商的工廠函式。

## 改過套件資料夾位置的套件測試

套件資料夾跟著 `KT_CONFIG_DIR`：把這個變數指到暫存資料夾，套件就放在 `<dir>/packages`。以前直接指定 `packages` 模組的 `PACKAGES_DIR` 屬性的程式，改呼叫 `kohakuterrarium.packages.locations.packages_dir()` 讀它。
