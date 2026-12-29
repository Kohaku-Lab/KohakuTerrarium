"""The answers of the slash commands in Simplified Chinese."""

WORDS = {
    # The end of a session
    "Session saved. To resume:": "对话已保存。继续此对话：",
    'Session "{title}" saved. To resume:': "对话“{title}”已保存。继续此对话：",
    # Shared
    "{n} message": "{n} 条消息",
    "{n} messages": "{n} 条消息",
    "Usage: {line}": "用法：{line}",
    "Unknown command: /{name}": "未知命令：/{name}",
    "Your account is limited on this server and cannot run /{name}.": (
        "你的账号在这台服务器上权限受限，无法执行 /{name}。"
    ),
    "There is no creature here.": "当前没有可用的生物。",
    "no creature here": "当前没有可用的生物",
    "no focused creature": "未选中生物",
    "No creature selected": "未选中生物",
    "unknown creature: {name}": "找不到生物：{name}",
    "There is no creature here, or no saved session.": "当前没有生物，或尚未保存对话。",
    "Failed to parse arguments: {error}": "参数解析失败：{error}",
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
        "列出或切换某一轮的当前分支（由 regen / edit 产生）"
    ),
    "List channels the focused creature participates in": "列出当前生物参与的频道",
    "Clear conversation context (history preserved in session)": (
        "清空当前上下文（历史记录仍保存在对话中）"
    ),
    "Compact conversation context now": "立即压缩对话上下文",
    "Inspect + manage Drive records (list/show/create/pause/…)": (
        "查看与管理 Drive（list/show/create/pause/…）"
    ),
    "Edit a past user message and re-run from it": "编辑早先发送的消息并从该处重新运行",
    "List process environment variables (credential keys redacted). Optional substring filter: /env [<filter>]": (
        "列出进程环境变量（密钥等敏感值已隐去）。可按名称筛选：/env [<filter>]"
    ),
    "Exit the session": "退出对话",
    "Fork the current session into a new file": "将当前对话分支另存为新文件",
    "Show available commands": "显示可用命令",
    "List running jobs for the focused creature": "列出当前生物正在运行的任务",
    "Show or change the memory: [name] | set <name> <text> | share <name> | keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | from <project>": (
        "查看或修改记忆：[名称] | set <名称> <内容> | share <名称> | keep <名称> | here <名称> | delete <名称> | before <名称> | back <名称> [编号] | clear | from <项目>"
    ),
    "<name>": "<名称>",
    "<text>": "<内容>",
    "List, inspect, turn on/off, or edit module options at runtime (plugins + tools + provider-native tools). /module enable|disable|set|edit|reset <name> …": (
        "在运行时列出、查看、启停模块或修改选项（含插件、工具与供应商原生工具）：/module enable|disable|set|edit|reset <name> …"
    ),
    "List plugins or toggle enable/disable": "列出插件或切换启用/停用状态",
    "Regenerate the last assistant response with current settings": (
        "按当前设置重新生成上一条回复"
    ),
    "Inspect missing historical images and confirm their replacement": (
        "检查缺失的历史图片并确认替换为文字说明"
    ),
    "Open the interactive settings overlay (keys, providers, models, MCP)": (
        "打开交互式设置面板（密钥、供应商、模型、MCP）"
    ),
    "List / enable / disable / show procedural skills": "列出 / 启用 / 停用 / 查看技能",
    "Spawn a new creature from a recipe (privileged focus only)": (
        "按配方创建新生物（仅限当前选中特权生物）"
    ),
    "Start a stopped creature": "启动已停止的生物",
    "Show the status of the creature and its session": "查看生物与当前对话的状态",
    "Stop the focused (or named) creature": "停止当前选中（或指定名称）的生物",
    "Show the creature's current effective system prompt (read-only).": (
        "查看生物当前生效的系统提示词（只读）。"
    ),
    "View or override provider-native tool options for this session (e.g. /tool_options <tool> <option>=<value>)": (
        "查看或覆盖当前对话的供应商原生工具选项（如 /tool_options <tool> <option>=<value>）"
    ),
    "Show what wakes the creature, or tell it something at set times: every 30m <text> | hourly 15 <text> | daily 09:00 <text> | when charging: <text> | remove <number>": (
        "查看生物的唤醒条件，或设置定时提醒：every 30m <内容> | hourly 15 <内容> | daily 09:00 <内容> | when charging: <内容> | remove <编号>"
    ),
    "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]": (
        "管理未发送的消息：列出、send [NUMBER] 发送或 drop [NUMBER] 丢弃"
    ),
    "Show or switch the creature's working directory: /workspace [<path>]": (
        "查看或切换生物的工作目录：/workspace [<path>]"
    ),
    "Manage drives with a goal (set/show/list/pause/…)": "管理带目标的 Drive（set/show/list/pause/…）",
    "Desktops of the creatures: list, reset, delete <id>": (
        "管理生物使用的桌面：list、reset、delete <id>"
    ),
    "Persistent mode: keep working until the task is done (on/off/status)": (
        "持久模式：持续自主推进直至任务完成（on/off/status）"
    ),
    # /branch, /regen, /edit, /fork
    "No branches recorded yet.": "还没有任何分支记录。",
    "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}": (
        "第 {turn} 轮 编辑 {n}/{count}：分支 {branches} — {preview!r}"
    ),
    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})": (
        "第 {turn} 轮 重新生成 1..{count}：分支 {branches}（最新：{latest}）"
    ),
    "No multi-branch turns yet — every turn has a single live response.": (
        "暂无多分支轮次——目前每一轮都只有一条回复。"
    ),
    "Turns with alternatives:": "存在多个分支的轮次：",
    "Use '/branch <turn> <branch_id>' to switch.": (
        "使用 /branch <turn> <branch_id> 切换分支。"
    ),
    "Switched every turn back to its latest branch ({messages}).": (
        "已将所有轮次切回最新分支（{messages}）。"
    ),
    "turn_index and branch_id must be integers.": "turn_index 和 branch_id 必须是整数。",
    "Turn {turn} has no recorded events.": "第 {turn} 轮没有任何事件记录。",
    "Turn {turn} has no branch {branch}. Available: {branches}": (
        "第 {turn} 轮没有分支 {branch}。可选分支：{branches}"
    ),
    "Switched turn {turn} → branch {branch} ({messages} live).": (
        "第 {turn} 轮已切至 → 分支 {branch}（当前生效 {messages}）。"
    ),
    "Regenerating last response...": "正在重新生成上一条回复…",
    "Index {index} out of range (conversation has {messages})": (
        "编号 {index} 超出范围（当前共有 {messages}）"
    ),
    "Edited message {index} and re-running...": "已修改消息 {index}，正在重新运行…",
    "No events to fork from.": "没有可供分支的记录。",
    "Fork failed: {error}": "创建分支失败：{error}",
    "Forked at event {event} → {path}\nResume with: kt resume {path}": (
        "已在事件 {event} 处分支 → {path}\n继续该分支：kt resume {path}"
    ),
    "Not in the fork: {names}. It says why.": (
        "未带入新分支：{names}（新对话内附有说明）。"
    ),
    # /btw, /channels, /jobs
    "Ask something beside the conversation; --continue QUESTION, --more, --open and --stop go on with the newest one": (
        "在不打断主对话的情况下顺便问个问题；--continue 问题、--more、--open、--stop 默认作用于最新一条"
    ),
    '"{title}" is asked beside the conversation. /btw --open shows it.': (
        "已在旁支提问“{title}”，可用 /btw --open 查看。"
    ),
    '"{title}" goes on beside the conversation.': "“{title}”正在旁支继续运行。",
    "Asked here, the newest first; every command also takes one of the IDs:": (
        "当前对话下的“顺便问”记录（最新在前，各子命令均可指定编号）："
    ),
    "Nothing was asked with /btw here yet": "当前对话还没有用 /btw 提过问题",
    "{command} allows more and takes the question up again.": (
        "{command} 可放宽额度并继续回答这个问题。"
    ),
    "Context forks and /btw are disabled (fork_enabled: false)": (
        "上下文分支与 /btw 已停用（fork_enabled: false）"
    ),
    "The fork sub-agent is unavailable": "fork 子代理不可用",
    "Not a /btw conversation": "该编号不是 /btw 提问",
    "Side conversation not found for this creature": "这只生物没有这条“顺便问”记录",
    "Side conversation has no saved context": "这条“顺便问”没有保存上下文",
    "Side conversation is still running; wait or stop it before following up": (
        "“顺便问”仍在运行，请等它答完或先停止后再追问"
    ),
    "Side conversation stopped": "“顺便问”已停止",
    "Side conversation is not running": "“顺便问”未在运行",
    "A follow-up question is required": "请输入要追问的内容",
    "{name}: no channels (single-creature setup?)": "{name}：未加入任何频道（单生物模式？）",
    "Channels for {name}:": "{name} 参与的频道：",
    "listen: {channels}": "收听：{channels}",
    "send:   {channels}": "发言：{channels}",
    "No jobs (executor unavailable)": "无任务（任务执行器不可用）",
    "could not read jobs: {error}": "读取任务列表失败：{error}",
    "No running jobs": "当前没有运行中的任务",
    "Running jobs:": "运行中的任务：",
    # /clear, /compact, /status
    "Clear {messages}?": "要清除 {messages}吗？",
    "Clear {messages} from conversation context?\nChat history will be preserved in the session log.": (
        "要从上下文中清除 {messages}吗？\n历史聊天记录仍会保留在对话文件中。"
    ),
    "Conversation cleared ({messages} removed from context).": (
        "上下文已清除（已移除 {messages}）。"
    ),
    "Context cleared": "上下文已清除",
    "Compaction not configured.": "未配置上下文压缩。",
    "Compaction already in progress.": "上下文压缩已在运行中。",
    "Compaction already in progress": "上下文压缩已在运行中",
    "Cannot compact: this creature has no controller.": (
        "无法压缩：这只生物没有控制器。"
    ),
    "Compaction unavailable": "无法执行压缩",
    "Nothing to compact yet — the conversation is too short.": "还没有可压缩的内容——对话还很短。",
    "Nothing to compact": "暂无可压缩的内容",
    "Compaction ignored because another compact job is running.": (
        "已有压缩任务正在运行，本次已跳过。"
    ),
    "Compaction already running": "压缩已在运行中",
    "Compaction was not triggered.": "未触发压缩。",
    "Compaction not triggered": "未触发压缩",
    "Compaction triggered.": "已开始压缩。",
    "Context compaction started": "已开始压缩上下文",
    "Agent Status": "生物状态",
    "Agent": "生物",
    "Model": "模型",
    "Messages": "消息数",
    "Tools": "工具",
    "Running jobs": "运行中的任务",
    "Compacting": "正在压缩",
    # /env, /exit, /workspace, /settings, /system_prompt
    "No matching variables.": "没有匹配的环境变量。",
    "No environment variables visible.": "没有可见的环境变量。",
    "Environment ({n} vars):": "环境变量（共 {n} 项）：",
    "There is no terminal to leave here. The session runs on the server and goes on when you close this page; stop it from the session list.": (
        "当前不在终端里，无需退出。对话运行在服务端，关闭页面后仍会继续；如需停止，请在对话列表中操作。"
    ),
    "Exiting session.": "正在退出对话。",
    "Are you sure you want to exit this session?": "确定要退出当前对话吗？",
    "The working folder of this creature cannot be switched.": "这只生物不支持切换工作目录。",
    "Working directory → {path}": "工作目录 → {path}",
    "The settings overlay needs a terminal. Here, open the Settings page of the app.": (
        "交互式设置面板仅限终端使用；当前界面请直接打开应用的“设置”页。"
    ),
    "Settings overlay is only available in the Rich CLI.\nUse `kt config` from the shell for the same changes, or\nedit {files} directly.": (
        "设置面板仅在 Rich CLI 中可用。\n你可以在命令行运行 `kt config` 完成同样的配置，或\n直接编辑 {files}。"
    ),
    "Settings overlay unavailable in this frontend": "当前界面不支持打开设置面板",
    "This creature does not expose get_system_prompt.": (
        "这只生物未提供系统提示词查看接口（get_system_prompt）。"
    ),
    "Failed to read system prompt: {error}": "读取系统提示词失败：{error}",
    "(system prompt is empty)": "（系统提示词为空）",
    "The model was told about these parts along with its messages. They become part of the system prompt with the next compaction: {parts}": (
        "以下变动目前已随消息告知模型，将在下次压缩上下文时并入系统提示词：{parts}"
    ),
    # /help
    "Available commands:": "可用命令：",
    "Commands": "命令",
    "(aliases: {names})": "（别名：{names}）",
    "Keyboard shortcuts:": "键盘快捷键：",
    "Submit message": "发送消息",
    "Insert newline": "换行",
    "Go on in a new line": "换行继续输入",
    "Move in the input (at its start or end: through the history)": "移动光标（在首尾处可翻阅历史输入）",
    "Force prev / next in history": "强制切换上一条 / 下一条历史输入",
    "Reverse-incremental history search": "反向增量搜索历史输入",
    "Start / end of line": "跳至行首 / 行尾",
    "Delete previous word": "删除前一个词",
    "Cut to end / start of line": "剪切至行尾 / 行首",
    "Paste what was cut last": "粘贴上次剪切的内容",
    "Interrupt the running creature": "中断正在运行的生物",
    "Clear input, or Ctrl+C again to interrupt": "清空输入；再按一次 Ctrl+C 中断运行",
    "Quit": "退出",
    "Clear the screen": "清屏",
    "Expand/collapse the most recent tool block": "展开 / 收起最近一个工具调用块",
    "Send the running tool to background": "将正在运行的工具转入后台",
    "Cancel the most recent backgrounded tool": "取消最近转入后台的工具",
    "Open slash-command hint bar (try /model, /help, /exit)": (
        "呼出斜杠命令提示栏（试试 /model、/help、/exit）"
    ),
    "(completer) insert a file reference": "（自动补全）插入文件引用",
    "TUI shortcuts:": "TUI 快捷键：",
    "Open module manager": "打开模块管理",
    "Open model picker": "打开模型选择器",
    "Open Drive panel": "打开 Drive 面板",
    "Interrupt, or close a modal": "中断运行，或关闭弹窗",
    "Rich CLI model picker (opens on `/model` with no args):": (
        "Rich CLI 模型选择器（直接输入 `/model` 打开）："
    ),
    "Move through the models": "上下选择模型",
    "Switch the variation of the selected row": "切换所选那一行的变体参数",
    "Go to another group of variations": "切换另一组变体参数",
    "Apply the selected model + variations": "应用所选模型与参数",
    "Cancel": "取消",
    "TUI model picker (opens on `/model` with no args or F3):": (
        "TUI 模型选择器（输入 `/model` 或按 F3 打开）："
    ),
    # /memory
    "The memory is empty": "当前没有记忆笔记",
    "'{words}' still stands in '{name}'": "“{words}”仍保留在“{name}”中",
    "Deleted: {names}. /memory back <name> brings one back": "已删除：{names}。可用 /memory back <名称> 恢复",
    "Nothing is known of what '{name}' said before": "没有“{name}”的历史版本记录",
    "/memory back {name} [number] saves one of them again": "用 /memory back {name} [编号] 可恢复其中一版",
    "There is no former project '{name}' here": "找不到旧项目“{name}”",
    "{name} had {n} kept notes, and its folder is gone. If it is this project "
    "under its former name: /memory from {name}": (
        "{name} 留有 {n} 条长期笔记，但原文件夹已不存在。如果它就是当前项目改名前的旧目录，可运行：/memory from {name}"
    ),
    "[{n} characters in all: /memory {name}]": "[共 {n} 个字符：/memory {name}]",
    "Not read, too large or no text: {files}": "未读取（文件过大或非文本）：{files}",
    "There is no note '{name}'": "没有名为“{name}”的笔记",
    "What should '{name}' say?": "“{name}”要写入什么内容？",
    "Not done: '{name}' says something else already:\n{text}": (
        "未写入：“{name}”已有其他内容：\n{text}"
    ),
    "Saved note '{name}'": "已保存笔记“{name}”",
    "Deleted note '{name}'": "已删除笔记“{name}”",
    "Saved team note '{name}'": "已保存团队笔记“{name}”",
    "Deleted team note '{name}'": "已删除团队笔记“{name}”",
    "Saved kept note '{name}'": "已保存长期笔记“{name}”",
    "Deleted kept note '{name}'": "已删除长期笔记“{name}”",
    "'{name}' is kept: later sessions have it too": "“{name}”已设为长期保留，后续新对话也能读取",
    "'{name}' is only in this session now": "“{name}”现在仅在当前对话内有效",
    "'{name}' is a team note: every creature of the graph has it": (
        "“{name}”已设为团队共享，团队内所有生物都能读取"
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
    "someone who opened its file": "直接编辑文件的人",
    "a program": "程序",
    # /model
    "Current model: {name}": "当前模型：{name}",
    "Available models:": "可用模型：",
    "{count} more. To list all: {command}": "另有 {count} 个模型。查看全部：{command}",
    "No models with API keys configured.": "尚未配置任何带可用密钥的模型。",
    "Run: {command}": "请运行：{command}",
    "Switch: /model <provider>/<name>  (e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)": (
        "切换方式：/model <provider>/<name>（如 /model codex/gpt-6.2-sol、/model openai/gpt-6.2-sol@reasoning=high）"
    ),
    "Switch Model": "切换模型",
    "There is no creature here whose model could be switched.": "当前没有可切换模型的生物。",
    "Switched to: {name}": "已切换至：{name}",
    "Model switched to {name}": "模型已切换为 {name}",
    # /module, /plugin, /tool_options
    "Unknown subcommand: {name!r}. Try /module (list / show / enable / disable / toggle / set / edit / reset).": (
        "未知子命令：{name!r}。用法：/module (list / show / enable / disable / toggle / set / edit / reset)。"
    ),
    "Module not found: {name!r}": "找不到模块：{name!r}",
    "Ambiguous: {name!r} matches multiple types. Use one of: {types}": (
        "{name!r} 同时匹配多种模块类型，请明确指定：{types}"
    ),
    "No configurable modules.": "没有可配置的模块。",
    "Plugins": "插件",
    "Enabled": "已启用",
    "Disabled": "已停用",
    "Native tools": "供应商原生工具",
    "Edit: {commands}": "编辑：{commands}",
    "Turn a tool off / on: {commands}": "启停工具：{commands}",
    "{n} opt": "{n} 项配置",
    "(priority {n})": "（优先级 {n}）",
    "part of {name}": "隶属“{name}”",
    "from {origin}": "来自 {origin}",
    "No options that can be changed while running.": "没有支持运行时修改的选项。",
    "{name} has no options that can be changed while running.": "{name} 没有支持运行时修改的选项。",
    "Options:": "选项：",
    "options:": "选项：",
    "unavailable: {value} — {reason}": "不可用：{value} — {reason}",
    "Plugin not found: {name}": "找不到插件：{name}",
    "Plugin '{name}' enabled.": "已启用插件“{name}”。",
    "Plugin '{name}' disabled.": "已停用插件“{name}”。",
    "Tool '{name}' turned on.": "已启用工具“{name}”。",
    "Tool '{name}' turned off, for its sub-agents too.": "已关闭工具“{name}”（对它的子代理也一并关闭）。",
    "Sub-agents": "子代理",
    "MCP servers": "MCP 服务器",
    "MCP server '{name}' turned on for this creature.": "已为这只生物开启 MCP 服务器“{name}”。",
    "MCP server '{name}' turned off for this creature.": "已为这只生物关闭 MCP 服务器“{name}”。",
    "Sub-agent '{name}' turned on.": "已启用子代理“{name}”。",
    "Sub-agent '{name}' turned off.": "已停用子代理“{name}”。",
    "{name} is not available here.": "{name} 在此处不可用。",
    "Reset all options on {name} to defaults.": "已将 {name} 的所有选项恢复为默认值。",
    "Cleared overrides on {name}.": "已清除 {name} 的覆盖设置。",
    "Unknown option {key!r} for {name}.": "{name} 没有 {key!r} 选项。",
    "(config baseline)": "（配置文件基准值）",
    "(default)": "（默认）",
    "No $EDITOR / $VISUAL set. Use /module set <name> <key> <value> for individual edits.": (
        "未设置 $EDITOR / $VISUAL 环境变量。请使用 /module set <name> <key> <value> 逐项修改。"
    ),
    "Edit cancelled (file unchanged).": "已取消编辑（文件未改动）。",
    "Validation failed: {error}. (No changes applied.)": (
        "校验未通过：{error}。（未应用任何更改。）"
    ),
    "Saved {name} options. ({n} key active.)": "已保存 {name} 的选项（{n} 项生效）。",
    "Saved {name} options. ({n} keys active.)": "已保存 {name} 的选项（{n} 项生效）。",
    "No plugins loaded.": "未加载任何插件。",
    "No description": "暂无说明",
    "Select a plugin to toggle it, or use /plugin enable|disable <name>": (
        "选择要切换的插件，或运行 /plugin enable|disable <name>"
    ),
    "Tip: /module covers plugins + provider-native tools in one place.": (
        "提示：使用 /module 可统一管理插件、工具与供应商原生工具。"
    ),
    "This creature does not expose native_tool_options.": (
        "这只生物不支持供应商原生工具选项（native_tool_options）。"
    ),
    "Tool {name!r} is not a registered provider-native tool on this creature.": (
        "{name!r} 不是这只生物已注册的供应商原生工具。"
    ),
    "Reset {name} options.": "已重置 {name} 的选项。",
    "Cleared {name} options.": "已清除 {name} 的选项。",
    "Set {name}: {options}": "已设置 {name}：{options}",
    "Expected key=value, got {text!r}": "格式应为 key=value，实际输入为 {text!r}",
    "Missing key in {text!r}": "{text!r} 缺少键名",
    "There is no list of tools here.": "当前没有工具列表。",
    "(defaults)": "（默认）",
    "No provider-native tools with editable options on this creature.": (
        "这只生物没有带可改选项的供应商原生工具。"
    ),
    "Edit with: /tool_options <tool> key=value …  (or --reset)": (
        "修改用法：/tool_options <tool> key=value …（或加 --reset 重置）"
    ),
    "Edit: /tool_options {name} key=value …  (--reset to clear)": (
        "修改用法：/tool_options {name} key=value …（--reset 清除）"
    ),
    "Tool: {name}": "工具：{name}",
    "(no editable options)": "（无可修改选项）",
    # /skill
    "This creature cannot use skills.": "这只生物不支持使用技能。",
    "Unknown /skill subcommand: {name!r}. Use list / enable / disable / toggle / show.": (
        "未知 /skill 子命令：{name!r}。可用：list / enable / disable / toggle / show。"
    ),
    "No procedural skills discovered.\nDrop a SKILL.md under .kt/skills/<name>/ or ~/.kohakuterrarium/skills/<name>/ to get started.": (
        "未发现任何技能。\n将 SKILL.md 放入 .kt/skills/<name>/ 或 ~/.kohakuterrarium/skills/<name>/ 即可添加。"
    ),
    "(hidden)": "（已隐藏）",
    "Toggle with /skill enable|disable|toggle <name>. Show body with /skill show <name>.": (
        "用 /skill enable|disable|toggle <name> 切换启停，用 /skill show <name> 查看正文。"
    ),
    "Skills": "技能",
    "Unknown skill: {name}": "找不到技能：{name}",
    "Skill '{name}' enabled.": "已启用技能“{name}”。",
    "Skill '{name}' disabled.": "已停用技能“{name}”。",
    "Origin": "来源",
    "Description": "说明",
    "Paths": "路径",
    "Allowed tools": "允许调用的工具",
    "(empty body)": "（内容为空）",
    # /spawn, /start, /stop, /triggers
    "/spawn requires a privileged focused creature": "/spawn 仅限当前选中特权生物时使用",
    "spawn failed: {error}": "创建失败：{error}",
    "Spawned {name}": "已创建 {name}",
    "{name} is already running": "{name} 已在运行中",
    "start failed: {error}": "启动失败：{error}",
    "Started {name}": "已启动 {name}",
    "{name} is already stopped": "{name} 已经停止了",
    "stop failed: {error}": "停止失败：{error}",
    "Stopped {name}": "已停止 {name}",
    "This creature cannot use triggers.": "这只生物不支持触发器。",
    "No active triggers.": "当前没有启用中的触发器。",
    "Active triggers ({n}):": "启用中的触发器（{n}）：",
    "every day at {time}": "每天 {time}",
    "every hour at minute {n}": "每小时第 {n} 分",
    "every second": "每秒",
    "every {n:g} seconds": "每 {n:g} 秒",
    "every minute": "每分钟",
    "every {n} minutes": "每 {n} 分钟",
    "every hour": "每小时",
    "every {n} hours": "每 {n} 小时",
    "{when}, only on {days}": "{when}（仅限 {days}）",
    "when a phone begins to charge": "手机开始充电时",
    "when a phone is unplugged": "手机拔下充电器时",
    "when the tag “{name}” is touched": "手机触碰“{name}”标签时",
    "when any tag is touched": "手机触碰任意标签时",
    "when a phone arrives at “{name}”": "手机到达“{name}”时",
    "when a phone arrives at a place": "手机到达任意地点时",
    "when a phone leaves “{name}”": "手机离开“{name}”时",
    "when a phone leaves a place": "手机离开任意地点时",
    "when {what} happens": "发生 {what} 时",
    "{when}, between {start} and {end}": "{when}（{start} 至 {end} 之间）",
    "next {when}": "下次 {when}",
    "A time that comes while it works is left out.": "若到点时生物正在工作，当次触发会跳过。",
    "No timed check {which}; /triggers shows them": "找不到定时项 {which}；可用 /triggers 查看列表",
    "Removed: {what}": "已移除：{what}",
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | when charging: <text> | remove <number>": (
        "/triggers every 30m <内容> | hourly 15 <内容> | daily 09:00 on mon,thu <内容> | when charging: <内容> | remove <编号>"
    ),
    "timer": "计时器",
    "schedule": "定时任务",
    "happening": "手机事件",
    "channel": "频道",
    "context change": "上下文变化",
    # /unsent
    "{n} message was not sent: {first}": "有 {n} 条消息未发送：{first}",
    "{n} messages were not sent: {first}, …": "有 {n} 条消息未发送：{first}、…",
    "(/unsent send sends, /unsent drop discards)": "（/unsent send 重新发送，/unsent drop 丢弃）",
    "Not sent:": "未发送：",
    "Every message was sent": "所有消息均已发送",
    "No unsent message {number}": "没有第 {number} 条未发送消息",
    "Nothing left to do": "没有待处理的消息",
    "Sent: {text}": "已发送：{text}",
    "Dropped: {text}": "已丢弃：{text}",
    "Sent {messages}": "已发送 {messages}",
    "Dropped {messages}": "已丢弃 {messages}",
    # /repair-images
    "Replaced {n} missing historical image with a text note. Retry your message.": (
        "已将 {n} 张缺失的历史图片替换为文字说明。请重新发送消息。"
    ),
    "Replaced {n} missing historical images with text notes. Retry your message.": (
        "已将 {n} 张缺失的历史图片替换为文字说明。请重新发送消息。"
    ),
    "Replace {n} missing historical image with a text note?": (
        "要将 {n} 张缺失的历史图片替换为文字说明吗？"
    ),
    "Replace {n} missing historical images with text notes?": (
        "要将 {n} 张缺失的历史图片替换为文字说明吗？"
    ),
    "No repairable missing historical images. Current, unfinished, and unidentified turns remain protected.": (
        "没有可替换的缺失历史图片。当前轮、未完成轮及无法识别的轮次均受保护，不会被修改。"
    ),
    "turn {turn}, message {message}, part {part}: {url}": (
        "第 {turn} 轮，消息 {message}，片段 {part}：{url}"
    ),
    "Only this branch's context will change; recorded events are preserved.": (
        "仅修改当前分支的上下文，原始事件记录完好保留。"
    ),
    "Confirm with {command}": "运行 {command} 确认执行",
    # /drives and /goal
    "Drive": "Drive",
    "Drives": "Drives",
    "Drive created": "Drive 已创建",
    "Drive woken": "Drive 已唤醒",
    "Drive paused": "Drive 已暂停",
    "Drive resumed": "Drive 已继续",
    "Drive cancelled": "Drive 已取消",
    "No drives in this graph.": "当前团队中没有 Drive。",
    "no such drive: {name}": "找不到 Drive：{name}",
    "recorded progress on {name}": "已记录 {name} 的进展",
    "/drives needs a running terrarium; there is none here": (
        "/drives 需要运行中的生态瓶，当前环境没有"
    ),
    "/drives has no focused creature to act on": "/drives 没有可操作的当前生物",
    "this change needs --revision N; run /drives show <id> to read it": (
        "此更改需要指定 --revision N；请先运行 /drives show <id> 查看修订号"
    ),
    "--{name} must be an integer, got {value!r}": "--{name} 必须是整数，实际输入为 {value!r}",
    "--{name} must be valid JSON: {error}": "--{name} 必须是合法的 JSON：{error}",
    "--{name} must be a JSON object": "--{name} 必须是 JSON 对象",
    "registration unavailable: {error}": "该 Drive 类型未启用：{error}",
    "conflict: {error}; run /drives show <id> to refetch the revision": (
        "版本冲突：{error}；请运行 /drives show <id> 获取最新修订号"
    ),
    "permission denied: {error}": "权限不足：{error}",
    "drive error: {error}": "Drive 错误：{error}",
    "title": "标题",
    "last change": "最近变更",
    "revision": "修订号",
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
    "Drive assigned to {name}": "Drive 已指派给 {name}",
    "No live drives with a goal in this graph.": "当前团队中没有进行中的目标型 Drive。",
    "No live drive with a goal for this creature.": "这只生物当前没有进行中的目标型 Drive。",
    "list shows live drives with a goal in the graph; show <id> can display finished ones too; actions without an id select an eligible live drive on the focused creature; resume wakes a manual drive for its next turn, and resume <id> starts a cancelled one again": (
        "list 列出团队内进行中的目标型 Drive；show <id> 也可查看已结束的记录；不填 id 时自动作用于当前生物身上符合条件的 Drive；resume 可唤醒手动模式 Drive 执行下一轮，resume <id> 还可重新启动已取消的 Drive"
    ),
    "/goal needs a running terrarium; there is none here": (
        "/goal 需要运行中的生态瓶，当前环境没有"
    ),
    "/goal has no focused creature to act on": "/goal 没有可操作的当前生物",
    "only the user can use /goal": "只有用户本人可执行 /goal",
    "note: {text}": "备注：{text}",
    "autonomy=manual: one turn now; /goal resume wakes the next": (
        "autonomy=manual：本次只运行一轮，后续用 /goal resume 唤醒下一轮"
    ),
    "goes on by itself until it is reached; /goal pause holds it": (
        "会自动持续推进直至达成目标；可用 /goal pause 随时暂停"
    ),
    "(+{n} more)": "（另有 {n} 个）",
    "{n} other live drive stays assigned here: {drives}; pause or cancel it with /goal pause|cancel <id>": (
        "当前生物身上还挂着 {n} 个进行中的 Drive：{drives}；可用 /goal pause|cancel <id> 暂停或取消"
    ),
    "{n} other live drives stay assigned here: {drives}; pause or cancel them with /goal pause|cancel <id>": (
        "当前生物身上还挂着 {n} 个进行中的 Drive：{drives}；可用 /goal pause|cancel <id> 暂停或取消"
    ),
    "drive {name} has no goal (kind={kind!r}); use /drives for it": (
        "Drive {name} 不属于目标类型（kind={kind!r}），请改用 /drives 管理"
    ),
    "cannot {action} drive {name}: status is {status}; eligible statuses: {allowed}": (
        "无法对 Drive {name} 执行 {action}：当前状态为 {status}，允许的状态：{allowed}"
    ),
    "no drive eligible to {action} (statuses: {allowed}; give an id)": (
        "没有符合 {action} 条件的 Drive（要求状态：{allowed}；请指定具体 id）"
    ),
    "completion rejected: {error}": "完成申请未通过：{error}",
    "invalid goal: {error}": "目标设置无效：{error}",
    "drives with a goal are not enabled on this terrarium; enable them in Drive settings": (
        "当前生态瓶未启用目标型 Drive，请先在 Drive 设置中开启"
    ),
    "at the drive limit: {error}; pause or cancel a live drive (/goal list, then /goal pause|cancel <id>) before setting another": (
        "进行中的 Drive 数量已达上限：{error}；请先暂停或取消一个（/goal list 查看，再运行 /goal pause|cancel <id>）"
    ),
    "conflict: {error}; refresh and retry": "版本冲突：{error}；请刷新后重试",
    "Started by {who}": "由{who}启动",
    "Resumed by {who}": "由{who}继续",
    "Started again by {who}": "由{who}重新开始",
    "Set to wait by {who}": "由{who}设为等待",
    "Blocked by {who}": "由{who}标为卡住",
    "Paused by {who}": "由{who}暂停",
    "Completed by {who}": "由{who}完成",
    "Marked as failed by {who}": "由{who}标为失败",
    "Cancelled by {who}": "由{who}取消",
    "Retired by {who}": "由{who}归档",
    "Paused: the user interrupted its turn": "已暂停：用户中断了当前轮次",
    "the user": "用户",
    # /more, and the line of a turn that a money limit ended
    "Go on beyond the money limit that ended the turn": "放宽触发本轮停止的花费上限并继续运行",
    "The creature goes on.": "生物继续运行。",
    "The money limit of {name} is reached. Allow more there.": "已达 {name} 的花费上限，请到那边放宽额度。",
    "The money limit is not reached, so nothing was changed.": "尚未达到花费上限，没有做任何改动。",
    "More is allowed. Ask again.": "额度已放宽，请重新发送刚才的请求。",
    "{command} goes on.": "运行 {command} 即可继续。",
    "Stopped": "已停止",
    # /persistent and /computer
    "Persistent mode is off.": "持久模式已关闭。",
    "Persistent mode is on (for {time}).": "持久模式已开启（已运行 {time}）。",
    "Paused until your next message.": "已暂停，等待你的下一条消息。",
    "{n} wake pending:": "{n} 次唤醒待执行：",
    "{n} wakes pending:": "{n} 次唤醒待执行：",
    "Next check in {time}.": "{time} 后再次检查。",
    "Next check now.": "即将检查。",
    "About to ask the agent whether the task is finished.": "即将询问生物任务是否已完成。",
    "Nothing is scheduled.": "当前没有待执行的唤醒计划。",
    "in {time}": "{time} 后",
    "{time} overdue": "已超时 {time}",
    "/computer [list] shows the desktops that are kept, /computer reset starts this creature's desktop over, /computer delete <id> removes one": (
        "/computer [list] 列出保留的桌面环境，/computer reset 重置当前生物的桌面，/computer delete <id> 删除指定桌面"
    ),
    (
        "This desktop is yours and is not started over; sign it out in "
        "Settings > Computer and browser."
    ): ("这是你自己的桌面环境，不会重置；如需退出，请前往“设置 > 电脑和浏览器”注销。"),
    "The next use starts a new desktop.": "下次使用时将启动全新的桌面环境。",
    "No desktop is kept.": "当前没有保留的桌面环境。",
    "There is no desktop {name!r}.": "找不到桌面环境 {name!r}。",
    "{name} is deleted.": "已删除 {name}。",
    "size unknown": "大小未知",
    "session {id}": "对话 {id}",
    "There is no model yet": "还没有可用的模型",
    "Model profile not found: {name}. Did you mean {names}?": (
        "找不到模型配置“{name}”。你是不是想找 {names}？"
    ),
    "Model profile not found: {name}": "找不到模型配置“{name}”。",
    "The service of the model cannot be reached": "无法连接模型服务",
    "Connect one with {command}, then send the message again. The conversation is kept.": (
        "请先运行 {command} 配置模型供应商，再重新发送消息。当前聊天记录不会丢失。"
    ),
    # While a service has a request and has not begun to answer
    "The service of {service} has the request and has not begun to answer": (
        "{service} 已收到请求，尚未开始返回内容"
    ),
    "The service of {service} is at work and has not begun to answer": (
        "{service} 正在处理中，尚未开始返回内容"
    ),
    "The model of {service} is thinking and has not begun to answer": (
        "{service} 的模型正在思考，尚未开始输出回答"
    ),
    "The service of {service} did not answer and is asked again, try {n} of {of}": (
        "{service} 无响应，正在重试（第 {n}/{of} 次）"
    ),
    # While the service of a model does not answer
    "The service of {service} does not answer.": "{service} 无响应。",
    "The service of {service} does not answer {who}.": "{service} 未响应 {who} 的请求。",
    "Trying again at {time} ({nth} of {of}).": "将于 {time} 重试（第 {nth}/{of} 次）。",
    "Trying again at {time} (try {nth}).": "将于 {time} 重试（第 {nth} 次）。",
    "The conversation could not be compacted; it is unchanged": "上下文压缩失败，原内容未改动",
    "The service answers again at {time}.": "服务预计于 {time} 恢复响应。",
}
