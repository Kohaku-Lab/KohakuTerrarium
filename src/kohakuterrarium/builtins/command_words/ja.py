"""The answers of the slash commands in Japanese."""

WORDS = {
    # The end of a session
    "Session saved. To resume:": "セッションを保存しました。再開するには：",
    'Session "{title}" saved. To resume:': "セッション「{title}」を保存しました。再開するには：",
    # Shared
    "{n} message": "メッセージ {n} 件",
    "{n} messages": "メッセージ {n} 件",
    "Usage: {line}": "使い方：{line}",
    "Unknown command: /{name}": "不明なコマンド：/{name}",
    "Your account is limited on this server and cannot run /{name}.": (
        "このサーバーではアカウントが制限されており、/{name} は実行できません。"
    ),
    "There is no creature here.": "ここには対象のクリーチャーがありません。",
    "no creature here": "ここには対象のクリーチャーがありません",
    "no focused creature": "フォーカス中のクリーチャーがありません",
    "No creature selected": "クリーチャーが選ばれていません",
    "unknown creature: {name}": "不明なクリーチャー：{name}",
    "There is no creature here, or no saved session.": "クリーチャーまたは保存されたセッションがありません。",
    "Failed to parse arguments: {error}": "引数を読み取れません：{error}",
    "Working directory: {path}": "作業フォルダー：{path}",
    "enabled": "有効",
    "disabled": "無効",
    "running": "実行中",
    "stopped": "停止中",
    "yes": "はい",
    "no": "いいえ",
    "status": "状態",
    # What each command does
    "List or switch the live branch of a turn (regen / edit alternatives)": (
        "ターンの使用中の分岐を一覧・切り替え（regen / edit で生まれた別案）"
    ),
    "List channels the focused creature participates in": (
        "フォーカス中のクリーチャーが参加するチャンネルを一覧"
    ),
    "Clear conversation context (history preserved in session)": (
        "会話のコンテキストを消去（履歴はセッションに残ります）"
    ),
    "Compact conversation context now": "会話のコンテキストを今すぐ圧縮",
    "Inspect + manage Drive records (list/show/create/pause/…)": (
        "ドライブの記録を表示・管理（list/show/create/pause/…）"
    ),
    "Edit a past user message and re-run from it": "前のユーザーメッセージを編集し、そこから再実行",
    "List process environment variables (credential keys redacted). Optional substring filter: /env [<filter>]": (
        "プロセスの環境変数を一覧（認証情報は伏せます）。絞り込み：/env [<filter>]"
    ),
    "Exit the session": "セッションを終了",
    "Fork the current session into a new file": "今のセッションを新しいファイルに分岐",
    "Show available commands": "使えるコマンドを表示",
    "List running jobs for the focused creature": "フォーカス中のクリーチャーの実行中ジョブを一覧",
    "Show or change the memory: [name] | set <name> <text> | share <name> | keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | from <project>": (
        "メモリを表示・変更：[名前] | set <名前> <内容> | share <名前> | keep <名前> | here <名前> | delete <名前> | before <名前> | back <名前> [番号] | clear | from <プロジェクト>"
    ),
    "<name>": "<名前>",
    "<text>": "<内容>",
    "List, inspect, turn on/off, or edit module options at runtime (plugins + tools + provider-native tools). /module enable|disable|set|edit|reset <name> …": (
        "モジュールの設定を実行中に一覧・確認・有効化／無効化・編集（プラグイン、ツール、プロバイダー標準ツール）。/module enable|disable|set|edit|reset <name> …"
    ),
    "List plugins or toggle enable/disable": "プラグインを一覧、または有効／無効を切り替え",
    "Regenerate the last assistant response with current settings": (
        "今の設定で直前の回答を再生成"
    ),
    "Inspect missing historical images and confirm their replacement": (
        "履歴で欠けている画像を確認し、差し替えを確定"
    ),
    "Open the interactive settings overlay (keys, providers, models, MCP)": (
        "対話式の設定を開く（キー、プロバイダー、モデル、MCP）"
    ),
    "List / enable / disable / show procedural skills": "手順スキルを一覧・有効化・無効化・表示",
    "Spawn a new creature from a recipe (privileged focus only)": (
        "レシピから新しいクリーチャーを作成（特権ノードにフォーカス中のみ）"
    ),
    "Start a stopped creature": "停止中のクリーチャーを開始",
    "Show the status of the creature and its session": "クリーチャーとセッションの状態を表示",
    "Stop the focused (or named) creature": "フォーカス中（または指定した）クリーチャーを停止",
    "Show the creature's current effective system prompt (read-only).": (
        "クリーチャーの現在のシステムプロンプトを表示（読み取り専用）。"
    ),
    "View or override provider-native tool options for this session (e.g. /tool_options <tool> <option>=<value>)": (
        "このセッションのプロバイダー標準ツールの設定を確認・上書き（例：/tool_options <tool> <option>=<value>）"
    ),
    "Show what wakes the creature, or tell it something at set times: every 30m <text> | hourly 15 <text> | daily 09:00 <text> | when charging: <text> | remove <number>": "クリーチャーを起こすものを表示、または決まった時刻に伝える：every 30m <文> | hourly 15 <文> | daily 09:00 <文> | when charging: <文> | remove <番号>",
    "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]": (
        "未送信のメッセージ：一覧、send [NUMBER] で送信、drop [NUMBER] で破棄"
    ),
    "Show or switch the creature's working directory: /workspace [<path>]": (
        "クリーチャーの作業フォルダーを表示・切り替え：/workspace [<path>]"
    ),
    "Manage drives with a goal (set/show/list/pause/…)": "目標のあるドライブを管理（set/show/list/pause/…）",
    "Desktops of the creatures: list, reset, delete <id>": (
        "クリーチャーのデスクトップ：list、reset、delete <id>"
    ),
    "Persistent mode: keep working until the task is done (on/off/status)": (
        "継続モード：タスクが終わるまで作業を続ける（on/off/status）"
    ),
    # /branch, /regen, /edit, /fork
    "No branches recorded yet.": "まだ分岐はありません。",
    "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}": (
        "ターン {turn} 編集 {n}/{count}：分岐 {branches} — {preview!r}"
    ),
    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})": (
        "ターン {turn} 再生成 1..{count}：分岐 {branches}（最新：{latest}）"
    ),
    "No multi-branch turns yet — every turn has a single live response.": (
        "複数の分岐を持つターンはまだありません。どのターンも回答は 1 つです。"
    ),
    "Turns with alternatives:": "別案のあるターン：",
    "Use '/branch <turn> <branch_id>' to switch.": (
        "/branch <turn> <branch_id> で切り替えます。"
    ),
    "Switched every turn back to its latest branch ({messages}).": (
        "すべてのターンを最新の分岐に戻しました（{messages}）。"
    ),
    "turn_index and branch_id must be integers.": (
        "turn_index と branch_id は整数で指定してください。"
    ),
    "Turn {turn} has no recorded events.": "ターン {turn} には記録がありません。",
    "Turn {turn} has no branch {branch}. Available: {branches}": (
        "ターン {turn} に分岐 {branch} はありません。選べるもの：{branches}"
    ),
    "Switched turn {turn} → branch {branch} ({messages} live).": (
        "ターン {turn} を切り替えました → 分岐 {branch}（現在 {messages}）。"
    ),
    "Regenerating last response...": "直前の回答を再生成しています…",
    "Index {index} out of range (conversation has {messages})": (
        "番号 {index} は範囲外です（会話には{messages}）"
    ),
    "Edited message {index} and re-running...": "メッセージ {index} を編集し、再実行しています…",
    "No events to fork from.": "分岐できる内容がまだありません。",
    "Fork failed: {error}": "分岐できませんでした：{error}",
    "Forked at event {event} → {path}\nResume with: kt resume {path}": (
        "イベント {event} で分岐しました → {path}\n再開：kt resume {path}"
    ),
    "Not in the fork: {names}. It says why.": (
        "分岐にいないもの：{names}。理由は分岐の中にあります。"
    ),
    # /btw, /channels, /jobs
    "Ask something beside the conversation; --continue QUESTION, --more, --open and --stop go on with the newest one": "会話の横で別のことを質問；--continue 質問、--more、--open、--stop は最新のものに続けます",
    '"{title}" is asked beside the conversation. /btw --open shows it.': "「{title}」を横で質問しました。/btw --open で表示します。",
    '"{title}" goes on beside the conversation.': "「{title}」を横で続けます。",
    "Asked here, the newest first; every command also takes one of the IDs:": "ここで質問したもの（新しい順）。どのコマンドにも ID を付けられます：",
    "Nothing was asked with /btw here yet": "ここではまだ /btw で質問していません",
    "{command} allows more and takes the question up again.": "{command} で上限を上げ、この質問を続けられます。",
    "Context forks and /btw are disabled (fork_enabled: false)": "コンテキストのフォークと /btw は無効です（fork_enabled: false）",
    "The fork sub-agent is unavailable": "fork サブエージェントがありません",
    "Not a /btw conversation": "/btw の会話ではありません",
    "Side conversation not found for this creature": "このクリーチャーにそのサイド会話はありません",
    "Side conversation has no saved context": "このサイド会話の内容は保存されていません",
    "Side conversation is still running; wait or stop it before following up": "サイド会話はまだ回答中です。待つか停止してから続けて質問してください",
    "Side conversation stopped": "サイド会話を停止しました",
    "Side conversation is not running": "サイド会話は実行中ではありません",
    "A follow-up question is required": "続きの質問を書いてください",
    "{name}: no channels (single-creature setup?)": (
        "{name}：チャンネルなし（クリーチャーは 1 体だけ？）"
    ),
    "Channels for {name}:": "{name} のチャンネル：",
    "listen: {channels}": "受信：{channels}",
    "send:   {channels}": "送信：{channels}",
    "No jobs (executor unavailable)": "ジョブなし（実行機能が使えません）",
    "could not read jobs: {error}": "ジョブを読み取れません：{error}",
    "No running jobs": "実行中のジョブはありません",
    "Running jobs:": "実行中のジョブ：",
    # /clear, /compact, /status
    "Clear {messages}?": "{messages}を消去しますか？",
    "Clear {messages} from conversation context?\nChat history will be preserved in the session log.": (
        "会話のコンテキストから{messages}を消去しますか？\n履歴はセッションに残ります。"
    ),
    "Conversation cleared ({messages} removed from context).": (
        "会話を消去しました（コンテキストから{messages}を削除）。"
    ),
    "Context cleared": "コンテキストを消去しました",
    "Compaction not configured.": "圧縮は設定されていません。",
    "Compaction already in progress.": "すでに圧縮中です。",
    "Compaction already in progress": "すでに圧縮中です",
    "Cannot compact: this creature has no controller.": (
        "圧縮できません。このクリーチャーにはコントローラーがありません。"
    ),
    "Compaction unavailable": "圧縮できません",
    "Nothing to compact yet — the conversation is too short.": (
        "まだ圧縮するものがありません。会話が短すぎます。"
    ),
    "Nothing to compact": "圧縮するものがありません",
    "Compaction ignored because another compact job is running.": (
        "別の圧縮が進行中のため、何もしませんでした。"
    ),
    "Compaction already running": "すでに圧縮中です",
    "Compaction was not triggered.": "圧縮は始まりませんでした。",
    "Compaction not triggered": "圧縮は始まりませんでした",
    "Compaction triggered.": "圧縮を開始しました。",
    "Context compaction started": "コンテキストの圧縮を開始しました",
    "Agent Status": "クリーチャーの状態",
    "Agent": "クリーチャー",
    "Model": "モデル",
    "Messages": "メッセージ",
    "Tools": "ツール",
    "Running jobs": "実行中ジョブ",
    "Compacting": "圧縮中",
    # /env, /exit, /workspace, /settings, /system_prompt
    "No matching variables.": "一致する変数はありません。",
    "No environment variables visible.": "表示できる環境変数はありません。",
    "Environment ({n} vars):": "環境変数（{n} 個）：",
    "There is no terminal to leave here. The session runs on the server and goes on when you close this page; stop it from the session list.": (
        "ここには終了するターミナルがありません。セッションはサーバーで動いており、このページを閉じても続きます。止めるにはセッション一覧から操作してください。"
    ),
    "Exiting session.": "セッションを終了します。",
    "Are you sure you want to exit this session?": "このセッションを終了しますか？",
    "The working folder of this creature cannot be switched.": "このクリーチャーは作業フォルダーを扱えません。",
    "Working directory → {path}": "作業フォルダー → {path}",
    "The settings overlay needs a terminal. Here, open the Settings page of the app.": (
        "この設定画面にはターミナルが必要です。ここではアプリの設定ページを開いてください。"
    ),
    "Settings overlay is only available in the Rich CLI.\nUse `kt config` from the shell for the same changes, or\nedit {files} directly.": (
        "設定画面は Rich CLI でだけ使えます。\n同じ変更はシェルの `kt config` でできます。\n{files} を直接編集してもかまいません。"
    ),
    "Settings overlay unavailable in this frontend": "この画面では設定を開けません",
    "This creature does not expose get_system_prompt.": (
        "このクリーチャーには get_system_prompt がありません。"
    ),
    "Failed to read system prompt: {error}": "システムプロンプトを読み取れません：{error}",
    "(system prompt is empty)": "（システムプロンプトは空です）",
    "The model was told about these parts along with its messages. They become part of the system prompt with the next compaction: {parts}": (
        "モデルは次の部分をメッセージに添えて知らされています。次の圧縮で、送信されるプロンプト自体に入ります：{parts}"
    ),
    # /help
    "Available commands:": "使えるコマンド：",
    "Commands": "コマンド",
    "(aliases: {names})": "（別名：{names}）",
    "Keyboard shortcuts:": "キーボードショートカット：",
    "Submit message": "メッセージを送信",
    "Insert newline": "改行を入れる",
    "Go on in a new line": "次の行に続ける",
    "Move in the input (at its start or end: through the history)": "入力内を移動（端では履歴へ）",
    "Force prev / next in history": "履歴の前／次へ",
    "Reverse-incremental history search": "履歴をさかのぼって検索",
    "Start / end of line": "行頭／行末",
    "Delete previous word": "前の単語を削除",
    "Cut to end / start of line": "行末／行頭まで切り取り",
    "Paste what was cut last": "切り取った文字を貼り付け",
    "Interrupt the running creature": "実行中のクリーチャーを中断",
    "Clear input, or Ctrl+C again to interrupt": "入力を消去。もう一度 Ctrl+C で中断",
    "Quit": "終了",
    "Clear the screen": "画面を消去",
    "Expand/collapse the most recent tool block": "直近のツールブロックを開く／閉じる",
    "Send the running tool to background": "実行中のツールをバックグラウンドへ",
    "Cancel the most recent backgrounded tool": "直近のバックグラウンドのツールをキャンセル",
    "Open slash-command hint bar (try /model, /help, /exit)": (
        "スラッシュコマンドの候補を開く（/model、/help、/exit など）"
    ),
    "(completer) insert a file reference": "（補完）ファイル参照を挿入",
    "TUI shortcuts:": "TUI のショートカット：",
    "Open module manager": "モジュール管理を開く",
    "Open model picker": "モデル選択を開く",
    "Open Drive panel": "ドライブのパネルを開く",
    "Interrupt, or close a modal": "中断、またはダイアログを閉じる",
    "Rich CLI model picker (opens on `/model` with no args):": (
        "Rich CLI のモデル選択（引数なしの `/model` で開く）："
    ),
    "Move through the models": "モデルの一覧を移動",
    "Switch the variation of the selected row": "選択中の行のバリエーションを切り替え",
    "Go to another group of variations": "切り替えるバリエーションのグループを変更",
    "Apply the selected model + variations": "選んだモデルとバリエーションを適用",
    "Cancel": "キャンセル",
    "TUI model picker (opens on `/model` with no args or F3):": (
        "TUI のモデル選択（引数なしの `/model` または F3 で開く）："
    ),
    # /memory
    "The memory is empty": "メモリは空です",
    "'{words}' still stands in '{name}'": "「{words}」は「{name}」にまだ残っています",
    "Deleted: {names}. /memory back <name> brings one back": "削除済み: {names}。/memory back <名前> で元に戻せます",
    "Nothing is known of what '{name}' said before": "「{name}」の以前の内容はわかりません",
    "/memory back {name} [number] saves one of them again": "/memory back {name} [番号] でそのひとつを保存し直します",
    "There is no former project '{name}' here": "ここに以前のプロジェクト「{name}」はありません",
    "{name} had {n} kept notes, and its folder is gone. If it is this project "
    "under its former name: /memory from {name}": (
        "{name} には長期ノートが {n} 件ありましたが、フォルダーがなくなっています。このプロジェクトの以前の名前なら: /memory from {name}"
    ),
    "[{n} characters in all: /memory {name}]": "[全部で {n} 文字: /memory {name}]",
    "Not read, too large or no text: {files}": "読めませんでした（大きすぎるか、テキストではありません）：{files}",
    "There is no note '{name}'": "「{name}」というノートはありません",
    "What should '{name}' say?": "「{name}」に何と書きますか？",
    "Not done: '{name}' says something else already:\n{text}": (
        "保存していません。「{name}」はすでに別の内容になっています：\n{text}"
    ),
    "Saved note '{name}'": "ノート「{name}」を保存しました",
    "Deleted note '{name}'": "ノート「{name}」を削除しました",
    "Saved team note '{name}'": "チームノート「{name}」を保存しました",
    "Deleted team note '{name}'": "チームノート「{name}」を削除しました",
    "Saved kept note '{name}'": "長期ノート「{name}」を保存しました",
    "Deleted kept note '{name}'": "長期ノート「{name}」を削除しました",
    "'{name}' is kept: later sessions have it too": (
        "「{name}」を長期保存しました。以後のセッションにもあります"
    ),
    "'{name}' is only in this session now": "「{name}」はこのセッションだけのノートになりました",
    "'{name}' is a team note: every creature of the graph has it": (
        "「{name}」はチームノートになりました。グラフのすべてのクリーチャーにあります"
    ),
    "Deleted {n} note": "ノートを {n} 件削除しました",
    "Deleted {n} notes": "ノートを {n} 件削除しました",
    "{n} team note stays": "チームノート {n} 件は残ります",
    "{n} team notes stay": "チームノート {n} 件は残ります",
    "{n} kept note stays": "長期ノート {n} 件は残ります",
    "{n} kept notes stay": "長期ノート {n} 件は残ります",
    "team": "チーム",
    "kept": "長期",
    "you": "あなた",
    "sub-agent {name}": "サブエージェント {name}",
    "someone who opened its file": "ファイルを直接開いた人",
    "a program": "プログラム",
    # /model
    "Current model: {name}": "今のモデル：{name}",
    "Available models:": "使えるモデル：",
    "{count} more. To list all: {command}": "ほか {count} 個。すべて表示：{command}",
    "No models with API keys configured.": "API キーが設定されたモデルがありません。",
    "Run: {command}": "実行してください：{command}",
    "Switch: /model <provider>/<name>  (e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)": (
        "切り替え：/model <provider>/<name>（例：/model codex/gpt-6.2-sol、/model openai/gpt-6.2-sol@reasoning=high）"
    ),
    "Switch Model": "モデルを切り替え",
    "There is no creature here whose model could be switched.": "モデルを切り替えるクリーチャーがありません。",
    "Switched to: {name}": "切り替えました：{name}",
    "Model switched to {name}": "モデルを {name} に切り替えました",
    # /module, /plugin, /tool_options
    "Unknown subcommand: {name!r}. Try /module (list / show / enable / disable / toggle / set / edit / reset).": (
        "不明なサブコマンド：{name!r}。/module (list / show / enable / disable / toggle / set / edit / reset) が使えます。"
    ),
    "Module not found: {name!r}": "モジュールが見つかりません：{name!r}",
    "Ambiguous: {name!r} matches multiple types. Use one of: {types}": (
        "{name!r} は複数の種類に当てはまります。どれかを指定してください：{types}"
    ),
    "No configurable modules.": "設定できるモジュールはありません。",
    "Plugins": "プラグイン",
    "Enabled": "有効",
    "Disabled": "無効",
    "Native tools": "プロバイダー標準ツール",
    "Edit: {commands}": "編集：{commands}",
    "Turn a tool off / on: {commands}": "ツールの無効化／有効化：{commands}",
    "{n} opt": "設定 {n} 個",
    "(priority {n})": "（優先度 {n}）",
    "part of {name}": "{name} の一部",
    "from {origin}": "提供元：{origin}",
    "No options that can be changed while running.": "実行中に変更できる設定はありません。",
    "{name} has no options that can be changed while running.": "{name} には実行中に変更できる設定がありません。",
    "Options:": "設定：",
    "options:": "設定：",
    "unavailable: {value} — {reason}": "使えません：{value} — {reason}",
    "Plugin not found: {name}": "プラグインが見つかりません：{name}",
    "Plugin '{name}' enabled.": "プラグイン「{name}」を有効にしました。",
    "Plugin '{name}' disabled.": "プラグイン「{name}」を無効にしました。",
    "Tool '{name}' turned on.": "ツール「{name}」を有効にしました。",
    "Tool '{name}' turned off, for its sub-agents too.": "ツール「{name}」を無効にしました。サブエージェントも使えません。",
    "Sub-agents": "サブエージェント",
    "MCP servers": "MCP サーバー",
    "MCP server '{name}' turned on for this creature.": "このクリーチャーの MCP サーバー「{name}」を有効にしました。",
    "MCP server '{name}' turned off for this creature.": "このクリーチャーの MCP サーバー「{name}」を無効にしました。",
    "Sub-agent '{name}' turned on.": "サブエージェント「{name}」を有効にしました。",
    "Sub-agent '{name}' turned off.": "サブエージェント「{name}」を無効にしました。",
    "{name} is not available here.": "{name} が使えません。",
    "Reset all options on {name} to defaults.": "{name} の設定をすべて既定値に戻しました。",
    "Cleared overrides on {name}.": "{name} の上書きを消去しました。",
    "Unknown option {key!r} for {name}.": "{name} に {key!r} という設定はありません。",
    "(config baseline)": "（設定ファイルの値）",
    "(default)": "（既定値）",
    "No $EDITOR / $VISUAL set. Use /module set <name> <key> <value> for individual edits.": (
        "$EDITOR / $VISUAL が設定されていません。/module set <name> <key> <value> で個別に変更できます。"
    ),
    "Edit cancelled (file unchanged).": "編集をキャンセルしました（ファイルは変わっていません）。",
    "Validation failed: {error}. (No changes applied.)": (
        "検証に失敗しました：{error}（変更は適用していません。）"
    ),
    "Saved {name} options. ({n} key active.)": "{name} の設定を保存しました。（{n} 項目が有効。）",
    "Saved {name} options. ({n} keys active.)": "{name} の設定を保存しました。（{n} 項目が有効。）",
    "No plugins loaded.": "プラグインは読み込まれていません。",
    "No description": "説明なし",
    "Select a plugin to toggle it, or use /plugin enable|disable <name>": (
        "プラグインを選んで切り替えるか、/plugin enable|disable <name> を使います"
    ),
    "Tip: /module covers plugins + provider-native tools in one place.": (
        "ヒント：/module ならプラグインとプロバイダー標準ツールをまとめて扱えます。"
    ),
    "This creature does not expose native_tool_options.": (
        "このクリーチャーには native_tool_options がありません。"
    ),
    "Tool {name!r} is not a registered provider-native tool on this creature.": (
        "{name!r} はこのクリーチャーのプロバイダー標準ツールではありません。"
    ),
    "Reset {name} options.": "{name} の設定をリセットしました。",
    "Cleared {name} options.": "{name} の設定を消去しました。",
    "Set {name}: {options}": "{name} を設定しました：{options}",
    "Expected key=value, got {text!r}": "key=value の形で書いてください（入力：{text!r}）",
    "Missing key in {text!r}": "{text!r} に名前がありません",
    "There is no list of tools here.": "ツールの一覧がありません。",
    "(defaults)": "（既定値）",
    "No provider-native tools with editable options on this creature.": (
        "このクリーチャーには設定を変更できるプロバイダー標準ツールがありません。"
    ),
    "Edit with: /tool_options <tool> key=value …  (or --reset)": (
        "変更：/tool_options <tool> key=value …（または --reset）"
    ),
    "Edit: /tool_options {name} key=value …  (--reset to clear)": (
        "変更：/tool_options {name} key=value …（--reset で消去）"
    ),
    "Tool: {name}": "ツール：{name}",
    "(no editable options)": "（変更できる設定なし）",
    # /skill
    "This creature cannot use skills.": "このクリーチャーではスキルを使えません。",
    "Unknown /skill subcommand: {name!r}. Use list / enable / disable / toggle / show.": (
        "/skill の不明なサブコマンド：{name!r}。list / enable / disable / toggle / show が使えます。"
    ),
    "No procedural skills discovered.\nDrop a SKILL.md under .kt/skills/<name>/ or ~/.kohakuterrarium/skills/<name>/ to get started.": (
        "スキルが見つかりません。\n.kt/skills/<name>/ か ~/.kohakuterrarium/skills/<name>/ に SKILL.md を置くと使えます。"
    ),
    "(hidden)": "（非表示）",
    "Toggle with /skill enable|disable|toggle <name>. Show body with /skill show <name>.": (
        "切り替えは /skill enable|disable|toggle <name>、内容の表示は /skill show <name>。"
    ),
    "Skills": "スキル",
    "Unknown skill: {name}": "不明なスキル：{name}",
    "Skill '{name}' enabled.": "スキル「{name}」を有効にしました。",
    "Skill '{name}' disabled.": "スキル「{name}」を無効にしました。",
    "Origin": "提供元",
    "Description": "説明",
    "Paths": "パス",
    "Allowed tools": "使えるツール",
    "(empty body)": "（内容なし）",
    # /spawn, /start, /stop, /triggers
    "/spawn requires a privileged focused creature": (
        "/spawn には特権を持つクリーチャーへのフォーカスが必要です"
    ),
    "spawn failed: {error}": "作成できませんでした：{error}",
    "Spawned {name}": "{name} を作成しました",
    "{name} is already running": "{name} はすでに実行中です",
    "start failed: {error}": "開始できませんでした：{error}",
    "Started {name}": "{name} を開始しました",
    "{name} is already stopped": "{name} はすでに停止しています",
    "stop failed: {error}": "停止できませんでした：{error}",
    "Stopped {name}": "{name} を停止しました",
    "This creature cannot use triggers.": "このクリーチャーではトリガーを使えません。",
    "No active triggers.": "有効なトリガーはありません。",
    "Active triggers ({n}):": "有効なトリガー（{n}）：",
    "every day at {time}": "毎日 {time}",
    "every hour at minute {n}": "毎時 {n} 分",
    "every second": "毎秒",
    "every {n:g} seconds": "{n:g} 秒ごと",
    "every minute": "毎分",
    "every {n} minutes": "{n} 分ごと",
    "every hour": "1 時間ごと",
    "every {n} hours": "{n} 時間ごと",
    "{when}, only on {days}": "{when}（{days} のみ）",
    "when a phone begins to charge": "スマホの充電が始まったとき",
    "when a phone is unplugged": "スマホの充電をやめたとき",
    "when the tag “{name}” is touched": "タグ「{name}」にタッチしたとき",
    "when any tag is touched": "どれかのタグにタッチしたとき",
    "when a phone arrives at “{name}”": "スマホが「{name}」に着いたとき",
    "when a phone arrives at a place": "スマホがどれかの場所に着いたとき",
    "when a phone leaves “{name}”": "スマホが「{name}」を離れたとき",
    "when a phone leaves a place": "スマホがどれかの場所を離れたとき",
    "when {what} happens": "{what} が起きたとき",
    "{when}, between {start} and {end}": "{when}（{start}〜{end}）",
    "next {when}": "次は {when}",
    "A time that comes while it works is left out.": "作業中に来た時刻は飛ばします。",
    "No timed check {which}; /triggers shows them": "{which} という定時の連絡はありません。/triggers で一覧できます",
    "Removed: {what}": "削除しました：{what}",
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | when charging: <text> | remove <number>": "/triggers every 30m <文> | hourly 15 <文> | daily 09:00 on mon,thu <文> | when charging: <文> | remove <番号>",
    "timer": "タイマー",
    "schedule": "スケジュール",
    "happening": "スマホでの出来事",
    "channel": "チャンネル",
    "context change": "コンテキストの変化",
    # /unsent
    "{n} message was not sent: {first}": "未送信のメッセージが {n} 件あります：{first}",
    "{n} messages were not sent: {first}, …": "未送信のメッセージが {n} 件あります：{first}、…",
    "(/unsent send sends, /unsent drop discards)": "（/unsent send で送信、/unsent drop で破棄）",
    "Not sent:": "未送信：",
    "Every message was sent": "すべて送信済みです",
    "No unsent message {number}": "未送信のメッセージ {number} はありません",
    "Nothing left to do": "残っているものはありません",
    "Sent: {text}": "送信しました：{text}",
    "Dropped: {text}": "破棄しました：{text}",
    "Sent {messages}": "{messages}を送信しました",
    "Dropped {messages}": "{messages}を破棄しました",
    # /repair-images
    "Replaced {n} missing historical image with a text note. Retry your message.": (
        "履歴で欠けていた画像 {n} 枚をテキストに差し替えました。メッセージを送り直してください。"
    ),
    "Replaced {n} missing historical images with text notes. Retry your message.": (
        "履歴で欠けていた画像 {n} 枚をテキストに差し替えました。メッセージを送り直してください。"
    ),
    "Replace {n} missing historical image with a text note?": (
        "履歴で欠けている画像 {n} 枚をテキストに差し替えますか？"
    ),
    "Replace {n} missing historical images with text notes?": (
        "履歴で欠けている画像 {n} 枚をテキストに差し替えますか？"
    ),
    "No repairable missing historical images. Current, unfinished, and unidentified turns remain protected.": (
        "差し替えられる欠けた画像はありません。現在のターン、未完了のターン、特定できないターンには触れません。"
    ),
    "turn {turn}, message {message}, part {part}: {url}": (
        "ターン {turn}、メッセージ {message}、パート {part}：{url}"
    ),
    "Only this branch's context will change; recorded events are preserved.": (
        "変わるのはこの分岐のコンテキストだけで、記録されたイベントは残ります。"
    ),
    "Confirm with {command}": "確定するには {command}",
    # /drives and /goal
    "Drive": "ドライブ",
    "Drives": "ドライブ",
    "Drive created": "ドライブを作成しました",
    "Drive woken": "ドライブを起こしました",
    "Drive paused": "ドライブを一時停止しました",
    "Drive resumed": "ドライブを再開しました",
    "Drive cancelled": "ドライブをキャンセルしました",
    "No drives in this graph.": "このグラフにドライブはありません。",
    "no such drive: {name}": "そのドライブはありません：{name}",
    "recorded progress on {name}": "{name} の進捗を記録しました",
    "/drives needs a running terrarium; there is none here": (
        "/drives には実行中のテラリウムが必要ですが、ここにはありません"
    ),
    "/drives has no focused creature to act on": "/drives の対象になるクリーチャーにフォーカスしていません",
    "this change needs --revision N; run /drives show <id> to read it": (
        "この変更には --revision N が必要です。/drives show <id> で確認できます"
    ),
    "--{name} must be an integer, got {value!r}": (
        "--{name} は整数で指定してください（入力：{value!r}）"
    ),
    "--{name} must be valid JSON: {error}": "--{name} は正しい JSON で指定してください：{error}",
    "--{name} must be a JSON object": "--{name} は JSON オブジェクトで指定してください",
    "registration unavailable: {error}": "この種類のドライブは使えません：{error}",
    "conflict: {error}; run /drives show <id> to refetch the revision": (
        "競合：{error}。/drives show <id> で最新のリビジョンを確認してください"
    ),
    "permission denied: {error}": "権限がありません：{error}",
    "drive error: {error}": "ドライブのエラー：{error}",
    "title": "タイトル",
    "last change": "最後の変更",
    "revision": "リビジョン",
    "kind": "種類",
    "owner": "所有者",
    "assignee": "担当",
    "scope": "範囲",
    "availability": "利用可否",
    "priority": "優先度",
    "objective": "目標",
    "autonomy": "自律性",
    "completion": "完了の決め方",
    "Drive completed": "ドライブが完了しました",
    "Drive assigned to {name}": "ドライブを {name} に渡しました",
    "No live drives with a goal in this graph.": "このグラフに、目標のある進行中のドライブはありません。",
    "No live drive with a goal for this creature.": "このクリーチャーに、目標のある進行中のドライブはありません。",
    "list shows live drives with a goal in the graph; show <id> can display finished ones too; actions without an id select an eligible live drive on the focused creature; resume wakes a manual drive for its next turn, and resume <id> starts a cancelled one again": "list はグラフにある、目標のある進行中のドライブを表示し、show <id> は終わったものも表示します。id を省くと、フォーカス中のクリーチャーの該当するドライブが選ばれます。resume は手動のドライブを次の 1 ターン進め、resume <id> はキャンセルしたドライブを再び始めます",
    "/goal needs a running terrarium; there is none here": (
        "/goal には実行中のテラリウムが必要ですが、ここにはありません"
    ),
    "/goal has no focused creature to act on": "/goal の対象になるクリーチャーにフォーカスしていません",
    "only the user can use /goal": "/goal を実行できるのはユーザーだけです",
    "note: {text}": "補足：{text}",
    "autonomy=manual: one turn now; /goal resume wakes the next": (
        "autonomy=manual：今 1 ターン進みます。次は /goal resume で進めます"
    ),
    "goes on by itself until it is reached; /goal pause holds it": (
        "達成するまで自分で続けます。/goal pause で止められます"
    ),
    "(+{n} more)": "（ほか {n} 件）",
    "{n} other live drive stays assigned here: {drives}; pause or cancel it with /goal pause|cancel <id>": "ほかに進行中のドライブが {n} 件あります：{drives}。/goal pause|cancel <id> で一時停止・キャンセルできます",
    "{n} other live drives stay assigned here: {drives}; pause or cancel them with /goal pause|cancel <id>": "ほかに進行中のドライブが {n} 件あります：{drives}。/goal pause|cancel <id> で一時停止・キャンセルできます",
    "drive {name} has no goal (kind={kind!r}); use /drives for it": "ドライブ {name} には目標がありません（kind={kind!r}）。/drives を使ってください",
    "cannot {action} drive {name}: status is {status}; eligible statuses: {allowed}": "ドライブ {name} に {action} はできません。状態は {status}、可能な状態：{allowed}",
    "no drive eligible to {action} (statuses: {allowed}; give an id)": "{action} できるドライブがありません（状態：{allowed}。id を指定してください）",
    "completion rejected: {error}": "完了にできません：{error}",
    "invalid goal: {error}": "目標が正しくありません：{error}",
    "drives with a goal are not enabled on this terrarium; enable them in Drive settings": "このテラリウムでは目標のあるドライブが有効になっていません。ドライブの設定で有効にしてください",
    "at the drive limit: {error}; pause or cancel a live drive (/goal list, then /goal pause|cancel <id>) before setting another": "ドライブの数が上限です：{error}。先に 1 つ一時停止するかキャンセルしてください（/goal list、次に /goal pause|cancel <id>）",
    "conflict: {error}; refresh and retry": "競合：{error}。更新してからもう一度試してください",
    "Started by {who}": "{who}が開始",
    "Resumed by {who}": "{who}が再開",
    "Started again by {who}": "{who}が再び開始",
    "Set to wait by {who}": "{who}が待機に変更",
    "Blocked by {who}": "{who}が停滞と記録",
    "Paused by {who}": "{who}が一時停止",
    "Completed by {who}": "{who}が完了",
    "Marked as failed by {who}": "{who}が失敗と記録",
    "Cancelled by {who}": "{who}がキャンセル",
    "Retired by {who}": "{who}が保管",
    "Paused: the user interrupted its turn": "一時停止：ユーザーがターンを中断しました",
    "the user": "ユーザー",
    # /more, and the line of a turn that a money limit ended
    "Go on beyond the money limit that ended the turn": "ターンを終わらせた金額の上限を超えて続行",
    "The creature goes on.": "クリーチャーは作業を続けます。",
    "The money limit of {name} is reached. Allow more there.": "{name} の金額の上限に達しました。そちらで続行を許可してください。",
    "The money limit is not reached, so nothing was changed.": "金額の上限には達していないため、何も変更していません。",
    "More is allowed. Ask again.": "上限を上げました。もう一度質問してください。",
    "{command} goes on.": "{command} で続行します。",
    "Stopped": "停止しました",
    # /persistent and /computer
    "Persistent mode is off.": "継続モードはオフです。",
    "Persistent mode is on (for {time}).": "継続モードはオンです（{time} 経過）。",
    "Paused until your next message.": "次のメッセージまで一時停止しています。",
    "{n} wake pending:": "目を覚ます予定 {n} 件：",
    "{n} wakes pending:": "目を覚ます予定 {n} 件：",
    "Next check in {time}.": "次の確認は {time} 後です。",
    "Next check now.": "今から確認します。",
    "About to ask the agent whether the task is finished.": (
        "これからタスクが終わったかをクリーチャーに確認します。"
    ),
    "Nothing is scheduled.": "予定はありません。",
    "in {time}": "{time} 後",
    "{time} overdue": "{time} 超過",
    "/computer [list] shows the desktops that are kept, /computer reset starts this creature's desktop over, /computer delete <id> removes one": (
        "/computer [list] は残っているデスクトップを表示、/computer reset はこのクリーチャーのデスクトップを最初からやり直し、/computer delete <id> は 1 つ削除します"
    ),
    (
        "This desktop is yours and is not started over; sign it out in "
        "Settings > Computer and browser."
    ): (
        "このデスクトップはあなたのものなので、最初からやり直すことはできません。設定の「コンピューターとブラウザー」でログアウトしてください。"
    ),
    "The next use starts a new desktop.": "次に使うと新しいデスクトップで始まります。",
    "No desktop is kept.": "残っているデスクトップはありません。",
    "There is no desktop {name!r}.": "{name!r} というデスクトップはありません。",
    "{name} is deleted.": "{name} を削除しました。",
    "size unknown": "サイズ不明",
    "session {id}": "セッション {id}",
    "There is no model yet": "使えるモデルがありません",
    "Model profile not found: {name}. Did you mean {names}?": (
        "「{name}」というモデルはありません。{names} のことですか？"
    ),
    "Model profile not found: {name}": "「{name}」というモデルはありません。",
    "The service of the model cannot be reached": "モデルのサービスに接続できません",
    "Connect one with {command}, then send the message again. The conversation is kept.": (
        "{command} でプロバイダーを追加してから、メッセージをもう一度送ってください。会話はそのまま残っています。"
    ),
    # While a service has a request and has not begun to answer
    "The service of {service} has the request and has not begun to answer": (
        "{service} のサービスはリクエストを受け取り、まだ答え始めていません"
    ),
    "The service of {service} is at work and has not begun to answer": (
        "{service} のサービスは処理中で、まだ答え始めていません"
    ),
    "The model of {service} is thinking and has not begun to answer": (
        "{service} のモデルは考え中で、まだ答え始めていません"
    ),
    "The service of {service} did not answer and is asked again, try {n} of {of}": (
        "{service} のサービスが答えなかったため、もう一度尋ねています（{of} 回中 {n} 回目）"
    ),
    # While the service of a model does not answer
    "The service of {service} does not answer.": "{service} のサービスが応答しません。",
    "The service of {service} does not answer {who}.": "{service} のサービスが {who} に応答しません。",
    "Trying again at {time} ({nth} of {of}).": "{time} に再試行します（{of} 回中 {nth} 回目）。",
    "Trying again at {time} (try {nth}).": "{time} に再試行します（{nth} 回目）。",
    "The conversation could not be compacted; it is unchanged": "会話を圧縮できませんでした。内容は変わっていません",
    "The service answers again at {time}.": "サービスは {time} に再開します。",
}
