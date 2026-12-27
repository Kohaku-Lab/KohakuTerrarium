"""The answers of the slash commands in Simplified Chinese."""

WORDS = {
    # The end of a session
    "Session saved. To resume:": "对话已保存。要继续：",
    'Session "{title}" saved. To resume:': "对话“{title}”已保存。要继续：",
    # Shared
    "{n} message": "{n} 条消息",
    "{n} messages": "{n} 条消息",
    "Usage: {line}": "用法：{line}",
    "Unknown command: /{name}": "没有这个命令：/{name}",
    "Your account is limited on this server and cannot run /{name}.": (
        "你的账号在这台服务器上受限，不能执行 /{name}。"
    ),
    "There is no creature here.": "这里没有可用的生物。",
    "no creature here": "这里没有可用的生物",
    "no focused creature": "没有选中生物",
    "No creature selected": "没有选中生物",
    "unknown creature: {name}": "没有这只生物：{name}",
    "There is no creature here, or no saved session.": "这里没有生物，或没有保存的对话。",
    "Failed to parse arguments: {error}": "无法解析参数：{error}",
    "Working directory: {path}": "工作目录：{path}",
    "enabled": "已启用",
    "disabled": "已停用",
    "running": "运行中",
    "stopped": "已停止",
    "yes": "是",
    "no": "否",
    "status": "状态",
    # What each command does
    "List or switch the live branch of a turn (regen / edit alternatives)": (
        "某一轮有多个版本时，列出或切换（由 regen / edit 产生）"
    ),
    "List channels the focused creature participates in": "列出当前这只生物参与的频道",
    "Clear conversation context (history preserved in session)": (
        "清除上下文（聊天记录仍保留）"
    ),
    "Compact conversation context now": "立即压缩上下文",
    "Inspect + manage Drive records (list/show/create/pause/…)": (
        "查看和管理 Drive（list/show/create/pause/…）"
    ),
    "Edit a past user message and re-run from it": "编辑之前的用户消息并从该处重新运行",
    "List process environment variables (credential keys redacted). Optional substring filter: /env [<filter>]": (
        "列出环境变量（密钥之类的会隐去）。只看名称里有某些字的：/env [<filter>]"
    ),
    "Exit the session": "退出对话",
    "Fork the current session into a new file": "把当前对话分支到新文件",
    "Show available commands": "显示可用命令",
    "List running jobs for the focused creature": "列出当前这只生物正在运行的任务",
    "Show or change the memory: [name] | set <name> <text> | share <name> | keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | from <project>": (
        "查看或修改记忆：[名称] | set <名称> <内容> | share <名称> | keep <名称> | here <名称> | delete <名称> | before <名称> | back <名称> [编号] | clear | from <项目>"
    ),
    "<name>": "<名称>",
    "<text>": "<内容>",
    "List, inspect, turn on/off, or edit module options at runtime (plugins + tools + provider-native tools). /module enable|disable|set|edit|reset <name> …": (
        "在运行时列出、查看、启用/停用或编辑模块选项（插件 + 工具 + 供应商原生工具）。/module enable|disable|set|edit|reset <name> …"
    ),
    "List plugins or toggle enable/disable": "列出插件或切换启用/停用",
    "Regenerate the last assistant response with current settings": (
        "使用当前设置重新生成上一条助手回复"
    ),
    "Inspect missing historical images and confirm their replacement": (
        "检查缺失的历史图片并确认替换"
    ),
    "Open the interactive settings overlay (keys, providers, models, MCP)": (
        "打开交互式设置面板（密钥、供应商、模型、MCP）"
    ),
    "List / enable / disable / show procedural skills": "列出 / 启用 / 停用 / 查看流程性技能",
    "Spawn a new creature from a recipe (privileged focus only)": (
        "按配方创建新生物（当前这只要有特权）"
    ),
    "Start a stopped creature": "启动已停止的生物",
    "Show the status of the creature and its session": "显示生物和对话的状态",
    "Stop the focused (or named) creature": "停止当前这只（或指定名称的）生物",
    "Show the creature's current effective system prompt (read-only).": (
        "显示生物当前生效的系统提示词（只读）。"
    ),
    "View or override provider-native tool options for this session (e.g. /tool_options <tool> <option>=<value>)": (
        "查看或覆盖这个对话的供应商原生工具选项（例如 /tool_options <tool> <option>=<value>）"
    ),
    "Show what wakes the creature, or tell it something at set times: every 30m <text> | hourly 15 <text> | daily 09:00 <text> | when charging: <text> | remove <number>": "列出唤醒生物的东西，或在固定时间告诉它一件事：every 30m <内容> | hourly 15 <内容> | daily 09:00 <内容> | when charging: <内容> | remove <编号>",
    "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]": (
        "未发送的消息：列出、send [NUMBER] 发送或 drop [NUMBER] 丢弃"
    ),
    "Show or switch the creature's working directory: /workspace [<path>]": (
        "显示或切换生物的工作目录：/workspace [<path>]"
    ),
    "Manage drives with a goal (set/show/list/pause/…)": "管理带目标的 Drive（set/show/list/pause/…）",
    "Desktops of the creatures: list, reset, delete <id>": (
        "生物使用的桌面：list、reset、delete <id>"
    ),
    "Persistent mode: keep working until the task is done (on/off/status)": (
        "持久模式：持续工作到任务完成（on/off/status）"
    ),
    # /branch, /regen, /edit, /fork
    "No branches recorded yet.": "还没有任何分支。",
    "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}": (
        "第 {turn} 轮 编辑 {n}/{count}：分支 {branches} — {preview!r}"
    ),
    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})": (
        "第 {turn} 轮 重新生成 1..{count}：分支 {branches}（最新：{latest}）"
    ),
    "No multi-branch turns yet — every turn has a single live response.": (
        "还没有哪一轮有多个分支，每一轮都只有一个回复。"
    ),
    "Turns with alternatives:": "这几轮有其他版本：",
    "Use '/branch <turn> <branch_id>' to switch.": (
        "用 /branch <turn> <branch_id> 切换。"
    ),
    "Switched every turn back to its latest branch ({messages}).": (
        "每一轮都切回最新的分支（{messages}）。"
    ),
    "turn_index and branch_id must be integers.": "turn_index 和 branch_id 必须是整数。",
    "Turn {turn} has no recorded events.": "第 {turn} 轮没有任何记录。",
    "Turn {turn} has no branch {branch}. Available: {branches}": (
        "第 {turn} 轮没有分支 {branch}。可用的有：{branches}"
    ),
    "Switched turn {turn} → branch {branch} ({messages} live).": (
        "第 {turn} 轮已切换 → 分支 {branch}（当前 {messages}）。"
    ),
    "Regenerating last response...": "正在重新生成上一条回复…",
    "Index {index} out of range (conversation has {messages})": (
        "编号 {index} 超出范围（聊天记录有 {messages}）"
    ),
    "Edited message {index} and re-running...": "已编辑消息 {index}，正在重新运行…",
    "No events to fork from.": "没有可以分支的内容。",
    "Fork failed: {error}": "分支失败：{error}",
    "Forked at event {event} → {path}\nResume with: kt resume {path}": (
        "已从事件 {event} 分支 → {path}\n用这个继续：kt resume {path}"
    ),
    "Not in the fork: {names}. It says why.": ("分支里没有：{names}。原因写在分支里。"),
    # /btw, /channels, /jobs
    "Ask something beside the conversation; --continue QUESTION, --more, --open and --stop go on with the newest one": "在对话旁边另外问一件事；--continue 问题、--more、--open、--stop 都接着最新的那一段",
    '"{title}" is asked beside the conversation. /btw --open shows it.': "已在旁边问了“{title}”。用 /btw --open 查看。",
    '"{title}" goes on beside the conversation.': "“{title}”在旁边继续。",
    "Asked here, the newest first; every command also takes one of the IDs:": "在这里问过的，最新的在前；每个命令也可以接其中一个编号：",
    "Nothing was asked with /btw here yet": "这里还没用 /btw 问过问题",
    "{command} allows more and takes the question up again.": "{command} 会放宽上限，并接着回答这个问题。",
    "Context forks and /btw are disabled (fork_enabled: false)": "上下文分支和 /btw 已停用（fork_enabled: false）",
    "The fork sub-agent is unavailable": "没有 fork 这个子代理",
    "Not a /btw conversation": "这不是 /btw 的提问",
    "Side conversation not found for this creature": "找不到这只生物的这条顺便问",
    "Side conversation has no saved context": "这条顺便问没有保存内容",
    "Side conversation is still running; wait or stop it before following up": "顺便问还在回答；先等它，或停止它，再接着问",
    "Side conversation stopped": "顺便问已停止",
    "Side conversation is not running": "顺便问没有在运行",
    "A follow-up question is required": "请写下要接着问的问题",
    "{name}: no channels (single-creature setup?)": "{name}：没有频道（只有一只生物？）",
    "Channels for {name}:": "{name} 的频道：",
    "listen: {channels}": "收听：{channels}",
    "send:   {channels}": "发送：{channels}",
    "No jobs (executor unavailable)": "没有任务（这里不能运行任务）",
    "could not read jobs: {error}": "无法读取任务：{error}",
    "No running jobs": "没有运行中的任务",
    "Running jobs:": "运行中的任务：",
    # /clear, /compact, /status
    "Clear {messages}?": "要清除 {messages}吗？",
    "Clear {messages} from conversation context?\nChat history will be preserved in the session log.": (
        "要从上下文清除 {messages}吗？\n聊天记录仍会保留。"
    ),
    "Conversation cleared ({messages} removed from context).": (
        "上下文已清除（移除 {messages}）。"
    ),
    "Context cleared": "上下文已清除",
    "Compaction not configured.": "没有配置压缩。",
    "Compaction already in progress.": "正在压缩中。",
    "Compaction already in progress": "正在压缩中",
    "Cannot compact: this creature has no controller.": (
        "无法压缩：这只生物没有控制器。"
    ),
    "Compaction unavailable": "无法压缩",
    "Nothing to compact yet — the conversation is too short.": "还没有可压缩的内容，上下文还太短。",
    "Nothing to compact": "没有可压缩的内容",
    "Compaction ignored because another compact job is running.": (
        "已有另一次压缩在进行，这次跳过。"
    ),
    "Compaction already running": "已在压缩",
    "Compaction was not triggered.": "没有开始压缩。",
    "Compaction not triggered": "没有开始压缩",
    "Compaction triggered.": "已开始压缩。",
    "Context compaction started": "已开始压缩上下文",
    "Agent Status": "生物状态",
    "Agent": "生物",
    "Model": "模型",
    "Messages": "消息",
    "Tools": "工具",
    "Running jobs": "运行中的任务",
    "Compacting": "压缩中",
    # /env, /exit, /workspace, /settings, /system_prompt
    "No matching variables.": "没有匹配的变量。",
    "No environment variables visible.": "没有可见的环境变量。",
    "Environment ({n} vars):": "环境变量（{n} 个）：",
    "There is no terminal to leave here. The session runs on the server and goes on when you close this page; stop it from the session list.": (
        "这里不是终端，没什么可退出的。对话在服务器上运行，关掉这个页面也会继续；要停止请到对话列表。"
    ),
    "Exiting session.": "正在退出对话。",
    "Are you sure you want to exit this session?": "确定要退出这个对话吗？",
    "The working folder of this creature cannot be switched.": "这只生物不能切换工作目录。",
    "Working directory → {path}": "工作目录 → {path}",
    "The settings overlay needs a terminal. Here, open the Settings page of the app.": (
        "设置面板需要终端。在这里请打开应用的设置页。"
    ),
    "Settings overlay is only available in the Rich CLI.\nUse `kt config` from the shell for the same changes, or\nedit {files} directly.": (
        "设置面板只在 Rich CLI 里有。\n可以在命令行用 `kt config` 做同样的修改，或\n直接编辑 {files}。"
    ),
    "Settings overlay unavailable in this frontend": "这个界面没有设置面板",
    "This creature does not expose get_system_prompt.": (
        "这只生物没有提供 get_system_prompt。"
    ),
    "Failed to read system prompt: {error}": "无法读取系统提示词：{error}",
    "(system prompt is empty)": "（系统提示词为空）",
    "The model was told about these parts along with its messages. They become part of the system prompt with the next compaction: {parts}": (
        "这些部分已经随消息告诉模型了，下次压缩时才会写进系统提示词：{parts}"
    ),
    # /help
    "Available commands:": "可用的命令：",
    "Commands": "命令",
    "(aliases: {names})": "（别名：{names}）",
    "Keyboard shortcuts:": "键盘快捷键：",
    "Submit message": "发送消息",
    "Insert newline": "换行",
    "Go on in a new line": "接着写下一行",
    "Move in the input (at its start or end: through the history)": "在输入中移动（到头尾时改看历史）",
    "Force prev / next in history": "直接看上一条 / 下一条历史",
    "Reverse-incremental history search": "边输入边往回搜索历史",
    "Start / end of line": "行首 / 行尾",
    "Delete previous word": "删除前一个词",
    "Cut to end / start of line": "剪切到行尾 / 行首",
    "Paste what was cut last": "粘贴剪切的文字",
    "Interrupt the running creature": "中断运行中的生物",
    "Clear input, or Ctrl+C again to interrupt": "清除输入，再按一次 Ctrl+C 就中断",
    "Quit": "退出",
    "Clear the screen": "清屏",
    "Expand/collapse the most recent tool block": "展开 / 收起最近的工具块",
    "Send the running tool to background": "把运行中的工具移到后台",
    "Cancel the most recent backgrounded tool": "取消最近移到后台的工具",
    "Open slash-command hint bar (try /model, /help, /exit)": (
        "打开斜杠命令提示（试试 /model、/help、/exit）"
    ),
    "(completer) insert a file reference": "（自动补全）插入文件引用",
    "TUI shortcuts:": "TUI 快捷键：",
    "Open module manager": "打开模块管理",
    "Open model picker": "打开模型选择",
    "Open Drive panel": "打开 Drive 面板",
    "Interrupt, or close a modal": "中断，或关闭对话框",
    "Rich CLI model picker (opens on `/model` with no args):": (
        "Rich CLI 模型选择（输入不带参数的 `/model` 打开）："
    ),
    "Move through the models": "在模型列表中移动",
    "Switch the variation of the selected row": "切换所在行的变体选项",
    "Go to another group of variations": "换另一组变体",
    "Apply the selected model + variations": "应用选中的模型与变体",
    "Cancel": "取消",
    "TUI model picker (opens on `/model` with no args or F3):": (
        "TUI 模型选择（输入不带参数的 `/model` 或按 F3 打开）："
    ),
    # /memory
    "The memory is empty": "记忆是空的",
    "'{words}' still stands in '{name}'": "“{words}”还出现在“{name}”",
    "Deleted: {names}. /memory back <name> brings one back": "已删除：{names}。/memory back <名称> 可以找回",
    "Nothing is known of what '{name}' said before": "不知道“{name}”以前写了什么",
    "/memory back {name} [number] saves one of them again": "/memory back {name} [编号] 会重新存入其中一份",
    "There is no former project '{name}' here": "这里没有以前的项目“{name}”",
    "{name} had {n} kept notes, and its folder is gone. If it is this project "
    "under its former name: /memory from {name}": (
        "{name} 有 {n} 条长期笔记，但它的文件夹已经不在了。如果它就是这个项目以前的名字：/memory from {name}"
    ),
    "[{n} characters in all: /memory {name}]": "[共 {n} 个字符：/memory {name}]",
    "Not read, too large or no text: {files}": "没有读取（太大或不是文本）：{files}",
    "There is no note '{name}'": "没有“{name}”这条笔记",
    "What should '{name}' say?": "“{name}”要写什么？",
    "Not done: '{name}' says something else already:\n{text}": (
        "没有存入：“{name}”已经有别的内容：\n{text}"
    ),
    "Saved note '{name}'": "已保存笔记“{name}”",
    "Deleted note '{name}'": "已删除笔记“{name}”",
    "Saved team note '{name}'": "已保存团队笔记“{name}”",
    "Deleted team note '{name}'": "已删除团队笔记“{name}”",
    "Saved kept note '{name}'": "已保存长期笔记“{name}”",
    "Deleted kept note '{name}'": "已删除长期笔记“{name}”",
    "'{name}' is kept: later sessions have it too": "“{name}”会长期保留：以后的对话也能用",
    "'{name}' is only in this session now": "“{name}”现在只在这个对话里",
    "'{name}' is a team note: every creature of the graph has it": (
        "“{name}”已成为团队笔记：团队里的每只生物都有"
    ),
    "Deleted {n} note": "已删除 {n} 条笔记",
    "Deleted {n} notes": "已删除 {n} 条笔记",
    "{n} team note stays": "保留 {n} 条团队笔记",
    "{n} team notes stay": "保留 {n} 条团队笔记",
    "{n} kept note stays": "保留 {n} 条长期笔记",
    "{n} kept notes stay": "保留 {n} 条长期笔记",
    "team": "团队",
    "kept": "长期",
    "you": "你",
    "sub-agent {name}": "子代理 {name}",
    "someone who opened its file": "直接打开文件的人",
    "a program": "程序",
    # /model
    "Current model: {name}": "当前模型：{name}",
    "Available models:": "可用的模型：",
    "{count} more. To list all: {command}": "另有 {count} 个。全部列出：{command}",
    "No models with API keys configured.": "没有设置了 API 密钥的模型。",
    "Run: {command}": "请运行：{command}",
    "Switch: /model <provider>/<name>  (e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)": (
        "切换：/model <provider>/<name>（例如 /model codex/gpt-6.2-sol、/model openai/gpt-6.2-sol@reasoning=high）"
    ),
    "Switch Model": "切换模型",
    "There is no creature here whose model could be switched.": "这里没有可以切换模型的生物。",
    "Switched to: {name}": "已切换到：{name}",
    "Model switched to {name}": "模型已切换为 {name}",
    # /module, /plugin, /tool_options
    "Unknown subcommand: {name!r}. Try /module (list / show / enable / disable / toggle / set / edit / reset).": (
        "没有这个子命令：{name!r}。可用：/module (list / show / enable / disable / toggle / set / edit / reset)。"
    ),
    "Module not found: {name!r}": "找不到模块：{name!r}",
    "Ambiguous: {name!r} matches multiple types. Use one of: {types}": (
        "{name!r} 有好几种，请用其中一个：{types}"
    ),
    "No configurable modules.": "没有可配置的模块。",
    "Plugins": "插件",
    "Enabled": "已启用",
    "Disabled": "已停用",
    "Native tools": "供应商原生工具",
    "Edit: {commands}": "编辑：{commands}",
    "Turn a tool off / on: {commands}": "停用 / 启用工具：{commands}",
    "{n} opt": "{n} 个选项",
    "(priority {n})": "（优先级 {n}）",
    "part of {name}": "属于“{name}”",
    "from {origin}": "来自 {origin}",
    "No options that can be changed while running.": "没有运行时可改的选项。",
    "{name} has no options that can be changed while running.": "{name} 没有运行时可改的选项。",
    "Options:": "选项：",
    "options:": "选项：",
    "unavailable: {value} — {reason}": "不能使用：{value} — {reason}",
    "Plugin not found: {name}": "找不到插件：{name}",
    "Plugin '{name}' enabled.": "已启用插件“{name}”。",
    "Plugin '{name}' disabled.": "已停用插件“{name}”。",
    "Tool '{name}' turned on.": "已启用工具“{name}”。",
    "Tool '{name}' turned off, for its sub-agents too.": "已停用工具“{name}”，它的子代理也不能用。",
    "Sub-agents": "子代理",
    "MCP servers": "MCP 服务器",
    "MCP server '{name}' turned on for this creature.": "这只生物的 MCP 服务器“{name}”已打开。",
    "MCP server '{name}' turned off for this creature.": "这只生物的 MCP 服务器“{name}”已关闭。",
    "Sub-agent '{name}' turned on.": "已启用子代理“{name}”。",
    "Sub-agent '{name}' turned off.": "已停用子代理“{name}”。",
    "{name} is not available here.": "这里没有 {name} 可用。",
    "Reset all options on {name} to defaults.": "{name} 的选项已全部恢复默认。",
    "Cleared overrides on {name}.": "已清除 {name} 另外设置的选项。",
    "Unknown option {key!r} for {name}.": "{name} 没有 {key!r} 这个选项。",
    "(config baseline)": "（按配置文件）",
    "(default)": "（默认）",
    "No $EDITOR / $VISUAL set. Use /module set <name> <key> <value> for individual edits.": (
        "没有设置 $EDITOR / $VISUAL。可以用 /module set <name> <key> <value> 逐项修改。"
    ),
    "Edit cancelled (file unchanged).": "已取消编辑（文件没有变动）。",
    "Validation failed: {error}. (No changes applied.)": (
        "检查没有通过：{error}。（没有应用任何更改。）"
    ),
    "Saved {name} options. ({n} key active.)": "已保存 {name} 的选项。（{n} 项生效。）",
    "Saved {name} options. ({n} keys active.)": "已保存 {name} 的选项。（{n} 项生效。）",
    "No plugins loaded.": "没有加载插件。",
    "No description": "没有说明",
    "Select a plugin to toggle it, or use /plugin enable|disable <name>": (
        "选一个插件来切换，或用 /plugin enable|disable <name>"
    ),
    "Tip: /module covers plugins + provider-native tools in one place.": (
        "提示：/module 可以一起管理插件与供应商原生工具。"
    ),
    "This creature does not expose native_tool_options.": (
        "这只生物没有提供 native_tool_options。"
    ),
    "Tool {name!r} is not a registered provider-native tool on this creature.": (
        "{name!r} 不是这只生物的供应商原生工具。"
    ),
    "Reset {name} options.": "已重置 {name} 的选项。",
    "Cleared {name} options.": "已清除 {name} 的选项。",
    "Set {name}: {options}": "已设置 {name}：{options}",
    "Expected key=value, got {text!r}": "要写成 key=value，但写的是 {text!r}",
    "Missing key in {text!r}": "{text!r} 少了名称",
    "There is no list of tools here.": "这里没有工具列表。",
    "(defaults)": "（默认）",
    "No provider-native tools with editable options on this creature.": (
        "这只生物没有选项可改的供应商原生工具。"
    ),
    "Edit with: /tool_options <tool> key=value …  (or --reset)": (
        "修改：/tool_options <tool> key=value …（或 --reset）"
    ),
    "Edit: /tool_options {name} key=value …  (--reset to clear)": (
        "修改：/tool_options {name} key=value …（--reset 清除）"
    ),
    "Tool: {name}": "工具：{name}",
    "(no editable options)": "（没有可改的选项）",
    # /skill
    "This creature cannot use skills.": "这只生物不能使用技能。",
    "Unknown /skill subcommand: {name!r}. Use list / enable / disable / toggle / show.": (
        "/skill 没有这个子命令：{name!r}。可用：list / enable / disable / toggle / show。"
    ),
    "No procedural skills discovered.\nDrop a SKILL.md under .kt/skills/<name>/ or ~/.kohakuterrarium/skills/<name>/ to get started.": (
        "没有找到技能。\n把 SKILL.md 放到 .kt/skills/<name>/ 或 ~/.kohakuterrarium/skills/<name>/ 就能开始。"
    ),
    "(hidden)": "（隐藏）",
    "Toggle with /skill enable|disable|toggle <name>. Show body with /skill show <name>.": (
        "用 /skill enable|disable|toggle <name> 切换，用 /skill show <name> 看内容。"
    ),
    "Skills": "技能",
    "Unknown skill: {name}": "没有这个技能：{name}",
    "Skill '{name}' enabled.": "已启用技能“{name}”。",
    "Skill '{name}' disabled.": "已停用技能“{name}”。",
    "Origin": "来源",
    "Description": "说明",
    "Paths": "路径",
    "Allowed tools": "允许的工具",
    "(empty body)": "（没有内容）",
    # /spawn, /start, /stop, /triggers
    "/spawn requires a privileged focused creature": "/spawn 只能在特权生物上使用",
    "spawn failed: {error}": "无法创建：{error}",
    "Spawned {name}": "已创建 {name}",
    "{name} is already running": "{name} 已在运行",
    "start failed: {error}": "无法启动：{error}",
    "Started {name}": "已启动 {name}",
    "{name} is already stopped": "{name} 已经停止",
    "stop failed: {error}": "无法停止：{error}",
    "Stopped {name}": "已停止 {name}",
    "This creature cannot use triggers.": "这只生物不能使用触发器。",
    "No active triggers.": "没有生效中的触发器。",
    "Active triggers ({n}):": "生效中的触发器（{n}）：",
    "every day at {time}": "每天 {time}",
    "every hour at minute {n}": "每小时的第 {n} 分",
    "every second": "每秒",
    "every {n:g} seconds": "每 {n:g} 秒",
    "every minute": "每分钟",
    "every {n} minutes": "每 {n} 分钟",
    "every hour": "每小时",
    "every {n} hours": "每 {n} 小时",
    "{when}, only on {days}": "{when}，只在 {days}",
    "when a phone begins to charge": "手机开始充电时",
    "when a phone is unplugged": "手机拔掉充电线时",
    "when the tag “{name}” is touched": "手机碰一下“{name}”标签时",
    "when any tag is touched": "手机碰一下任意一张标签时",
    "when a phone arrives at “{name}”": "手机到了“{name}”时",
    "when a phone arrives at a place": "手机到了任意一个地点时",
    "when a phone leaves “{name}”": "手机离开“{name}”时",
    "when a phone leaves a place": "手机离开任意一个地点时",
    "when {what} happens": "发生 {what} 时",
    "{when}, between {start} and {end}": "{when}，只在 {start} 到 {end}",
    "next {when}": "下次 {when}",
    "A time that comes while it works is left out.": "它在工作时遇到的时间会略过。",
    "No timed check {which}; /triggers shows them": "没有定时提醒 {which}；/triggers 会列出来",
    "Removed: {what}": "已移除：{what}",
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | when charging: <text> | remove <number>": "/triggers every 30m <内容> | hourly 15 <内容> | daily 09:00 on mon,thu <内容> | when charging: <内容> | remove <编号>",
    "timer": "计时器",
    "schedule": "定时任务",
    "happening": "手机事件",
    "channel": "频道",
    "context change": "上下文变化",
    # /unsent
    "{n} message was not sent: {first}": "有 {n} 条消息未发送：{first}",
    "{n} messages were not sent: {first}, …": "有 {n} 条消息未发送：{first}、…",
    "(/unsent send sends, /unsent drop discards)": "（/unsent send 发送，/unsent drop 丢弃）",
    "Not sent:": "未发送：",
    "Every message was sent": "所有消息都已发送",
    "No unsent message {number}": "没有第 {number} 条未发送的消息",
    "Nothing left to do": "没有需要处理的了",
    "Sent: {text}": "已发送：{text}",
    "Dropped: {text}": "已丢弃：{text}",
    "Sent {messages}": "已发送 {messages}",
    "Dropped {messages}": "已丢弃 {messages}",
    # /repair-images
    "Replaced {n} missing historical image with a text note. Retry your message.": (
        "已将 {n} 张缺失的历史图片换成文字注记。请重新发送消息。"
    ),
    "Replaced {n} missing historical images with text notes. Retry your message.": (
        "已将 {n} 张缺失的历史图片换成文字注记。请重新发送消息。"
    ),
    "Replace {n} missing historical image with a text note?": (
        "要将 {n} 张缺失的历史图片换成文字注记吗？"
    ),
    "Replace {n} missing historical images with text notes?": (
        "要将 {n} 张缺失的历史图片换成文字注记吗？"
    ),
    "No repairable missing historical images. Current, unfinished, and unidentified turns remain protected.": (
        "没有可以修复的历史图片。正在进行、未完成或无法识别的那几轮不会改动。"
    ),
    "turn {turn}, message {message}, part {part}: {url}": (
        "第 {turn} 轮，消息 {message}，部分 {part}：{url}"
    ),
    "Only this branch's context will change; recorded events are preserved.": (
        "只会改变这个分支的上下文，已记录的事件会保留。"
    ),
    "Confirm with {command}": "用 {command} 确认",
    # /drives and /goal
    "Drive": "Drive",
    "Drives": "Drives",
    "Drive created": "Drive 已创建",
    "Drive woken": "Drive 已唤醒",
    "Drive paused": "Drive 已暂停",
    "Drive resumed": "Drive 已继续",
    "Drive cancelled": "Drive 已取消",
    "No drives in this graph.": "这个团队里没有 Drive。",
    "no such drive: {name}": "没有这个 Drive：{name}",
    "recorded progress on {name}": "已记录 {name} 的进度",
    "/drives needs a running terrarium; there is none here": (
        "/drives 需要运行中的生态瓶，这里没有"
    ),
    "/drives has no focused creature to act on": "/drives 没有可以操作的生物",
    "this change needs --revision N; run /drives show <id> to read it": (
        "这项更改需要 --revision N，用 /drives show <id> 查看"
    ),
    "--{name} must be an integer, got {value!r}": "--{name} 必须是整数，写的是 {value!r}",
    "--{name} must be valid JSON: {error}": "--{name} 必须是有效的 JSON：{error}",
    "--{name} must be a JSON object": "--{name} 必须是 JSON 对象",
    "registration unavailable: {error}": "这种 Drive 没有启用：{error}",
    "conflict: {error}; run /drives show <id> to refetch the revision": (
        "冲突：{error}；用 /drives show <id> 重新获取版本"
    ),
    "permission denied: {error}": "没有权限：{error}",
    "drive error: {error}": "Drive 出错：{error}",
    "title": "标题",
    "last change": "最近更改",
    "revision": "版本",
    "kind": "种类",
    "owner": "拥有者",
    "assignee": "交给",
    "scope": "范围",
    "availability": "可用性",
    "priority": "优先级",
    "objective": "目标",
    "autonomy": "自主程度",
    "completion": "完成方式",
    "Drive completed": "Drive 已完成",
    "Drive assigned to {name}": "Drive 已交给 {name}",
    "No live drives with a goal in this graph.": "这个团队里没有进行中、带目标的 Drive。",
    "No live drive with a goal for this creature.": "这只生物没有进行中、带目标的 Drive。",
    "list shows live drives with a goal in the graph; show <id> can display finished ones too; actions without an id select an eligible live drive on the focused creature; resume wakes a manual drive for its next turn, and resume <id> starts a cancelled one again": "list 列出团队中进行中、带目标的 Drive；show <id> 也能看已结束的；没给 id 时，会选当前这只生物身上适用的 Drive；resume 让手动的 Drive 再进行一轮，resume <id> 会重新开始已取消的 Drive",
    "/goal needs a running terrarium; there is none here": (
        "/goal 需要运行中的生态瓶，这里没有"
    ),
    "/goal has no focused creature to act on": "/goal 没有可以操作的生物",
    "only the user can use /goal": "只有用户能用 /goal",
    "note: {text}": "附注：{text}",
    "autonomy=manual: one turn now; /goal resume wakes the next": (
        "autonomy=manual：现在进行一轮，用 /goal resume 进行下一轮"
    ),
    "goes on by itself until it is reached; /goal pause holds it": (
        "会自己一直做到达成为止；用 /goal pause 暂停"
    ),
    "(+{n} more)": "（还有 {n} 个）",
    "{n} other live drive stays assigned here: {drives}; pause or cancel it with /goal pause|cancel <id>": "这里还有 {n} 个进行中的 Drive：{drives}；可用 /goal pause|cancel <id> 暂停或取消",
    "{n} other live drives stay assigned here: {drives}; pause or cancel them with /goal pause|cancel <id>": "这里还有 {n} 个进行中的 Drive：{drives}；可用 /goal pause|cancel <id> 暂停或取消",
    "drive {name} has no goal (kind={kind!r}); use /drives for it": "Drive {name} 没有目标（kind={kind!r}），请用 /drives",
    "cannot {action} drive {name}: status is {status}; eligible statuses: {allowed}": "不能对 Drive {name} 执行 {action}：状态是 {status}，可以执行的状态：{allowed}",
    "no drive eligible to {action} (statuses: {allowed}; give an id)": "没有可以 {action} 的 Drive（状态：{allowed}；请给出 id）",
    "completion rejected: {error}": "无法标为完成：{error}",
    "invalid goal: {error}": "目标无效：{error}",
    "drives with a goal are not enabled on this terrarium; enable them in Drive settings": "这个生态瓶没有启用带目标的 Drive，请到 Drive 设置里启用",
    "at the drive limit: {error}; pause or cancel a live drive (/goal list, then /goal pause|cancel <id>) before setting another": "Drive 数量已满：{error}；先暂停或取消一个（/goal list，再 /goal pause|cancel <id>）",
    "conflict: {error}; refresh and retry": "冲突：{error}；请刷新再试",
    "Started by {who}": "由{who}开始",
    "Resumed by {who}": "由{who}继续",
    "Started again by {who}": "由{who}重新开始",
    "Set to wait by {who}": "由{who}设为等待",
    "Blocked by {who}": "由{who}标为卡住",
    "Paused by {who}": "由{who}暂停",
    "Completed by {who}": "由{who}完成",
    "Marked as failed by {who}": "由{who}标为失败",
    "Cancelled by {who}": "由{who}取消",
    "Retired by {who}": "由{who}归档",
    "Paused: the user interrupted its turn": "已暂停：用户中断了这一轮",
    "the user": "用户",
    # /more, and the line of a turn that a money limit ended
    "Go on beyond the money limit that ended the turn": "超过让这一轮结束的花费上限，继续做下去",
    "The creature goes on.": "生物继续做下去。",
    "The money limit of {name} is reached. Allow more there.": "已达 {name} 的花费上限。请到那里允许更多。",
    "The money limit is not reached, so nothing was changed.": "还没到花费上限，所以什么都没有改。",
    "More is allowed. Ask again.": "上限已放宽，请再问一次。",
    "{command} goes on.": "{command} 可以继续。",
    "Stopped": "已停止",
    # /persistent and /computer
    "Persistent mode is off.": "持久模式已关闭。",
    "Persistent mode is on (for {time}).": "持久模式已开启（已 {time}）。",
    "Paused until your next message.": "暂停中，等你的下一条消息。",
    "{n} wake pending:": "{n} 次唤醒待执行：",
    "{n} wakes pending:": "{n} 次唤醒待执行：",
    "Next check in {time}.": "{time} 后再检查。",
    "Next check now.": "现在就检查。",
    "About to ask the agent whether the task is finished.": "即将询问生物：任务完成了吗？",
    "Nothing is scheduled.": "没有任何计划。",
    "in {time}": "{time} 后",
    "{time} overdue": "已过 {time}",
    "/computer [list] shows the desktops that are kept, /computer reset starts this creature's desktop over, /computer delete <id> removes one": (
        "/computer [list] 列出保留的桌面，/computer reset 让这只生物的桌面重新开始，/computer delete <id> 删除一个"
    ),
    (
        "This desktop is yours and is not started over; sign it out in "
        "Settings > Computer and browser."
    ): ("这个桌面是你的，不会重新开始；要结束它，请到设置的“电脑和浏览器”里注销。"),
    "The next use starts a new desktop.": "下次使用会开始新的桌面。",
    "No desktop is kept.": "没有保留的桌面。",
    "There is no desktop {name!r}.": "没有 {name!r} 这个桌面。",
    "{name} is deleted.": "已删除 {name}。",
    "size unknown": "大小未知",
    "session {id}": "对话 {id}",
    "There is no model yet": "还没有模型可用",
    "Model profile not found: {name}. Did you mean {names}?": (
        "没有叫“{name}”的模型。是不是 {names}？"
    ),
    "Model profile not found: {name}": "没有叫“{name}”的模型。",
    "The service of the model cannot be reached": "连不上模型服务",
    "Connect one with {command}, then send the message again. The conversation is kept.": (
        "先用 {command} 添加供应商，再把消息发一次。聊天记录还在。"
    ),
    # While a service has a request and has not begun to answer
    "The service of {service} has the request and has not begun to answer": (
        "{service} 已收到请求，还没开始回答"
    ),
    "The service of {service} is at work and has not begun to answer": (
        "{service} 正在处理，还没开始回答"
    ),
    "The model of {service} is thinking and has not begun to answer": (
        "{service} 的模型正在思考，还没开始回答"
    ),
    "The service of {service} did not answer and is asked again, try {n} of {of}": (
        "{service} 没有响应，正在重试（第 {n} 次，最多 {of} 次）"
    ),
    # While the service of a model does not answer
    "The service of {service} does not answer.": "{service} 没有响应。",
    "The service of {service} does not answer {who}.": "{who} 等不到 {service} 的响应。",
    "Trying again at {time} ({nth} of {of}).": "{time} 再试一次（第 {nth} 次，共 {of} 次）。",
    "Trying again at {time} (try {nth}).": "{time} 再试一次（第 {nth} 次）。",
    "The conversation could not be compacted; it is unchanged": "上下文没法压缩，内容没有变动",
    "The service answers again at {time}.": "服务会在 {time} 恢复。",
}
