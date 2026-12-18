// Shared slash-menu strings: the failure string (``chat.slash.error``) and the
// built-in command descriptions (``chat.slash.command.<name>.description``).
//
// Kept as one small table merged into each locale by ``./index.js`` so the one
// production SlashCommandMenu — rendered by BOTH the Dashboard and the VS Code
// webview — surfaces a genuine inventory failure instead of folding it into the
// empty state (``chat.slash.empty``). The English value is also the fallback for
// a partially translated locale. Command descriptions exist for zh-CN and zh-TW
// only; en / ja / de / ko fall back to the server's description.
export default {
  en: {
    "chat.slash.error": "Could not load commands and skills",
  },
  "zh-CN": {
    "chat.slash.error": "无法加载命令和技能",
    "chat.slash.command.branch.description":
      "列出或切换某一轮的当前分支（regen / edit 产生的备选）",
    "chat.slash.command.btw.description":
      "就当前上下文提出旁支问题；--continue/--open/--stop JOB_ID",
    "chat.slash.command.channels.description": "列出当前聚焦的智能体参与的频道",
    "chat.slash.command.clear.description": "清除对话上下文（聊天记录仍保留在会话中）",
    "chat.slash.command.compact.description": "立即压缩对话上下文",
    "chat.slash.command.drives.description": "查看并管理驱动记录（list/show/create/pause/…）",
    "chat.slash.command.edit.description": "编辑之前的用户消息并从该处重新运行",
    "chat.slash.command.env.description":
      "列出进程环境变量（凭据类变量会被隐去）。可选子串过滤：/env [<filter>]",
    "chat.slash.command.exit.description": "退出会话",
    "chat.slash.command.fork.description": "将当前会话分叉到新文件（Wave E 分支）",
    "chat.slash.command.help.description": "显示可用命令",
    "chat.slash.command.jobs.description": "列出当前聚焦的智能体正在运行的作业",
    "chat.slash.command.model.description": "列出模型或切换：/model [name]",
    "chat.slash.command.module.description":
      "在运行时列出、查看、启用/停用或编辑模块选项（插件 + 工具 + 提供者原生工具）。/module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.plugin.description": "列出插件或切换启用/停用",
    "chat.slash.command.regen.description": "使用当前设置重新生成上一条助手回复",
    "chat.slash.command.repair-images.description": "检查缺失的历史图片并确认替换",
    "chat.slash.command.scratchpad.description": "显示当前聚焦的智能体的草稿区",
    "chat.slash.command.settings.description": "打开交互式设置面板（密钥、提供者、模型、MCP）",
    "chat.slash.command.skill.description": "列出 / 启用 / 停用 / 查看流程性技能",
    "chat.slash.command.spawn.description": "从配方派生新的智能体（仅限特权焦点）",
    "chat.slash.command.start.description": "启动已停止的智能体",
    "chat.slash.command.status.description": "显示智能体/会话状态",
    "chat.slash.command.stop.description": "停止当前聚焦（或指定名称）的智能体",
    "chat.slash.command.system_prompt.description": "显示智能体当前生效的系统提示（只读）。",
    "chat.slash.command.tool_options.description":
      "查看或覆盖本会话的提供者原生工具选项（例如 /tool_options <tool> <option>=<value>）",
    "chat.slash.command.triggers.description": "列出生效中的触发器（只读）。",
    "chat.slash.command.workspace.description": "显示或切换智能体的工作目录：/workspace [<path>]",
    "chat.slash.command.goal.description": "管理持久化目标驱动（set/show/list/pause/…）",
  },
  "zh-TW": {
    "chat.slash.error": "無法載入命令與技能",
    "chat.slash.command.branch.description":
      "列出或切換某一輪的目前分支（regen / edit 產生的備選）",
    "chat.slash.command.btw.description":
      "就目前上下文提出旁支問題；--continue/--open/--stop JOB_ID",
    "chat.slash.command.channels.description": "列出目前聚焦的生物參與的頻道",
    "chat.slash.command.clear.description": "清除對話上下文（聊天記錄仍保留在工作階段中）",
    "chat.slash.command.compact.description": "立即壓縮對話上下文",
    "chat.slash.command.drives.description": "檢視並管理驅動記錄（list/show/create/pause/…）",
    "chat.slash.command.edit.description": "編輯先前的使用者訊息並從該處重新執行",
    "chat.slash.command.env.description":
      "列出處理程序環境變數（憑證類變數會遮蔽）。可選子字串過濾：/env [<filter>]",
    "chat.slash.command.exit.description": "結束工作階段",
    "chat.slash.command.fork.description": "將目前工作階段分岔到新檔案（Wave E 分支）",
    "chat.slash.command.help.description": "顯示可用命令",
    "chat.slash.command.jobs.description": "列出目前聚焦的生物正在執行的作業",
    "chat.slash.command.model.description": "列出模型或切換：/model [name]",
    "chat.slash.command.module.description":
      "在執行時列出、檢視、啟用／停用或編輯模組選項（外掛 + 工具 + 提供者原生工具）。/module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.plugin.description": "列出外掛或切換啟用／停用",
    "chat.slash.command.regen.description": "使用目前設定重新產生上一則助理回覆",
    "chat.slash.command.repair-images.description": "檢查遺失的歷史圖片並確認替換",
    "chat.slash.command.scratchpad.description": "顯示目前聚焦的生物的草稿區",
    "chat.slash.command.settings.description": "開啟互動式設定面板（金鑰、提供者、模型、MCP）",
    "chat.slash.command.skill.description": "列出／啟用／停用／檢視流程性技能",
    "chat.slash.command.spawn.description": "從配方衍生新的生物（僅限特權焦點）",
    "chat.slash.command.start.description": "啟動已停止的生物",
    "chat.slash.command.status.description": "顯示生物／工作階段狀態",
    "chat.slash.command.stop.description": "停止目前聚焦（或指定名稱）的生物",
    "chat.slash.command.system_prompt.description": "顯示生物目前生效的系統提示（唯讀）。",
    "chat.slash.command.tool_options.description":
      "檢視或覆寫本工作階段的提供者原生工具選項（例如 /tool_options <tool> <option>=<value>）",
    "chat.slash.command.triggers.description": "列出作用中的觸發器（唯讀）。",
    "chat.slash.command.workspace.description": "顯示或切換生物的工作目錄：/workspace [<path>]",
    "chat.slash.command.goal.description": "管理持久化目標驅動（set/show/list/pause/…）",
  },
}
