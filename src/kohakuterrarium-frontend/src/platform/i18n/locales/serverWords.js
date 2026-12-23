// Words for what the server names itself: slash commands, drive kinds and the starters
// of the Studio. English has none here, because the server's own words are English.
export default {
  en: {},
  "zh-TW": {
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
    "chat.slash.command.fork.description": "將目前工作階段分支到新檔案",
    "chat.slash.command.goal.description": "管理持久化目標驅動（set/show/list/pause/…）",
    "chat.slash.command.help.description": "顯示可用命令",
    "chat.slash.command.jobs.description": "列出目前聚焦的生物正在執行的作業",
    "chat.slash.command.model.description": "列出模型或切換：/model [name]",
    "chat.slash.command.module.description":
      "在執行時列出、檢視、啟用／停用或編輯模組選項（外掛 + 工具 + 提供者原生工具）。/module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.persistent.description": "持久模式：持續工作到任務完成（on/off/status）",
    "chat.slash.command.plugin.description": "列出外掛或切換啟用／停用",
    "chat.slash.command.regen.description": "使用目前設定重新產生上一則助理回覆",
    "chat.slash.command.repair-images.description": "檢查遺失的歷史圖片並確認替換",
    "chat.slash.command.memory.description": "顯示生物的記憶；加上名稱只看一則筆記",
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
    "chat.slash.command.unsent.description": "列出未傳送的訊息，或用 send／drop 傳送或捨棄",
    "chat.slash.command.workspace.description": "顯示或切換生物的工作目錄：/workspace [<path>]",
    "settings.drive.registration.generic.description": "不透明規格的驅動，需手動提交終態提議。",
    "settings.drive.registration.goal.description": "持久目標推進策略。",
    "studio.starters.creatures.blank.label": "只聊天",
    "studio.starters.creatures.blank.summary":
      "不帶工具的生物。幫它設定性格和用途，之後再加入模組。",
    "studio.starters.creatures.coder.label": "在資料夾裡工作",
    "studio.starters.creatures.coder.summary":
      "在工作目錄裡讀取、編輯和執行檔案，還帶一個負責探索的助手。",
    "studio.starters.creatures.researcher.label": "上網研究",
    "studio.starters.creatures.researcher.summary": "搜尋並閱讀網頁，然後寫出附帶來源的研究結果。",
    "studio.starters.inputs.blank.label": "從檔案讀取行",
    "studio.starters.inputs.blank.summary":
      "檔案每附加一行，就作為一則訊息發給生物；在選項裡設定 path。",
    "studio.starters.outputs.blank.label": "附加到檔案",
    "studio.starters.outputs.blank.summary": "把生物說的話寫進檔案，每輪一段；在選項裡設定 path。",
    "studio.starters.outputs.webhook.label": "傳送到 Webhook",
    "studio.starters.outputs.webhook.summary":
      "把生物說的話以 JSON 傳送到一個 URL；在選項裡設定 url。",
    "studio.starters.plugins.blank.label": "監視工具呼叫",
    "studio.starters.plugins.blank.summary":
      "在每次工具呼叫前後執行；這個範例會記錄每次呼叫與結果的長度。",
    "studio.starters.plugins.llm_note.label": "附加到每次模型呼叫",
    "studio.starters.plugins.llm_note.summary":
      "在每次模型呼叫前執行；這個範例會附加一段模型每輪都會讀到的備註。",
    "studio.starters.plugins.tool_guard.label": "攔截部分工具",
    "studio.starters.plugins.tool_guard.summary":
      "在工具呼叫執行前攔下它；模型會把攔截原因當作工具結果收到。",
    "studio.starters.subagents.blank.label": "查資料",
    "studio.starters.subagents.blank.summary": "生物把問題交給這個助手；它只讀取和搜尋，從不修改。",
    "studio.starters.subagents.editor.label": "做修改",
    "studio.starters.subagents.editor.summary": "生物把任務交給這個助手；它可以讀取和編輯檔案。",
    "studio.starters.tools.blank.label": "回傳一個值",
    "studio.starters.tools.blank.summary":
      "模型帶參數呼叫它，拿回一段文字。修改函式本體來實作具體功能。",
    "studio.starters.tools.long_job.label": "執行長任務",
    "studio.starters.tools.long_job.summary": "在背景執行；生物繼續工作，任務結束時會收到通知。",
    "studio.starters.tools.web_api.label": "呼叫 Web API",
    "studio.starters.tools.web_api.summary": "透過 HTTP 請求一個 URL，把回應內容交給模型。",
    "studio.starters.tools.workspace_file.label": "操作工作區",
    "studio.starters.tools.workspace_file.summary": "取得生物的上下文，路徑按它的工作目錄解析。",
    "studio.starters.triggers.blank.label": "定時喚醒",
    "studio.starters.triggers.blank.summary":
      "每隔幾秒用它的提示詞喚醒生物；在選項裡設定 interval。",
    "studio.starters.triggers.file_change.label": "檔案變更時喚醒",
    "studio.starters.triggers.file_change.summary":
      "輪詢一個檔案，檔案被修改時喚醒生物；在選項裡設定 path。",
  },
  "zh-CN": {
    "chat.slash.command.branch.description":
      "列出或切换某一轮的当前分支（regen / edit 产生的备选）",
    "chat.slash.command.btw.description":
      "就当前上下文提出旁支问题；--continue/--open/--stop JOB_ID",
    "chat.slash.command.channels.description": "列出当前聚焦的生物参与的频道",
    "chat.slash.command.clear.description": "清除对话上下文（聊天记录仍保留在会话中）",
    "chat.slash.command.compact.description": "立即压缩对话上下文",
    "chat.slash.command.drives.description": "查看并管理驱动记录（list/show/create/pause/…）",
    "chat.slash.command.edit.description": "编辑之前的用户消息并从该处重新运行",
    "chat.slash.command.env.description":
      "列出进程环境变量（凭据类变量会被隐去）。可选子串过滤：/env [<filter>]",
    "chat.slash.command.exit.description": "退出会话",
    "chat.slash.command.fork.description": "将当前会话分支到新文件",
    "chat.slash.command.goal.description": "管理持久化目标驱动（set/show/list/pause/…）",
    "chat.slash.command.help.description": "显示可用命令",
    "chat.slash.command.jobs.description": "列出当前聚焦的生物正在运行的作业",
    "chat.slash.command.model.description": "列出模型或切换：/model [name]",
    "chat.slash.command.module.description":
      "在运行时列出、查看、启用/停用或编辑模块选项（插件 + 工具 + 提供者原生工具）。/module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.persistent.description": "持久模式：持续工作到任务完成（on/off/status）",
    "chat.slash.command.plugin.description": "列出插件或切换启用/停用",
    "chat.slash.command.regen.description": "使用当前设置重新生成上一条助手回复",
    "chat.slash.command.repair-images.description": "检查缺失的历史图片并确认替换",
    "chat.slash.command.memory.description": "显示生物的记忆；加上名称只看一条笔记",
    "chat.slash.command.settings.description": "打开交互式设置面板（密钥、提供者、模型、MCP）",
    "chat.slash.command.skill.description": "列出 / 启用 / 停用 / 查看流程性技能",
    "chat.slash.command.spawn.description": "从配方派生新的生物（仅限特权焦点）",
    "chat.slash.command.start.description": "启动已停止的生物",
    "chat.slash.command.status.description": "显示生物/会话状态",
    "chat.slash.command.stop.description": "停止当前聚焦（或指定名称）的生物",
    "chat.slash.command.system_prompt.description": "显示生物当前生效的系统提示（只读）。",
    "chat.slash.command.tool_options.description":
      "查看或覆盖本会话的提供者原生工具选项（例如 /tool_options <tool> <option>=<value>）",
    "chat.slash.command.triggers.description": "列出生效中的触发器（只读）。",
    "chat.slash.command.unsent.description": "列出未发送的消息，或用 send／drop 发送或丢弃",
    "chat.slash.command.workspace.description": "显示或切换生物的工作目录：/workspace [<path>]",
    "settings.drive.registration.generic.description": "不透明规格的驱动，需手动提交终态提议。",
    "settings.drive.registration.goal.description": "持久目标推进策略。",
    "studio.starters.creatures.blank.label": "只聊天",
    "studio.starters.creatures.blank.summary": "不带工具的生物。给它设定性格和用途，之后再加模块。",
    "studio.starters.creatures.coder.label": "在文件夹里干活",
    "studio.starters.creatures.coder.summary":
      "在工作目录里读取、编辑和运行文件，还带一个负责探索的助手。",
    "studio.starters.creatures.researcher.label": "上网调研",
    "studio.starters.creatures.researcher.summary": "搜索并阅读网页，然后写出带来源的调研结果。",
    "studio.starters.inputs.blank.label": "从文件读取行",
    "studio.starters.inputs.blank.summary":
      "文件每追加一行，就作为一条消息发给生物；在选项里设置 path。",
    "studio.starters.outputs.blank.label": "追加到文件",
    "studio.starters.outputs.blank.summary": "把生物说的话写进文件，每轮一段；在选项里设置 path。",
    "studio.starters.outputs.webhook.label": "发送到 Webhook",
    "studio.starters.outputs.webhook.summary":
      "把生物说的话以 JSON 发送到一个 URL；在选项里设置 url。",
    "studio.starters.plugins.blank.label": "监视工具调用",
    "studio.starters.plugins.blank.summary":
      "在每次工具调用前后运行；这个示例记录每次调用和结果的长度。",
    "studio.starters.plugins.llm_note.label": "附加到每次模型调用",
    "studio.starters.plugins.llm_note.summary":
      "在每次模型调用前运行；这个示例追加一段模型每轮都会读到的备注。",
    "studio.starters.plugins.tool_guard.label": "拦截部分工具",
    "studio.starters.plugins.tool_guard.summary":
      "在工具调用执行前拦下它；模型会把拦截原因当作工具结果收到。",
    "studio.starters.subagents.blank.label": "查资料",
    "studio.starters.subagents.blank.summary": "生物把问题交给这个助手；它只读取和搜索，从不修改。",
    "studio.starters.subagents.editor.label": "做修改",
    "studio.starters.subagents.editor.summary": "生物把任务交给这个助手；它可以读取和编辑文件。",
    "studio.starters.tools.blank.label": "返回一个值",
    "studio.starters.tools.blank.summary":
      "模型带参数调用它，拿回一段文本。修改函数体来实现具体功能。",
    "studio.starters.tools.long_job.label": "运行长任务",
    "studio.starters.tools.long_job.summary": "在后台运行；生物继续工作，任务结束时会收到通知。",
    "studio.starters.tools.web_api.label": "调用 Web API",
    "studio.starters.tools.web_api.summary": "通过 HTTP 请求一个 URL，把响应内容交给模型。",
    "studio.starters.tools.workspace_file.label": "操作工作区",
    "studio.starters.tools.workspace_file.summary": "拿到生物的上下文，路径按它的工作目录解析。",
    "studio.starters.triggers.blank.label": "定时唤醒",
    "studio.starters.triggers.blank.summary":
      "每隔几秒用它的提示词唤醒生物；在选项里设置 interval。",
    "studio.starters.triggers.file_change.label": "文件变化时唤醒",
    "studio.starters.triggers.file_change.summary":
      "轮询一个文件，文件被修改时唤醒生物；在选项里设置 path。",
  },
  ja: {
    "chat.slash.command.branch.description":
      "ターンの使用中のブランチを一覧・切り替え（regen / edit で生まれた別案）",
    "chat.slash.command.btw.description":
      "今のコンテキストについて別の会話で質問（--continue/--open/--stop JOB_ID）",
    "chat.slash.command.channels.description":
      "フォーカス中のクリーチャーが参加するチャンネルを一覧",
    "chat.slash.command.clear.description":
      "会話のコンテキストを消去（履歴はセッションに残ります）",
    "chat.slash.command.compact.description": "会話のコンテキストを今すぐ圧縮",
    "chat.slash.command.drives.description":
      "ドライブの記録を表示・管理（list/show/create/pause/…）",
    "chat.slash.command.edit.description": "前のユーザーメッセージを編集し、そこから再実行",
    "chat.slash.command.env.description":
      "プロセスの環境変数を一覧（認証情報は伏せます）。絞り込み：/env [<filter>]",
    "chat.slash.command.exit.description": "セッションを終了",
    "chat.slash.command.fork.description": "今のセッションを新しいファイルに分岐",
    "chat.slash.command.goal.description": "持続する目標ドライブを管理（set/show/list/pause/…）",
    "chat.slash.command.help.description": "使えるコマンドを表示",
    "chat.slash.command.jobs.description": "フォーカス中のクリーチャーの実行中ジョブを一覧",
    "chat.slash.command.model.description": "モデルを一覧・切り替え：/model [name]",
    "chat.slash.command.module.description":
      "モジュールの設定を実行中に一覧・確認・有効化／無効化・編集（プラグイン、ツール、プロバイダー標準ツール）。/module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.persistent.description":
      "継続モード：タスクが終わるまで作業を続ける（on/off/status）",
    "chat.slash.command.plugin.description": "プラグインを一覧、または有効／無効を切り替え",
    "chat.slash.command.regen.description": "今の設定で直前の回答を再生成",
    "chat.slash.command.repair-images.description": "履歴で欠けている画像を確認し、差し替えを確定",
    "chat.slash.command.memory.description":
      "クリーチャーのメモリを表示。名前を付けるとそのノートだけ",
    "chat.slash.command.settings.description":
      "対話式の設定を開く（キー、プロバイダー、モデル、MCP）",
    "chat.slash.command.skill.description": "手順スキルを一覧・有効化・無効化・表示",
    "chat.slash.command.spawn.description":
      "レシピから新しいクリーチャーを作成（特権ノードにフォーカス中のみ）",
    "chat.slash.command.start.description": "停止中のクリーチャーを開始",
    "chat.slash.command.status.description": "クリーチャー／セッションの状態を表示",
    "chat.slash.command.stop.description": "フォーカス中（または指定した）クリーチャーを停止",
    "chat.slash.command.system_prompt.description":
      "クリーチャーの現在のシステムプロンプトを表示（読み取り専用）。",
    "chat.slash.command.tool_options.description":
      "このセッションのプロバイダー標準ツールの設定を確認・上書き（例：/tool_options <tool> <option>=<value>）",
    "chat.slash.command.triggers.description": "有効なトリガーを一覧（読み取り専用）。",
    "chat.slash.command.unsent.description": "未送信メッセージを一覧。send / drop で送信または破棄",
    "chat.slash.command.workspace.description":
      "クリーチャーの作業ディレクトリを表示・切り替え：/workspace [<path>]",
    "settings.drive.registration.generic.description":
      "自由形式のドライブ。終了の提案は手動で行います。",
    "settings.drive.registration.goal.description": "長く続く目標を追い続ける方針。",
    "studio.starters.creatures.blank.label": "会話だけ",
    "studio.starters.creatures.blank.summary":
      "ツールなしのクリーチャー。性格と目的を決めて、モジュールは後から追加できます。",
    "studio.starters.creatures.coder.label": "フォルダーで作業",
    "studio.starters.creatures.coder.summary":
      "作業ディレクトリのファイルを読み、編集し、実行します。探索役のヘルパー付き。",
    "studio.starters.creatures.researcher.label": "ウェブで調査",
    "studio.starters.creatures.researcher.summary":
      "ウェブページを検索して読み、出典付きで調査結果をまとめます。",
    "studio.starters.inputs.blank.label": "ファイルから行を読む",
    "studio.starters.inputs.blank.summary":
      "ファイルに 1 行追加されるたびに、メッセージとしてクリーチャーに送ります。オプションで path を指定します。",
    "studio.starters.outputs.blank.label": "ファイルに追記",
    "studio.starters.outputs.blank.summary":
      "クリーチャーの発言をターンごとにファイルへ書き出します。オプションで path を指定します。",
    "studio.starters.outputs.webhook.label": "Webhook に送信",
    "studio.starters.outputs.webhook.summary":
      "クリーチャーの発言を JSON で URL に送ります。オプションで url を指定します。",
    "studio.starters.plugins.blank.label": "ツール呼び出しを監視",
    "studio.starters.plugins.blank.summary":
      "ツール呼び出しの前後に実行されます。この例は各呼び出しと結果の長さを記録します。",
    "studio.starters.plugins.llm_note.label": "モデル呼び出しごとに追記",
    "studio.starters.plugins.llm_note.summary":
      "モデル呼び出しの前に実行されます。この例は、モデルが毎ターン読むメモを追加します。",
    "studio.starters.plugins.tool_guard.label": "一部のツールを止める",
    "studio.starters.plugins.tool_guard.summary":
      "ツール呼び出しを実行前に止めます。モデルは理由をツールの結果として受け取ります。",
    "studio.starters.subagents.blank.label": "調べもの",
    "studio.starters.subagents.blank.summary":
      "クリーチャーが質問を任せるヘルパー。読み取りと検索だけで、変更はしません。",
    "studio.starters.subagents.editor.label": "変更を加える",
    "studio.starters.subagents.editor.summary":
      "クリーチャーが作業を任せるヘルパー。ファイルの読み取りと編集ができます。",
    "studio.starters.tools.blank.label": "値を返す",
    "studio.starters.tools.blank.summary":
      "モデルが引数付きで呼び出し、テキストを受け取ります。関数の本体を書き換えて使います。",
    "studio.starters.tools.long_job.label": "時間のかかる処理を実行",
    "studio.starters.tools.long_job.summary":
      "バックグラウンドで実行します。クリーチャーは作業を続け、終わると通知を受けます。",
    "studio.starters.tools.web_api.label": "Web API を呼び出す",
    "studio.starters.tools.web_api.summary":
      "URL に HTTP リクエストを送り、応答の内容をモデルに渡します。",
    "studio.starters.tools.workspace_file.label": "作業フォルダーで動く",
    "studio.starters.tools.workspace_file.summary":
      "クリーチャーのコンテキストを受け取り、パスはその作業ディレクトリから解決します。",
    "studio.starters.triggers.blank.label": "定期的に起こす",
    "studio.starters.triggers.blank.summary":
      "数秒ごとに、そのプロンプトでクリーチャーを起こします。オプションで interval を指定します。",
    "studio.starters.triggers.file_change.label": "ファイルの変更で起こす",
    "studio.starters.triggers.file_change.summary":
      "ファイルを監視し、変更されるとクリーチャーを起こします。オプションで path を指定します。",
  },
  de: {
    "chat.slash.command.branch.description":
      "Zweige einer Runde anzeigen oder wechseln (Alternativen aus regen / edit)",
    "chat.slash.command.btw.description":
      "Nebenfrage zum aktuellen Kontext stellen; --continue/--open/--stop JOB_ID",
    "chat.slash.command.channels.description": "Kanäle der ausgewählten Kreatur auflisten",
    "chat.slash.command.clear.description":
      "Gesprächskontext leeren (der Verlauf bleibt in der Sitzung)",
    "chat.slash.command.compact.description": "Gesprächskontext jetzt verdichten",
    "chat.slash.command.drives.description":
      "Drives ansehen und verwalten (list/show/create/pause/…)",
    "chat.slash.command.edit.description":
      "Eine frühere Nachricht bearbeiten und ab dort neu ausführen",
    "chat.slash.command.env.description":
      "Umgebungsvariablen des Prozesses auflisten (Zugangsdaten verdeckt). Filter: /env [<filter>]",
    "chat.slash.command.exit.description": "Sitzung beenden",
    "chat.slash.command.fork.description": "Aktuelle Sitzung in eine neue Datei abzweigen",
    "chat.slash.command.goal.description":
      "Dauerhafte Ziel-Drives verwalten (set/show/list/pause/…)",
    "chat.slash.command.help.description": "Verfügbare Befehle anzeigen",
    "chat.slash.command.jobs.description": "Laufende Aufgaben der ausgewählten Kreatur auflisten",
    "chat.slash.command.model.description": "Modelle auflisten oder wechseln: /model [name]",
    "chat.slash.command.module.description":
      "Moduloptionen zur Laufzeit auflisten, ansehen, ein-/ausschalten oder bearbeiten (Plugins, Werkzeuge, Anbieter-Werkzeuge). /module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.persistent.description":
      "Dauermodus: arbeitet weiter, bis die Aufgabe erledigt ist (on/off/status)",
    "chat.slash.command.plugin.description": "Plugins auflisten oder ein-/ausschalten",
    "chat.slash.command.regen.description":
      "Letzte Antwort mit den aktuellen Einstellungen neu erzeugen",
    "chat.slash.command.repair-images.description":
      "Fehlende Bilder im Verlauf prüfen und den Ersatz bestätigen",
    "chat.slash.command.memory.description":
      "Gedächtnis der Kreatur anzeigen; mit einem Namen nur diese Notiz",
    "chat.slash.command.settings.description":
      "Interaktive Einstellungen öffnen (Schlüssel, Anbieter, Modelle, MCP)",
    "chat.slash.command.skill.description": "Skills auflisten, ein-/ausschalten oder ansehen",
    "chat.slash.command.spawn.description":
      "Neue Kreatur aus einem Rezept erzeugen (nur bei privilegierter Auswahl)",
    "chat.slash.command.start.description": "Eine gestoppte Kreatur starten",
    "chat.slash.command.status.description": "Status von Kreatur und Sitzung anzeigen",
    "chat.slash.command.stop.description": "Die ausgewählte (oder genannte) Kreatur stoppen",
    "chat.slash.command.system_prompt.description":
      "Den geltenden System-Prompt der Kreatur anzeigen (nur lesen).",
    "chat.slash.command.tool_options.description":
      "Optionen der Anbieter-Werkzeuge für diese Sitzung ansehen oder überschreiben (z. B. /tool_options <tool> <option>=<value>)",
    "chat.slash.command.triggers.description": "Aktive Trigger auflisten (nur lesen).",
    "chat.slash.command.unsent.description":
      "Nicht gesendete Nachrichten auflisten; mit send / drop senden oder verwerfen",
    "chat.slash.command.workspace.description":
      "Arbeitsordner der Kreatur anzeigen oder wechseln: /workspace [<path>]",
    "settings.drive.registration.generic.description":
      "Drive mit freiem Inhalt; das Ende wird von Hand vorgeschlagen.",
    "settings.drive.registration.goal.description": "Verfolgt ein dauerhaftes Ziel.",
    "studio.starters.creatures.blank.label": "Nur chatten",
    "studio.starters.creatures.blank.summary":
      "Eine Kreatur ohne Werkzeuge. Gib ihr Charakter und Zweck; Module kommen später dazu.",
    "studio.starters.creatures.coder.label": "In einem Ordner arbeiten",
    "studio.starters.creatures.coder.summary":
      "Liest, bearbeitet und startet Dateien im Arbeitsordner, mit einem Helfer zum Erkunden.",
    "studio.starters.creatures.researcher.label": "Im Web recherchieren",
    "studio.starters.creatures.researcher.summary":
      "Sucht und liest Webseiten und schreibt die Ergebnisse mit Quellen auf.",
    "studio.starters.inputs.blank.label": "Zeilen aus einer Datei lesen",
    "studio.starters.inputs.blank.summary":
      "Jede neue Zeile der Datei geht als Nachricht an die Kreatur; lege path in den Optionen fest.",
    "studio.starters.outputs.blank.label": "An eine Datei anhängen",
    "studio.starters.outputs.blank.summary":
      "Schreibt in eine Datei, was die Kreatur sagt, ein Absatz je Runde; lege path in den Optionen fest.",
    "studio.starters.outputs.webhook.label": "An einen Webhook senden",
    "studio.starters.outputs.webhook.summary":
      "Sendet als JSON an eine URL, was die Kreatur sagt; lege url in den Optionen fest.",
    "studio.starters.plugins.blank.label": "Werkzeugaufrufe beobachten",
    "studio.starters.plugins.blank.summary":
      "Läuft vor und nach jedem Werkzeugaufruf; das Beispiel protokolliert Aufruf und Länge des Ergebnisses.",
    "studio.starters.plugins.llm_note.label": "Jeden Modellaufruf ergänzen",
    "studio.starters.plugins.llm_note.summary":
      "Läuft vor jedem Modellaufruf; das Beispiel hängt eine Notiz an, die das Modell in jeder Runde liest.",
    "studio.starters.plugins.tool_guard.label": "Einige Werkzeuge sperren",
    "studio.starters.plugins.tool_guard.summary":
      "Hält einen Werkzeugaufruf an, bevor er läuft; das Modell bekommt den Grund als Ergebnis.",
    "studio.starters.subagents.blank.label": "Etwas nachschlagen",
    "studio.starters.subagents.blank.summary":
      "Die Kreatur gibt diesem Helfer eine Frage; er liest und sucht nur und ändert nie etwas.",
    "studio.starters.subagents.editor.label": "Änderungen machen",
    "studio.starters.subagents.editor.summary":
      "Die Kreatur gibt diesem Helfer eine Aufgabe; er kann Dateien lesen und bearbeiten.",
    "studio.starters.tools.blank.label": "Einen Wert zurückgeben",
    "studio.starters.tools.blank.summary":
      "Das Modell ruft es mit Argumenten auf und bekommt Text zurück. Ändere den Funktionsrumpf für deine Aufgabe.",
    "studio.starters.tools.long_job.label": "Eine lange Aufgabe ausführen",
    "studio.starters.tools.long_job.summary":
      "Läuft im Hintergrund; die Kreatur arbeitet weiter und erfährt, wenn es fertig ist.",
    "studio.starters.tools.web_api.label": "Eine Web-API aufrufen",
    "studio.starters.tools.web_api.summary":
      "Fragt eine URL per HTTP ab und gibt dem Modell den Inhalt der Antwort.",
    "studio.starters.tools.workspace_file.label": "Im Arbeitsordner arbeiten",
    "studio.starters.tools.workspace_file.summary":
      "Bekommt den Kontext der Kreatur; Pfade gelten ab ihrem Arbeitsordner.",
    "studio.starters.triggers.blank.label": "Regelmäßig wecken",
    "studio.starters.triggers.blank.summary":
      "Weckt die Kreatur alle paar Sekunden mit seinem Prompt; lege interval in den Optionen fest.",
    "studio.starters.triggers.file_change.label": "Bei Dateiänderung wecken",
    "studio.starters.triggers.file_change.summary":
      "Prüft eine Datei und weckt die Kreatur, wenn sie sich ändert; lege path in den Optionen fest.",
  },
  ko: {
    "chat.slash.command.branch.description":
      "턴의 현재 브랜치를 나열하거나 전환(regen / edit로 생긴 대안)",
    "chat.slash.command.btw.description":
      "현재 컨텍스트로 곁가지 질문하기, --continue/--open/--stop JOB_ID",
    "chat.slash.command.channels.description": "포커스된 크리처가 참여하는 채널 나열",
    "chat.slash.command.clear.description": "대화 컨텍스트 지우기(기록은 세션에 남습니다)",
    "chat.slash.command.compact.description": "대화 컨텍스트를 지금 압축",
    "chat.slash.command.drives.description": "드라이브 기록 보기 및 관리(list/show/create/pause/…)",
    "chat.slash.command.edit.description": "이전 사용자 메시지를 편집하고 그 지점부터 다시 실행",
    "chat.slash.command.env.description":
      "프로세스 환경 변수 나열(자격 증명은 가림). 필터: /env [<filter>]",
    "chat.slash.command.exit.description": "세션 종료",
    "chat.slash.command.fork.description": "현재 세션을 새 파일로 분기",
    "chat.slash.command.goal.description": "지속되는 목표 드라이브 관리(set/show/list/pause/…)",
    "chat.slash.command.help.description": "사용할 수 있는 명령 표시",
    "chat.slash.command.jobs.description": "포커스된 크리처의 실행 중인 작업 나열",
    "chat.slash.command.model.description": "모델 나열 또는 전환: /model [name]",
    "chat.slash.command.module.description":
      "실행 중 모듈 옵션 나열, 확인, 켜기/끄기, 편집(플러그인 + 도구 + 제공자 기본 도구). /module enable|disable|set|edit|reset <name> …",
    "chat.slash.command.persistent.description":
      "지속 모드: 작업이 끝날 때까지 계속 진행(on/off/status)",
    "chat.slash.command.plugin.description": "플러그인 나열 또는 켜기/끄기",
    "chat.slash.command.regen.description": "현재 설정으로 마지막 답변 다시 생성",
    "chat.slash.command.repair-images.description": "기록에서 누락된 이미지를 확인하고 교체 승인",
    "chat.slash.command.memory.description": "크리처의 메모리 표시. 이름을 붙이면 노트 하나만 표시",
    "chat.slash.command.settings.description": "대화형 설정 열기(키, 제공자, 모델, MCP)",
    "chat.slash.command.skill.description": "절차 스킬 나열, 켜기, 끄기, 보기",
    "chat.slash.command.spawn.description": "레시피로 새 크리처 생성(특권 노드에 포커스했을 때만)",
    "chat.slash.command.start.description": "중지된 크리처 시작",
    "chat.slash.command.status.description": "크리처/세션 상태 표시",
    "chat.slash.command.stop.description": "포커스된(또는 지정한) 크리처 중지",
    "chat.slash.command.system_prompt.description":
      "크리처의 현재 시스템 프롬프트 표시(읽기 전용).",
    "chat.slash.command.tool_options.description":
      "이 세션의 제공자 기본 도구 옵션 확인 또는 재정의(예: /tool_options <tool> <option>=<value>)",
    "chat.slash.command.triggers.description": "활성 트리거 나열(읽기 전용).",
    "chat.slash.command.unsent.description":
      "보내지 않은 메시지 나열, send / drop으로 보내거나 버리기",
    "chat.slash.command.workspace.description":
      "크리처의 작업 디렉터리 표시 또는 전환: /workspace [<path>]",
    "settings.drive.registration.generic.description":
      "자유 형식 드라이브. 종료 제안은 수동으로 제출합니다.",
    "settings.drive.registration.goal.description": "오래 지속되는 목표를 추진하는 정책.",
    "studio.starters.creatures.blank.label": "대화만",
    "studio.starters.creatures.blank.summary":
      "도구가 없는 크리처입니다. 성격과 목적을 정하고 모듈은 나중에 추가하세요.",
    "studio.starters.creatures.coder.label": "폴더에서 작업",
    "studio.starters.creatures.coder.summary":
      "작업 디렉터리의 파일을 읽고 편집하고 실행하며, 탐색용 도우미가 있습니다.",
    "studio.starters.creatures.researcher.label": "웹 조사",
    "studio.starters.creatures.researcher.summary":
      "웹 페이지를 검색해 읽고 출처와 함께 조사 결과를 작성합니다.",
    "studio.starters.inputs.blank.label": "파일에서 줄 읽기",
    "studio.starters.inputs.blank.summary":
      "파일에 줄이 추가될 때마다 크리처에게 메시지로 보냅니다. 옵션에서 path를 설정하세요.",
    "studio.starters.outputs.blank.label": "파일에 추가",
    "studio.starters.outputs.blank.summary":
      "크리처의 말을 턴마다 한 단락씩 파일에 씁니다. 옵션에서 path를 설정하세요.",
    "studio.starters.outputs.webhook.label": "Webhook으로 보내기",
    "studio.starters.outputs.webhook.summary":
      "크리처의 말을 JSON으로 URL에 보냅니다. 옵션에서 url을 설정하세요.",
    "studio.starters.plugins.blank.label": "도구 호출 지켜보기",
    "studio.starters.plugins.blank.summary":
      "도구 호출 전후에 실행됩니다. 이 예제는 각 호출과 결과의 길이를 기록합니다.",
    "studio.starters.plugins.llm_note.label": "모델 호출마다 덧붙이기",
    "studio.starters.plugins.llm_note.summary":
      "모델 호출 전에 실행됩니다. 이 예제는 모델이 매 턴 읽는 메모를 덧붙입니다.",
    "studio.starters.plugins.tool_guard.label": "일부 도구 막기",
    "studio.starters.plugins.tool_guard.summary":
      "도구 호출을 실행 전에 막습니다. 모델은 그 이유를 도구 결과로 받습니다.",
    "studio.starters.subagents.blank.label": "자료 찾기",
    "studio.starters.subagents.blank.summary":
      "크리처가 질문을 맡기는 도우미입니다. 읽고 검색만 하며 바꾸지 않습니다.",
    "studio.starters.subagents.editor.label": "변경하기",
    "studio.starters.subagents.editor.summary":
      "크리처가 작업을 맡기는 도우미입니다. 파일을 읽고 편집할 수 있습니다.",
    "studio.starters.tools.blank.label": "값 반환",
    "studio.starters.tools.blank.summary":
      "모델이 인수와 함께 호출하고 텍스트를 돌려받습니다. 함수 본문을 바꿔 기능을 만드세요.",
    "studio.starters.tools.long_job.label": "오래 걸리는 작업 실행",
    "studio.starters.tools.long_job.summary":
      "백그라운드에서 실행됩니다. 크리처는 계속 일하고 끝나면 알림을 받습니다.",
    "studio.starters.tools.web_api.label": "웹 API 호출",
    "studio.starters.tools.web_api.summary": "URL에 HTTP로 요청하고 응답 내용을 모델에 전달합니다.",
    "studio.starters.tools.workspace_file.label": "작업 공간 다루기",
    "studio.starters.tools.workspace_file.summary":
      "크리처의 컨텍스트를 받아 작업 디렉터리를 기준으로 경로를 해석합니다.",
    "studio.starters.triggers.blank.label": "주기적으로 깨우기",
    "studio.starters.triggers.blank.summary":
      "몇 초마다 해당 프롬프트로 크리처를 깨웁니다. 옵션에서 interval을 설정하세요.",
    "studio.starters.triggers.file_change.label": "파일이 바뀌면 깨우기",
    "studio.starters.triggers.file_change.summary":
      "파일을 확인하다가 바뀌면 크리처를 깨웁니다. 옵션에서 path를 설정하세요.",
  },
}
