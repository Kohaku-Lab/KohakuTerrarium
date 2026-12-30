---
title: 2.2 的模块位置
summary: 2.2 里哪些模块搬了家，插件、工具和扩展包里的 import 怎么改。
tags:
  - reference
  - migration
---

# 2.2 的模块位置

2.2 重新整理了 `src/kohakuterrarium/`，不再让任何目录里堆着一长串同一前缀的文件。没有做兼容层：把扩展包迁到 2.2 时，import 要跟着改。要求 2.2、又能在 3.0 上运行的扩展包，在 `kohaku.yaml` 里写 `framework: ">=2.2.0,<4.0.0"`，依赖里写 `kohakuterrarium>=2.2.0`。

从 2.2 到 3.0 有哪些变化，见[从 2.2 到 3.0](../guides/from-2-to-3.md)。

## 搬法

同一前缀的一组文件变成一个包，前缀去掉，所以 `core/agent_compact.py` 现在是 `core/agent/history/compact.py`。一个文件装不下的大类，按职责拆成几个 mixin，在一个模块里拼起来（`core/agent/assembly.py`、`session/store/assembly.py`）；你导入的类名不变。

## 第三方代码常导入的路径

| Before | After |
|---|---|
| `core.config_types` | `core.config.types` |
| `core.config.load_agent_config` | `core.config.load.load_agent_config` |
| `core.agent_compact`, `core.agent_model` | `core.agent.history.compact`, `core.agent.model` |
| `llm.anthropic_provider` | `llm.anthropic.provider` |
| `llm.anthropic_format` | `llm.anthropic.format` |
| `llm.openai.OpenAIProvider` | `llm.openai.provider.OpenAIProvider` |
| `llm.openai_sanitize` | `llm.openai.sanitize` |
| `llm.codex_auth`, `llm.codex_provider` | `llm.codex.auth`, `llm.codex.provider` |
| `llm.api_keys`, `llm.backends` | `llm.profiles.api_keys`, `llm.profiles.backends` |
| `llm.profiles.resolve_controller_llm` | `llm.profiles.resolve.resolve_controller_llm` |
| `llm.recovery.{ErrorClass,RetryPolicy,classify_openai_error,backoff_delay}` | `llm.recovery.errors.*` |
| `llm.stream_replay`, `llm.turn_segments` | `llm.stream.replay`, `llm.stream.segments` |
| `terrarium.autosession` | `terrarium.session.autosession` |
| `terrarium.channels.TERRARIUM_ENGINE_KEY` | `terrarium.channels.channels.TERRARIUM_ENGINE_KEY` |
| `session.embedding` | `session.memory.embedding` |
| `session.memory.SessionMemory` | `session.memory.index.SessionMemory` |
| `modules.plugin.manager.PluginManager` | `modules.plugin.manager.manager.PluginManager` |
| `builtins.tools.grep`, `builtins.tools.read` | `builtins.tools.files.grep`, `builtins.tools.files.read` |
| `builtins.tools.bash.ShellTool` | `builtins.tools.bash.bash.ShellTool` |
| `laboratory.ClientConnector` | `laboratory._internal.client.ClientConnector` |

路径都相对于 `kohakuterrarium`。要找以前导入过的某个类，在 `src/kohakuterrarium/` 下搜它的名字；每个包的 `README.md` 说明这一族文件。

## 不按模块路径取工具

想拿到内置工具、又不依赖它的文件在哪里，向目录要：`kohakuterrarium.builtins.tool_catalog.get_builtin_tool("bash")`。

## 测试辅助

测试里需要确定性的模型时，用 `kohakuterrarium.testing.llm`（`ScriptedLLM`）和 `kohakuterrarium.testing.llm_seam`（`install_llm_seam`、`forbid_real_providers`、`LLM_FACTORY_TARGETS`），不用自己逐个给供应商工厂打补丁。

## 以前给扩展包目录打补丁的测试

扩展包目录跟着 `KT_CONFIG_DIR` 走：把这个变量设成一个临时目录，扩展包就在 `<dir>/packages`。以前给 `packages` 模块的 `PACKAGES_DIR` 属性赋值的代码，改为调用 `kohakuterrarium.packages.locations.packages_dir()` 来读取。
