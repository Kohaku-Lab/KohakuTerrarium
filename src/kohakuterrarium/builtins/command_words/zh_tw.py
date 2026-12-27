"""The answers of the slash commands in Traditional Chinese."""

WORDS = {
    # The end of a session
    "Session saved. To resume:": "紀錄已存好。要接著做：",
    'Session "{title}" saved. To resume:': "「{title}」已存好。要接著做：",
    # Shared
    "{n} message": "{n} 則訊息",
    "{n} messages": "{n} 則訊息",
    "Usage: {line}": "用法：{line}",
    "Unknown command: /{name}": "沒有這個指令：/{name}",
    "Your account is limited on this server and cannot run /{name}.": (
        "你在這台伺服器上的帳號受限，不能執行 /{name}。"
    ),
    "There is no creature here.": "這裡沒有可用的生物。",
    "no creature here": "這裡沒有可用的生物",
    "no focused creature": "沒有選取生物",
    "No creature selected": "沒有選取生物",
    "unknown creature: {name}": "沒有這隻生物：{name}",
    "There is no creature here, or no saved session.": "這裡沒有生物，也沒有存下來的紀錄。",
    "Failed to parse arguments: {error}": "無法解讀參數：{error}",
    "Working directory: {path}": "工作資料夾：{path}",
    "enabled": "已啟用",
    "disabled": "已停用",
    "running": "執行中",
    "stopped": "已停止",
    "yes": "是",
    "no": "否",
    "status": "狀態",
    # What each command does
    "List or switch the live branch of a turn (regen / edit alternatives)": (
        "某一輪有好幾個版本（regen / edit 產生的）時，列出或切換"
    ),
    "List channels the focused creature participates in": "列出目前這隻生物參與的頻道",
    "Clear conversation context (history preserved in session)": (
        "清除 context（聊天內容仍留在紀錄裡）"
    ),
    "Compact conversation context now": "現在就壓縮 context",
    "Inspect + manage Drive records (list/show/create/pause/…)": (
        "查看、管理 Drive（list/show/create/pause/…）"
    ),
    "Edit a past user message and re-run from it": "改一則你之前的訊息，從那裡重新跑",
    "List process environment variables (credential keys redacted). Optional substring filter: /env [<filter>]": (
        "列出環境變數（金鑰之類的會遮住）。只看名稱裡有某些字的：/env [<filter>]"
    ),
    "Exit the session": "結束這段對話",
    "Fork the current session into a new file": "從目前的紀錄分支出一個新檔案",
    "Show available commands": "顯示可用指令",
    "List running jobs for the focused creature": "列出這隻生物正在跑的工作",
    "Show or change the memory: [name] | set <name> <text> | share <name> | keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | from <project>": (
        "顯示或修改記憶：[名稱] | set <名稱> <內容> | share <名稱> | keep <名稱> | here <名稱> | delete <名稱> | before <名稱> | back <名稱> [編號] | clear | from <專案>"
    ),
    "<name>": "<名稱>",
    "<text>": "<內容>",
    "List, inspect, turn on/off, or edit module options at runtime (plugins + tools + provider-native tools). /module enable|disable|set|edit|reset <name> …": (
        "在執行時列出、檢視、啟用／停用或編輯模組選項（外掛 + 工具 + 供應商原生工具）。/module enable|disable|set|edit|reset <name> …"
    ),
    "List plugins or toggle enable/disable": "列出外掛或切換啟用／停用",
    "Regenerate the last assistant response with current settings": (
        "用目前的設定重新產生上一個回覆"
    ),
    "Inspect missing historical images and confirm their replacement": (
        "檢查找不到的舊圖片，確認後用文字取代"
    ),
    "Open the interactive settings overlay (keys, providers, models, MCP)": (
        "打開設定面板（金鑰、供應商、模型、MCP）"
    ),
    "List / enable / disable / show procedural skills": "列出／啟用／停用／查看 skill",
    "Spawn a new creature from a recipe (privileged focus only)": (
        "照配方開一隻新生物（目前這隻要是特權生物）"
    ),
    "Start a stopped creature": "啟動已停止的生物",
    "Show the status of the creature and its session": "顯示這隻生物和這段對話的狀態",
    "Stop the focused (or named) creature": "停止目前這隻（或指定名稱的）生物",
    "Show the creature's current effective system prompt (read-only).": (
        "顯示生物目前生效的系統提示詞（唯讀）。"
    ),
    "View or override provider-native tool options for this session (e.g. /tool_options <tool> <option>=<value>)": (
        "查看或更改這段對話的供應商原生工具選項（例如 /tool_options <tool> <option>=<value>）"
    ),
    "Show what wakes the creature, or tell it something at set times: every 30m <text> | hourly 15 <text> | daily 09:00 <text> | when charging: <text> | remove <number>": "列出叫醒生物的東西，或在固定時間告訴它一件事：every 30m <內容> | hourly 15 <內容> | daily 09:00 <內容> | when charging: <內容> | remove <編號>",
    "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]": (
        "沒送出的訊息：列出、send [NUMBER] 送出或 drop [NUMBER] 丟掉"
    ),
    "Show or switch the creature's working directory: /workspace [<path>]": (
        "顯示或切換生物的工作資料夾：/workspace [<path>]"
    ),
    "Manage drives with a goal (set/show/list/pause/…)": "管理有目標的 Drive（set/show/list/pause/…）",
    "Desktops of the creatures: list, reset, delete <id>": (
        "生物使用的桌面：list、reset、delete <id>"
    ),
    "Persistent mode: keep working until the task is done (on/off/status)": (
        "持久模式：一直做到任務完成（on/off/status）"
    ),
    # /branch, /regen, /edit, /fork
    "No branches recorded yet.": "還沒有任何分支。",
    "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}": (
        "第 {turn} 輪 編輯 {n}/{count}：分支 {branches} — {preview!r}"
    ),
    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})": (
        "第 {turn} 輪 重新產生 1..{count}：分支 {branches}（最新：{latest}）"
    ),
    "No multi-branch turns yet — every turn has a single live response.": (
        "還沒有哪一輪有多個分支，每一輪都只有一個回覆。"
    ),
    "Turns with alternatives:": "這幾輪有其他版本：",
    "Use '/branch <turn> <branch_id>' to switch.": (
        "用 /branch <turn> <branch_id> 切換。"
    ),
    "Switched every turn back to its latest branch ({messages}).": (
        "每一輪都切回最新的分支（{messages}）。"
    ),
    "turn_index and branch_id must be integers.": "turn_index 和 branch_id 必須是整數。",
    "Turn {turn} has no recorded events.": "第 {turn} 輪沒有任何紀錄。",
    "Turn {turn} has no branch {branch}. Available: {branches}": (
        "第 {turn} 輪沒有分支 {branch}。可用的有：{branches}"
    ),
    "Switched turn {turn} → branch {branch} ({messages} live).": (
        "第 {turn} 輪已切換 → 分支 {branch}（目前 {messages}）。"
    ),
    "Regenerating last response...": "正在重新產生上一則回覆…",
    "Index {index} out of range (conversation has {messages})": (
        "編號 {index} 超出範圍（對話有 {messages}）"
    ),
    "Edited message {index} and re-running...": "已編輯訊息 {index}，正在重新執行…",
    "No events to fork from.": "沒有東西可以分支。",
    "Fork failed: {error}": "分支失敗：{error}",
    "Forked at event {event} → {path}\nResume with: kt resume {path}": (
        "已從事件 {event} 分支 → {path}\n用這個繼續：kt resume {path}"
    ),
    "Not in the fork: {names}. It says why.": ("分支裡沒有：{names}。原因寫在分支裡。"),
    # /btw, /channels, /jobs
    "Ask something beside the conversation; --continue QUESTION, --more, --open and --stop go on with the newest one": "順便問一件事，原本的對話照常；--continue 問題、--more、--open、--stop 都接最新那一段",
    '"{title}" is asked beside the conversation. /btw --open shows it.': "順便問了「{title}」。用 /btw --open 查看。",
    '"{title}" goes on beside the conversation.': "順便問的「{title}」接著回答。",
    "Asked here, the newest first; every command also takes one of the IDs:": "在這裡問過的，最新的在前；每個指令也可以接其中一個編號：",
    "Nothing was asked with /btw here yet": "這裡還沒有用 /btw 問過",
    "{command} allows more and takes the question up again.": "{command} 會放寬上限，並接著回答這個問題。",
    "Context forks and /btw are disabled (fork_enabled: false)": "context 分支和 /btw 已停用（fork_enabled: false）",
    "The fork sub-agent is unavailable": "沒有 fork 這個 sub-agent",
    "Not a /btw conversation": "這不是 /btw 的對話",
    "Side conversation not found for this creature": "這隻生物沒有這段順便問的對話",
    "Side conversation has no saved context": "順便問的那段沒有存下內容",
    "Side conversation is still running; wait or stop it before following up": "順便問的那段還在回答；先等它或停掉，再接著問",
    "Side conversation stopped": "順便問的那段停了",
    "Side conversation is not running": "順便問的那段沒有在跑",
    "A follow-up question is required": "請寫下要接著問的問題",
    "{name}: no channels (single-creature setup?)": "{name}：沒有頻道（只有一隻生物？）",
    "Channels for {name}:": "{name} 的頻道：",
    "listen: {channels}": "收聽：{channels}",
    "send:   {channels}": "傳送：{channels}",
    "No jobs (executor unavailable)": "沒有工作（這裡沒辦法執行）",
    "could not read jobs: {error}": "讀不到工作：{error}",
    "No running jobs": "沒有正在跑的工作",
    "Running jobs:": "正在跑的工作：",
    # /clear, /compact, /status
    "Clear {messages}?": "要清除 {messages}嗎？",
    "Clear {messages} from conversation context?\nChat history will be preserved in the session log.": (
        "要從 context 清除 {messages}嗎？\n聊天內容仍留在紀錄裡。"
    ),
    "Conversation cleared ({messages} removed from context).": (
        "對話已清除（context 少了 {messages}）。"
    ),
    "Context cleared": "context 已清除",
    "Compaction not configured.": "沒有設定壓縮。",
    "Compaction already in progress.": "正在壓縮中。",
    "Compaction already in progress": "正在壓縮中",
    "Cannot compact: this creature has no controller.": (
        "沒辦法壓縮：這隻生物沒有 controller。"
    ),
    "Compaction unavailable": "無法壓縮",
    "Nothing to compact yet — the conversation is too short.": "還沒有可壓縮的內容，對話太短。",
    "Nothing to compact": "沒有可壓縮的內容",
    "Compaction ignored because another compact job is running.": (
        "另一次壓縮還在跑，這次略過。"
    ),
    "Compaction already running": "已在壓縮",
    "Compaction was not triggered.": "沒有開始壓縮。",
    "Compaction not triggered": "沒有開始壓縮",
    "Compaction triggered.": "已開始壓縮。",
    "Context compaction started": "開始壓縮 context",
    "Agent Status": "生物狀態",
    "Agent": "生物",
    "Model": "模型",
    "Messages": "訊息",
    "Tools": "工具",
    "Running jobs": "執行中的工作",
    "Compacting": "壓縮中",
    # /env, /exit, /workspace, /settings, /system_prompt
    "No matching variables.": "沒有符合的變數。",
    "No environment variables visible.": "沒有看得到的環境變數。",
    "Environment ({n} vars):": "環境變數（{n} 個）：",
    "There is no terminal to leave here. The session runs on the server and goes on when you close this page; stop it from the session list.": (
        "這裡不是終端機，沒有東西要離開。對話在伺服器上跑，關掉這個頁面也會繼續；要停就到對話清單。"
    ),
    "Exiting session.": "正在結束這段對話。",
    "Are you sure you want to exit this session?": "確定要結束這段對話嗎？",
    "The working folder of this creature cannot be switched.": "這隻生物不能切換工作資料夾。",
    "Working directory → {path}": "工作資料夾 → {path}",
    "The settings overlay needs a terminal. Here, open the Settings page of the app.": (
        "設定面板需要終端機。這裡請打開 app 的設定頁。"
    ),
    "Settings overlay is only available in the Rich CLI.\nUse `kt config` from the shell for the same changes, or\nedit {files} directly.": (
        "設定面板只有 Rich CLI 有。\n命令列用 `kt config` 也能改，或\n直接編輯 {files}。"
    ),
    "Settings overlay unavailable in this frontend": "這個介面沒有設定面板",
    "This creature does not expose get_system_prompt.": (
        "這隻生物沒有提供 get_system_prompt。"
    ),
    "Failed to read system prompt: {error}": "無法讀取系統提示詞：{error}",
    "(system prompt is empty)": "（系統提示詞是空的）",
    "The model was told about these parts along with its messages. They become part of the system prompt with the next compaction: {parts}": (
        "這些部分已經隨訊息告訴模型了，下次壓縮時才會寫進系統提示詞：{parts}"
    ),
    # /help
    "Available commands:": "可用的指令：",
    "Commands": "指令",
    "(aliases: {names})": "（別名：{names}）",
    "Keyboard shortcuts:": "鍵盤快速鍵：",
    "Submit message": "送出訊息",
    "Insert newline": "換行",
    "Go on in a new line": "接著寫下一行",
    "Move in the input (at its start or end: through the history)": "在輸入中移動（到頭尾時改看歷史）",
    "Force prev / next in history": "直接看上一則／下一則歷史",
    "Reverse-incremental history search": "邊打邊往回找歷史",
    "Start / end of line": "行首／行尾",
    "Delete previous word": "刪除前一個詞",
    "Cut to end / start of line": "剪下到行尾／行首",
    "Paste what was cut last": "貼上剪下的文字",
    "Interrupt the running creature": "中斷執行中的生物",
    "Clear input, or Ctrl+C again to interrupt": "清除輸入，再按一次 Ctrl+C 就中斷",
    "Quit": "結束",
    "Clear the screen": "清除畫面",
    "Expand/collapse the most recent tool block": "展開／收起最近的工具區塊",
    "Send the running tool to background": "把正在跑的工具移到背景",
    "Cancel the most recent backgrounded tool": "取消最近移到背景的工具",
    "Open slash-command hint bar (try /model, /help, /exit)": (
        "開啟斜線指令提示（試試 /model、/help、/exit）"
    ),
    "(completer) insert a file reference": "（自動補全）插入檔案參照",
    "TUI shortcuts:": "TUI 快速鍵：",
    "Open module manager": "開啟模組管理",
    "Open model picker": "開啟模型選擇",
    "Open Drive panel": "打開 Drive 面板",
    "Interrupt, or close a modal": "中斷，或關閉對話框",
    "Rich CLI model picker (opens on `/model` with no args):": (
        "Rich CLI 模型選擇（輸入不帶參數的 `/model` 開啟）："
    ),
    "Move through the models": "在模型清單中移動",
    "Switch the variation of the selected row": "切換所在列的變體選項",
    "Go to another group of variations": "換另一組變體",
    "Apply the selected model + variations": "套用選取的模型與變體",
    "Cancel": "取消",
    "TUI model picker (opens on `/model` with no args or F3):": (
        "TUI 模型選擇（輸入不帶參數的 `/model` 或按 F3 開啟）："
    ),
    # /memory
    "The memory is empty": "記憶是空的",
    "'{words}' still stands in '{name}'": "「{words}」還出現在「{name}」",
    "Deleted: {names}. /memory back <name> brings one back": "已刪除：{names}。/memory back <名稱> 可以找回",
    "Nothing is known of what '{name}' said before": "不知道「{name}」以前寫了什麼",
    "/memory back {name} [number] saves one of them again": "/memory back {name} [編號] 會重新存入其中一份",
    "There is no former project '{name}' here": "這裡沒有以前的專案「{name}」",
    "{name} had {n} kept notes, and its folder is gone. If it is this project "
    "under its former name: /memory from {name}": (
        "{name} 有 {n} 則長期筆記，但它的資料夾已經不在了。如果它就是這個專案以前的名字：/memory from {name}"
    ),
    "[{n} characters in all: /memory {name}]": "[共 {n} 個字元：/memory {name}]",
    "Not read, too large or no text: {files}": "沒有讀取（太大或不是文字）：{files}",
    "There is no note '{name}'": "沒有「{name}」這則筆記",
    "What should '{name}' say?": "「{name}」要寫什麼？",
    "Not done: '{name}' says something else already:\n{text}": (
        "沒有存入：「{name}」已經有別的內容：\n{text}"
    ),
    "Saved note '{name}'": "已儲存筆記「{name}」",
    "Deleted note '{name}'": "已刪除筆記「{name}」",
    "Saved team note '{name}'": "已儲存團隊筆記「{name}」",
    "Deleted team note '{name}'": "已刪除團隊筆記「{name}」",
    "Saved kept note '{name}'": "已儲存長期筆記「{name}」",
    "Deleted kept note '{name}'": "已刪除長期筆記「{name}」",
    "'{name}' is kept: later sessions have it too": "「{name}」會一直保留：之後的對話也看得到",
    "'{name}' is only in this session now": "「{name}」現在只留在這段對話",
    "'{name}' is a team note: every creature of the graph has it": (
        "「{name}」變成團隊筆記：同一團隊的每隻生物都有"
    ),
    "Deleted {n} note": "已刪除 {n} 則筆記",
    "Deleted {n} notes": "已刪除 {n} 則筆記",
    "{n} team note stays": "保留 {n} 則團隊筆記",
    "{n} team notes stay": "保留 {n} 則團隊筆記",
    "{n} kept note stays": "保留 {n} 則長期筆記",
    "{n} kept notes stay": "保留 {n} 則長期筆記",
    "team": "團隊",
    "kept": "長期",
    "you": "你",
    "sub-agent {name}": "sub-agent {name}",
    "someone who opened its file": "直接開檔案的人",
    "a program": "程式",
    # /model
    "Current model: {name}": "目前的模型：{name}",
    "Available models:": "可用的模型：",
    "{count} more. To list all: {command}": "另有 {count} 個。全部列出：{command}",
    "No models with API keys configured.": "沒有已設定 API 金鑰的模型。",
    "Run: {command}": "請執行：{command}",
    "Switch: /model <provider>/<name>  (e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)": (
        "切換：/model <provider>/<name>（例如 /model codex/gpt-6.2-sol、/model openai/gpt-6.2-sol@reasoning=high）"
    ),
    "Switch Model": "切換模型",
    "There is no creature here whose model could be switched.": "這裡沒有可以切換模型的生物。",
    "Switched to: {name}": "已切換到：{name}",
    "Model switched to {name}": "模型已切換為 {name}",
    # /module, /plugin, /tool_options
    "Unknown subcommand: {name!r}. Try /module (list / show / enable / disable / toggle / set / edit / reset).": (
        "沒有這個子指令：{name!r}。可用：/module (list / show / enable / disable / toggle / set / edit / reset)。"
    ),
    "Module not found: {name!r}": "找不到模組：{name!r}",
    "Ambiguous: {name!r} matches multiple types. Use one of: {types}": (
        "{name!r} 有好幾種，請用其中一個：{types}"
    ),
    "No configurable modules.": "沒有可設定的模組。",
    "Plugins": "外掛",
    "Enabled": "已啟用",
    "Disabled": "已停用",
    "Native tools": "供應商原生工具",
    "Edit: {commands}": "編輯：{commands}",
    "Turn a tool off / on: {commands}": "停用／啟用工具：{commands}",
    "{n} opt": "{n} 個選項",
    "(priority {n})": "（優先度 {n}）",
    "part of {name}": "屬於「{name}」",
    "from {origin}": "來自 {origin}",
    "No options that can be changed while running.": "沒有執行時可改的選項。",
    "{name} has no options that can be changed while running.": "{name} 沒有執行時可改的選項。",
    "Options:": "選項：",
    "options:": "選項：",
    "unavailable: {value} — {reason}": "不能使用：{value} — {reason}",
    "Plugin not found: {name}": "找不到外掛：{name}",
    "Plugin '{name}' enabled.": "已啟用外掛「{name}」。",
    "Plugin '{name}' disabled.": "已停用外掛「{name}」。",
    "Tool '{name}' turned on.": "已啟用工具「{name}」。",
    "Tool '{name}' turned off, for its sub-agents too.": "已停用工具「{name}」，它的 sub-agent 也不能用。",
    "Sub-agents": "sub-agent",
    "MCP servers": "MCP 伺服器",
    "MCP server '{name}' turned on for this creature.": "這隻生物的 MCP 伺服器「{name}」已打開。",
    "MCP server '{name}' turned off for this creature.": "這隻生物的 MCP 伺服器「{name}」已關閉。",
    "Sub-agent '{name}' turned on.": "已啟用 sub-agent「{name}」。",
    "Sub-agent '{name}' turned off.": "已停用 sub-agent「{name}」。",
    "{name} is not available here.": "這裡沒有 {name} 可用。",
    "Reset all options on {name} to defaults.": "{name} 的選項已全部恢復預設。",
    "Cleared overrides on {name}.": "已清除 {name} 另外設定的選項。",
    "Unknown option {key!r} for {name}.": "{name} 沒有 {key!r} 這個選項。",
    "(config baseline)": "（依設定檔）",
    "(default)": "（預設）",
    "No $EDITOR / $VISUAL set. Use /module set <name> <key> <value> for individual edits.": (
        "沒有設定 $EDITOR / $VISUAL。可以用 /module set <name> <key> <value> 逐項修改。"
    ),
    "Edit cancelled (file unchanged).": "已取消編輯（檔案沒有變動）。",
    "Validation failed: {error}. (No changes applied.)": (
        "檢查沒有通過：{error}。（沒有套用任何變更。）"
    ),
    "Saved {name} options. ({n} key active.)": "已儲存 {name} 的選項。（{n} 項生效。）",
    "Saved {name} options. ({n} keys active.)": "已儲存 {name} 的選項。（{n} 項生效。）",
    "No plugins loaded.": "沒有載入外掛。",
    "No description": "沒有說明",
    "Select a plugin to toggle it, or use /plugin enable|disable <name>": (
        "選一個外掛來切換，或用 /plugin enable|disable <name>"
    ),
    "Tip: /module covers plugins + provider-native tools in one place.": (
        "提示：/module 可以一起管理外掛與供應商原生工具。"
    ),
    "This creature does not expose native_tool_options.": (
        "這隻生物沒有提供 native_tool_options。"
    ),
    "Tool {name!r} is not a registered provider-native tool on this creature.": (
        "{name!r} 不是這隻生物的供應商原生工具。"
    ),
    "Reset {name} options.": "已重設 {name} 的選項。",
    "Cleared {name} options.": "已清除 {name} 的選項。",
    "Set {name}: {options}": "已設定 {name}：{options}",
    "Expected key=value, got {text!r}": "要寫成 key=value，但寫的是 {text!r}",
    "Missing key in {text!r}": "{text!r} 少了名稱",
    "There is no list of tools here.": "這裡沒有工具清單。",
    "(defaults)": "（預設）",
    "No provider-native tools with editable options on this creature.": (
        "這隻生物沒有選項可改的供應商原生工具。"
    ),
    "Edit with: /tool_options <tool> key=value …  (or --reset)": (
        "修改：/tool_options <tool> key=value …（或 --reset）"
    ),
    "Edit: /tool_options {name} key=value …  (--reset to clear)": (
        "修改：/tool_options {name} key=value …（--reset 清除）"
    ),
    "Tool: {name}": "工具：{name}",
    "(no editable options)": "（沒有可改的選項）",
    # /skill
    "This creature cannot use skills.": "這隻生物不能使用 skill。",
    "Unknown /skill subcommand: {name!r}. Use list / enable / disable / toggle / show.": (
        "/skill 沒有這個子指令：{name!r}。可用：list / enable / disable / toggle / show。"
    ),
    "No procedural skills discovered.\nDrop a SKILL.md under .kt/skills/<name>/ or ~/.kohakuterrarium/skills/<name>/ to get started.": (
        "沒有找到 skill。\n把 SKILL.md 放到 .kt/skills/<name>/ 或 ~/.kohakuterrarium/skills/<name>/ 就能開始。"
    ),
    "(hidden)": "（隱藏）",
    "Toggle with /skill enable|disable|toggle <name>. Show body with /skill show <name>.": (
        "用 /skill enable|disable|toggle <name> 切換，用 /skill show <name> 看內容。"
    ),
    "Skills": "skill",
    "Unknown skill: {name}": "沒有這個 skill：{name}",
    "Skill '{name}' enabled.": "已啟用 skill「{name}」。",
    "Skill '{name}' disabled.": "已停用 skill「{name}」。",
    "Origin": "來源",
    "Description": "說明",
    "Paths": "路徑",
    "Allowed tools": "允許的工具",
    "(empty body)": "（沒有內容）",
    # /spawn, /start, /stop, /triggers
    "/spawn requires a privileged focused creature": "/spawn 只能在特權生物上用",
    "spawn failed: {error}": "開不了幫手：{error}",
    "Spawned {name}": "開了 {name}",
    "{name} is already running": "{name} 已經在跑",
    "start failed: {error}": "無法啟動：{error}",
    "Started {name}": "已啟動 {name}",
    "{name} is already stopped": "{name} 已經停止",
    "stop failed: {error}": "無法停止：{error}",
    "Stopped {name}": "已停止 {name}",
    "This creature cannot use triggers.": "這隻生物不能使用觸發器。",
    "No active triggers.": "沒有啟用中的觸發器。",
    "Active triggers ({n}):": "啟用中的觸發器（{n}）：",
    "every day at {time}": "每天 {time}",
    "every hour at minute {n}": "每小時的第 {n} 分",
    "every second": "每秒",
    "every {n:g} seconds": "每 {n:g} 秒",
    "every minute": "每分鐘",
    "every {n} minutes": "每 {n} 分鐘",
    "every hour": "每小時",
    "every {n} hours": "每 {n} 小時",
    "{when}, only on {days}": "{when}，只在 {days}",
    "when a phone begins to charge": "手機開始充電時",
    "when a phone is unplugged": "手機拔掉充電線時",
    "when the tag “{name}” is touched": "手機感應到「{name}」貼紙時",
    "when any tag is touched": "手機感應到任何一張貼紙時",
    "when a phone arrives at “{name}”": "手機到了「{name}」時",
    "when a phone arrives at a place": "手機到了任何一個地點時",
    "when a phone leaves “{name}”": "手機離開「{name}」時",
    "when a phone leaves a place": "手機離開任何一個地點時",
    "when {what} happens": "發生 {what} 時",
    "{when}, between {start} and {end}": "{when}，只在 {start} 到 {end}",
    "next {when}": "下次 {when}",
    "A time that comes while it works is left out.": "它正在忙的時候遇到的時間會跳過。",
    "No timed check {which}; /triggers shows them": "沒有定時提醒 {which}；/triggers 會列出來",
    "Removed: {what}": "已移除：{what}",
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | when charging: <text> | remove <number>": "/triggers every 30m <內容> | hourly 15 <內容> | daily 09:00 on mon,thu <內容> | when charging: <內容> | remove <編號>",
    "timer": "計時器",
    "schedule": "排程",
    "happening": "手機事件",
    "channel": "頻道",
    "context change": "context 變化",
    # /unsent
    "{n} message was not sent: {first}": "有 {n} 則訊息沒送出：{first}",
    "{n} messages were not sent: {first}, …": "有 {n} 則訊息沒送出：{first}、…",
    "(/unsent send sends, /unsent drop discards)": "（/unsent send 送出，/unsent drop 丟掉）",
    "Not sent:": "沒送出的：",
    "Every message was sent": "訊息都送出了",
    "No unsent message {number}": "沒有第 {number} 則沒送出的訊息",
    "Nothing left to do": "沒有要處理的了",
    "Sent: {text}": "已送出：{text}",
    "Dropped: {text}": "已丟掉：{text}",
    "Sent {messages}": "已送出 {messages}",
    "Dropped {messages}": "已丟掉 {messages}",
    # /repair-images
    "Replaced {n} missing historical image with a text note. Retry your message.": (
        "已把 {n} 張找不到的舊圖片換成文字註記。請再送一次訊息。"
    ),
    "Replaced {n} missing historical images with text notes. Retry your message.": (
        "已把 {n} 張找不到的舊圖片換成文字註記。請再送一次訊息。"
    ),
    "Replace {n} missing historical image with a text note?": (
        "要把 {n} 張找不到的舊圖片換成文字註記嗎？"
    ),
    "Replace {n} missing historical images with text notes?": (
        "要把 {n} 張找不到的舊圖片換成文字註記嗎？"
    ),
    "No repairable missing historical images. Current, unfinished, and unidentified turns remain protected.": (
        "沒有可以修復的舊圖片。正在進行、沒做完或認不出來的那幾輪不會動。"
    ),
    "turn {turn}, message {message}, part {part}: {url}": (
        "第 {turn} 輪，訊息 {message}，部分 {part}：{url}"
    ),
    "Only this branch's context will change; recorded events are preserved.": (
        "只會改這個分支的 context，紀錄下來的事件會保留。"
    ),
    "Confirm with {command}": "用 {command} 確認",
    # /drives and /goal
    "Drive": "Drive",
    "Drives": "Drive",
    "Drive created": "已建立 Drive",
    "Drive woken": "已叫醒 Drive",
    "Drive paused": "已暫停 Drive",
    "Drive resumed": "已繼續 Drive",
    "Drive cancelled": "已取消 Drive",
    "No drives in this graph.": "這個團隊裡沒有 Drive。",
    "no such drive: {name}": "沒有這個 Drive：{name}",
    "recorded progress on {name}": "已記錄 {name} 的進度",
    "/drives needs a running terrarium; there is none here": (
        "/drives 需要正在跑的生態瓶，這裡沒有"
    ),
    "/drives has no focused creature to act on": "/drives 沒有可以操作的生物",
    "this change needs --revision N; run /drives show <id> to read it": (
        "這項變更需要 --revision N，用 /drives show <id> 查看"
    ),
    "--{name} must be an integer, got {value!r}": "--{name} 必須是整數，寫的是 {value!r}",
    "--{name} must be valid JSON: {error}": "--{name} 必須是有效的 JSON：{error}",
    "--{name} must be a JSON object": "--{name} 必須是 JSON 物件",
    "registration unavailable: {error}": "這種 Drive 沒有啟用：{error}",
    "conflict: {error}; run /drives show <id> to refetch the revision": (
        "衝突：{error}；用 /drives show <id> 重新取得版本"
    ),
    "permission denied: {error}": "沒有權限：{error}",
    "drive error: {error}": "Drive 出錯：{error}",
    "title": "標題",
    "last change": "最近變更",
    "revision": "版本",
    "kind": "種類",
    "owner": "擁有者",
    "assignee": "交給",
    "scope": "範圍",
    "availability": "可用性",
    "priority": "優先度",
    "objective": "目標",
    "autonomy": "自主程度",
    "completion": "完成方式",
    "Drive completed": "Drive 已完成",
    "Drive assigned to {name}": "Drive 已交給 {name}",
    "No live drives with a goal in this graph.": "這個團隊裡沒有進行中、有目標的 Drive。",
    "No live drive with a goal for this creature.": "這隻生物沒有進行中、有目標的 Drive。",
    "list shows live drives with a goal in the graph; show <id> can display finished ones too; actions without an id select an eligible live drive on the focused creature; resume wakes a manual drive for its next turn, and resume <id> starts a cancelled one again": "list 列出團隊裡進行中、有目標的 Drive；show <id> 也能看已結束的；沒給 id 時，會選目前這隻生物身上適用的 Drive；resume 讓手動的 Drive 再跑一輪，resume <id> 會重新開始已取消的 Drive",
    "/goal needs a running terrarium; there is none here": (
        "/goal 需要正在跑的生態瓶，這裡沒有"
    ),
    "/goal has no focused creature to act on": "/goal 沒有可以操作的生物",
    "only the user can use /goal": "/goal 只有使用者能用",
    "note: {text}": "附註：{text}",
    "autonomy=manual: one turn now; /goal resume wakes the next": (
        "autonomy=manual：現在跑一輪，用 /goal resume 跑下一輪"
    ),
    "goes on by itself until it is reached; /goal pause holds it": (
        "會自己一直做到達成；用 /goal pause 暫停"
    ),
    "(+{n} more)": "（還有 {n} 個）",
    "{n} other live drive stays assigned here: {drives}; pause or cancel it with /goal pause|cancel <id>": "這裡還有 {n} 個進行中的 Drive：{drives}；可用 /goal pause|cancel <id> 暫停或取消",
    "{n} other live drives stay assigned here: {drives}; pause or cancel them with /goal pause|cancel <id>": "這裡還有 {n} 個進行中的 Drive：{drives}；可用 /goal pause|cancel <id> 暫停或取消",
    "drive {name} has no goal (kind={kind!r}); use /drives for it": "Drive {name} 沒有目標（kind={kind!r}），請用 /drives",
    "cannot {action} drive {name}: status is {status}; eligible statuses: {allowed}": "不能對 Drive {name} 執行 {action}：狀態是 {status}，可用的狀態：{allowed}",
    "no drive eligible to {action} (statuses: {allowed}; give an id)": "沒有可以 {action} 的 Drive（狀態：{allowed}；請給 id）",
    "completion rejected: {error}": "無法標為完成：{error}",
    "invalid goal: {error}": "目標無效：{error}",
    "drives with a goal are not enabled on this terrarium; enable them in Drive settings": "這個生態瓶沒有啟用有目標的 Drive，請到 Drive 設定啟用",
    "at the drive limit: {error}; pause or cancel a live drive (/goal list, then /goal pause|cancel <id>) before setting another": "Drive 數量滿了：{error}；先暫停或取消一個（/goal list，再 /goal pause|cancel <id>）",
    "conflict: {error}; refresh and retry": "衝突：{error}；請重新整理再試",
    "Started by {who}": "由{who}開始",
    "Resumed by {who}": "由{who}繼續",
    "Started again by {who}": "由{who}重新開始",
    "Set to wait by {who}": "由{who}設為等待",
    "Blocked by {who}": "由{who}標為卡住",
    "Paused by {who}": "由{who}暫停",
    "Completed by {who}": "由{who}完成",
    "Marked as failed by {who}": "由{who}標為失敗",
    "Cancelled by {who}": "由{who}取消",
    "Retired by {who}": "由{who}封存",
    "Paused: the user interrupted its turn": "已暫停：使用者中斷了這一輪",
    "the user": "使用者",
    # /more, and the line of a turn that a money limit ended
    "Go on beyond the money limit that ended the turn": "超過讓這一輪停下的金額上限，繼續做下去",
    "The creature goes on.": "生物繼續做下去。",
    "The money limit of {name} is reached. Allow more there.": "{name} 的金額上限到了。請到那裡放寬。",
    "The money limit is not reached, so nothing was changed.": "還沒到金額上限，所以什麼都沒有改。",
    "More is allowed. Ask again.": "上限已放寬，請再問一次。",
    "{command} goes on.": "{command} 可以繼續。",
    "Stopped": "已停止",
    # /persistent and /computer
    "Persistent mode is off.": "持久模式已關閉。",
    "Persistent mode is on (for {time}).": "持久模式已開啟（已 {time}）。",
    "Paused until your next message.": "暫停中，等你的下一則訊息。",
    "{n} wake pending:": "{n} 次喚醒待執行：",
    "{n} wakes pending:": "{n} 次喚醒待執行：",
    "Next check in {time}.": "{time} 後再檢查。",
    "Next check now.": "現在就檢查。",
    "About to ask the agent whether the task is finished.": "即將問生物：任務完成了嗎？",
    "Nothing is scheduled.": "沒有任何排程。",
    "in {time}": "{time} 後",
    "{time} overdue": "已過 {time}",
    "/computer [list] shows the desktops that are kept, /computer reset starts this creature's desktop over, /computer delete <id> removes one": (
        "/computer [list] 列出保留的桌面，/computer reset 讓這隻生物的桌面重新開始，/computer delete <id> 刪除一個"
    ),
    (
        "This desktop is yours and is not started over; sign it out in "
        "Settings > Computer and browser."
    ): ("這個桌面是你的，不會重新開始；要結束它，請到設定的「電腦和瀏覽器」裡登出。"),
    "The next use starts a new desktop.": "下次使用會開始新的桌面。",
    "No desktop is kept.": "沒有保留的桌面。",
    "There is no desktop {name!r}.": "沒有 {name!r} 這個桌面。",
    "{name} is deleted.": "已刪除 {name}。",
    "size unknown": "大小不明",
    "session {id}": "對話 {id}",
    "There is no model yet": "還沒有模型可用",
    "Model profile not found: {name}. Did you mean {names}?": (
        "沒有叫「{name}」的模型。是不是 {names}？"
    ),
    "Model profile not found: {name}": "沒有叫「{name}」的模型。",
    "The service of the model cannot be reached": "連不上模型的服務",
    "Connect one with {command}, then send the message again. The conversation is kept.": (
        "先用 {command} 加入供應商，再把訊息送一次。對話都還在。"
    ),
    # While a service has a request and has not begun to answer
    "The service of {service} has the request and has not begun to answer": (
        "{service} 的服務收到了請求，還沒有開始回答"
    ),
    "The service of {service} is at work and has not begun to answer": (
        "{service} 的服務正在處理，還沒有開始回答"
    ),
    "The model of {service} is thinking and has not begun to answer": (
        "{service} 的模型正在思考，還沒有開始回答"
    ),
    "The service of {service} did not answer and is asked again, try {n} of {of}": (
        "{service} 的服務沒有回答，正在再問一次（第 {n} 次，最多 {of} 次）"
    ),
    # While the service of a model does not answer
    "The service of {service} does not answer.": "{service} 的服務沒有回應。",
    "The service of {service} does not answer {who}.": "{service} 的服務沒有回應 {who}。",
    "Trying again at {time} ({nth} of {of}).": "{time} 再試一次（第 {nth} 次，共 {of} 次）。",
    "Trying again at {time} (try {nth}).": "{time} 再試一次（第 {nth} 次）。",
    "The conversation could not be compacted; it is unchanged": "對話無法壓縮，內容沒有變動",
    "The service answers again at {time}.": "服務會在 {time} 恢復。",
}
