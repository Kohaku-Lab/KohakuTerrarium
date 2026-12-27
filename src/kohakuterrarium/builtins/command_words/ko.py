"""The answers of the slash commands in Korean."""

WORDS = {
    # The end of a session
    "Session saved. To resume:": "세션을 저장했습니다. 이어서 하려면:",
    'Session "{title}" saved. To resume:': "세션 '{title}'을(를) 저장했습니다. 이어서 하려면:",
    # Shared
    "{n} message": "메시지 {n}개",
    "{n} messages": "메시지 {n}개",
    "Usage: {line}": "사용법: {line}",
    "Unknown command: /{name}": "알 수 없는 명령: /{name}",
    "Your account is limited on this server and cannot run /{name}.": (
        "이 서버에서 계정이 제한되어 있어 /{name}을(를) 실행할 수 없습니다."
    ),
    "There is no creature here.": "여기에는 대상 크리처가 없습니다.",
    "no creature here": "여기에는 대상 크리처가 없습니다",
    "no focused creature": "포커스된 크리처가 없습니다",
    "No creature selected": "선택된 크리처가 없습니다",
    "unknown creature: {name}": "알 수 없는 크리처: {name}",
    "There is no creature here, or no saved session.": "크리처나 저장된 세션이 없습니다.",
    "Failed to parse arguments: {error}": "인수를 해석할 수 없습니다: {error}",
    "Working directory: {path}": "작업 폴더: {path}",
    "enabled": "사용 중",
    "disabled": "사용 안 함",
    "running": "실행 중",
    "stopped": "중지됨",
    "yes": "예",
    "no": "아니요",
    "status": "상태",
    # What each command does
    "List or switch the live branch of a turn (regen / edit alternatives)": (
        "턴의 현재 분기를 나열하거나 전환(regen / edit로 생긴 다른 답변)"
    ),
    "List channels the focused creature participates in": "포커스된 크리처가 참여하는 채널 나열",
    "Clear conversation context (history preserved in session)": (
        "대화 컨텍스트 지우기(기록은 세션에 남습니다)"
    ),
    "Compact conversation context now": "대화 컨텍스트를 지금 압축",
    "Inspect + manage Drive records (list/show/create/pause/…)": (
        "드라이브 기록 보기 및 관리(list/show/create/pause/…)"
    ),
    "Edit a past user message and re-run from it": "이전 사용자 메시지를 편집하고 그 지점부터 다시 실행",
    "List process environment variables (credential keys redacted). Optional substring filter: /env [<filter>]": (
        "프로세스 환경 변수 나열(자격 증명은 가림). 필터: /env [<filter>]"
    ),
    "Exit the session": "세션 종료",
    "Fork the current session into a new file": "현재 세션을 새 파일로 분기",
    "Show available commands": "사용할 수 있는 명령 표시",
    "List running jobs for the focused creature": "포커스된 크리처의 실행 중인 작업 나열",
    "Show or change the memory: [name] | set <name> <text> | share <name> | keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | from <project>": (
        "메모리 표시 또는 변경: [이름] | set <이름> <내용> | share <이름> | keep <이름> | here <이름> | delete <이름> | before <이름> | back <이름> [번호] | clear | from <프로젝트>"
    ),
    "<name>": "<이름>",
    "<text>": "<내용>",
    "List, inspect, turn on/off, or edit module options at runtime (plugins + tools + provider-native tools). /module enable|disable|set|edit|reset <name> …": (
        "실행 중 모듈 옵션 나열, 확인, 켜기/끄기, 편집(플러그인 + 도구 + 제공자 기본 도구). /module enable|disable|set|edit|reset <name> …"
    ),
    "List plugins or toggle enable/disable": "플러그인 나열 또는 켜기/끄기",
    "Regenerate the last assistant response with current settings": (
        "현재 설정으로 마지막 답변 다시 생성"
    ),
    "Inspect missing historical images and confirm their replacement": (
        "기록에서 누락된 이미지를 확인하고 교체 승인"
    ),
    "Open the interactive settings overlay (keys, providers, models, MCP)": (
        "대화형 설정 열기(키, 제공자, 모델, MCP)"
    ),
    "List / enable / disable / show procedural skills": "절차 스킬 나열, 켜기, 끄기, 보기",
    "Spawn a new creature from a recipe (privileged focus only)": (
        "레시피로 새 크리처 생성(특권 크리처에 포커스했을 때만)"
    ),
    "Start a stopped creature": "중지된 크리처 시작",
    "Show the status of the creature and its session": "크리처와 세션의 상태 표시",
    "Stop the focused (or named) creature": "포커스된(또는 지정한) 크리처 중지",
    "Show the creature's current effective system prompt (read-only).": (
        "크리처의 현재 시스템 프롬프트 표시(읽기 전용)."
    ),
    "View or override provider-native tool options for this session (e.g. /tool_options <tool> <option>=<value>)": (
        "이 세션의 제공자 기본 도구 옵션 확인 또는 재정의(예: /tool_options <tool> <option>=<value>)"
    ),
    "Show what wakes the creature, or tell it something at set times: every 30m <text> | hourly 15 <text> | daily 09:00 <text> | when charging: <text> | remove <number>": "크리처를 깨우는 것을 보거나 정해진 시각에 알려 주기: every 30m <글> | hourly 15 <글> | daily 09:00 <글> | when charging: <글> | remove <번호>",
    "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]": (
        "보내지 않은 메시지: 나열, send [NUMBER]로 보내기, drop [NUMBER]으로 버리기"
    ),
    "Show or switch the creature's working directory: /workspace [<path>]": (
        "크리처의 작업 폴더 표시 또는 전환: /workspace [<path>]"
    ),
    "Manage drives with a goal (set/show/list/pause/…)": "목표가 있는 드라이브 관리(set/show/list/pause/…)",
    "Desktops of the creatures: list, reset, delete <id>": (
        "크리처의 데스크톱: list, reset, delete <id>"
    ),
    "Persistent mode: keep working until the task is done (on/off/status)": (
        "지속 모드: 작업이 끝날 때까지 계속 진행(on/off/status)"
    ),
    # /branch, /regen, /edit, /fork
    "No branches recorded yet.": "아직 기록된 분기가 없습니다.",
    "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}": (
        "턴 {turn} 편집 {n}/{count}: 분기 {branches} — {preview!r}"
    ),
    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})": (
        "턴 {turn} 다시 생성 1..{count}: 분기 {branches}(최신: {latest})"
    ),
    "No multi-branch turns yet — every turn has a single live response.": (
        "아직 분기가 여러 개인 턴이 없습니다. 모든 턴의 답변은 하나입니다."
    ),
    "Turns with alternatives:": "다른 답변이 있는 턴:",
    "Use '/branch <turn> <branch_id>' to switch.": (
        "/branch <turn> <branch_id>로 전환합니다."
    ),
    "Switched every turn back to its latest branch ({messages}).": (
        "모든 턴을 최신 분기로 되돌렸습니다({messages})."
    ),
    "turn_index and branch_id must be integers.": (
        "turn_index와 branch_id는 정수여야 합니다."
    ),
    "Turn {turn} has no recorded events.": "턴 {turn}에는 기록이 없습니다.",
    "Turn {turn} has no branch {branch}. Available: {branches}": (
        "턴 {turn}에 분기 {branch}이(가) 없습니다. 사용 가능: {branches}"
    ),
    "Switched turn {turn} → branch {branch} ({messages} live).": (
        "턴 {turn} 전환 → 분기 {branch}(현재 {messages})."
    ),
    "Regenerating last response...": "마지막 답변을 다시 생성하는 중…",
    "Index {index} out of range (conversation has {messages})": (
        "번호 {index}은(는) 범위를 벗어났습니다(대화에는 {messages})"
    ),
    "Edited message {index} and re-running...": "메시지 {index}을(를) 편집하고 다시 실행하는 중…",
    "No events to fork from.": "분기할 내용이 없습니다.",
    "Fork failed: {error}": "분기 실패: {error}",
    "Forked at event {event} → {path}\nResume with: kt resume {path}": (
        "이벤트 {event}에서 분기 → {path}\n이어서 하기: kt resume {path}"
    ),
    "Not in the fork: {names}. It says why.": (
        "분기에 없음: {names}. 이유는 분기 안에 적혀 있습니다."
    ),
    # /btw, /channels, /jobs
    "Ask something beside the conversation; --continue QUESTION, --more, --open and --stop go on with the newest one": "대화 옆에서 따로 질문하기; --continue 질문, --more, --open, --stop은 가장 최근 것에 이어집니다",
    '"{title}" is asked beside the conversation. /btw --open shows it.': '"{title}"을(를) 옆에서 물었습니다. /btw --open으로 볼 수 있습니다.',
    '"{title}" goes on beside the conversation.': '"{title}"이(가) 옆에서 이어집니다.',
    "Asked here, the newest first; every command also takes one of the IDs:": "여기서 물은 것(최신순). 모든 명령에 ID를 붙일 수도 있습니다:",
    "Nothing was asked with /btw here yet": "여기서는 아직 /btw로 물은 것이 없습니다",
    "{command} allows more and takes the question up again.": "{command}: 한도를 늘리고 이 질문에 이어서 답합니다.",
    "Context forks and /btw are disabled (fork_enabled: false)": "컨텍스트 포크와 /btw가 꺼져 있습니다 (fork_enabled: false)",
    "The fork sub-agent is unavailable": "fork 하위 에이전트가 없습니다",
    "Not a /btw conversation": "/btw 대화가 아닙니다",
    "Side conversation not found for this creature": "이 크리처에게 그런 곁가지 대화가 없습니다",
    "Side conversation has no saved context": "이 곁가지 대화는 저장된 내용이 없습니다",
    "Side conversation is still running; wait or stop it before following up": "곁가지 대화가 아직 답하는 중입니다. 기다리거나 중지한 뒤 이어서 물으세요",
    "Side conversation stopped": "곁가지 대화를 중지했습니다",
    "Side conversation is not running": "곁가지 대화가 실행 중이 아닙니다",
    "A follow-up question is required": "이어서 물을 질문을 적어 주세요",
    "{name}: no channels (single-creature setup?)": "{name}: 채널 없음(크리처가 하나뿐인가요?)",
    "Channels for {name}:": "{name}의 채널:",
    "listen: {channels}": "수신: {channels}",
    "send:   {channels}": "발신: {channels}",
    "No jobs (executor unavailable)": "작업 없음(실행기를 사용할 수 없음)",
    "could not read jobs: {error}": "작업을 읽을 수 없습니다: {error}",
    "No running jobs": "실행 중인 작업이 없습니다",
    "Running jobs:": "실행 중인 작업:",
    # /clear, /compact, /status
    "Clear {messages}?": "{messages}를 지울까요?",
    "Clear {messages} from conversation context?\nChat history will be preserved in the session log.": (
        "대화 컨텍스트에서 {messages}를 지울까요?\n대화 기록은 세션에 남습니다."
    ),
    "Conversation cleared ({messages} removed from context).": (
        "대화를 지웠습니다(컨텍스트에서 {messages} 제거)."
    ),
    "Context cleared": "컨텍스트를 지웠습니다",
    "Compaction not configured.": "압축이 설정되어 있지 않습니다.",
    "Compaction already in progress.": "이미 압축하는 중입니다.",
    "Compaction already in progress": "이미 압축하는 중",
    "Cannot compact: this creature has no controller.": (
        "압축할 수 없습니다. 이 크리처에 컨트롤러가 없습니다."
    ),
    "Compaction unavailable": "압축할 수 없음",
    "Nothing to compact yet — the conversation is too short.": (
        "아직 압축할 내용이 없습니다. 대화가 너무 짧습니다."
    ),
    "Nothing to compact": "압축할 내용 없음",
    "Compaction ignored because another compact job is running.": (
        "다른 압축이 진행 중이라 실행하지 않았습니다."
    ),
    "Compaction already running": "이미 압축하는 중",
    "Compaction was not triggered.": "압축이 시작되지 않았습니다.",
    "Compaction not triggered": "압축이 시작되지 않음",
    "Compaction triggered.": "압축을 시작했습니다.",
    "Context compaction started": "컨텍스트 압축을 시작했습니다",
    "Agent Status": "크리처 상태",
    "Agent": "크리처",
    "Model": "모델",
    "Messages": "메시지",
    "Tools": "도구",
    "Running jobs": "실행 중 작업",
    "Compacting": "압축 중",
    # /env, /exit, /workspace, /settings, /system_prompt
    "No matching variables.": "일치하는 변수가 없습니다.",
    "No environment variables visible.": "표시할 환경 변수가 없습니다.",
    "Environment ({n} vars):": "환경 변수({n}개):",
    "There is no terminal to leave here. The session runs on the server and goes on when you close this page; stop it from the session list.": (
        "여기에는 나갈 터미널이 없습니다. 세션은 서버에서 실행되며 이 페이지를 닫아도 계속됩니다. 중지하려면 세션 목록에서 하세요."
    ),
    "Exiting session.": "세션을 종료합니다.",
    "Are you sure you want to exit this session?": "이 세션을 종료할까요?",
    "The working folder of this creature cannot be switched.": "이 크리처는 작업 폴더를 바꿀 수 없습니다.",
    "Working directory → {path}": "작업 폴더 → {path}",
    "The settings overlay needs a terminal. Here, open the Settings page of the app.": (
        "이 설정 화면에는 터미널이 필요합니다. 여기서는 앱의 설정 페이지를 여세요."
    ),
    "Settings overlay is only available in the Rich CLI.\nUse `kt config` from the shell for the same changes, or\nedit {files} directly.": (
        "설정 화면은 Rich CLI에서만 쓸 수 있습니다.\n셸에서 `kt config`로 같은 변경을 하거나\n{files}을(를) 직접 편집하세요."
    ),
    "Settings overlay unavailable in this frontend": "이 화면에서는 설정을 열 수 없습니다",
    "This creature does not expose get_system_prompt.": (
        "이 크리처는 get_system_prompt를 제공하지 않습니다."
    ),
    "Failed to read system prompt: {error}": "시스템 프롬프트를 읽을 수 없습니다: {error}",
    "(system prompt is empty)": "(시스템 프롬프트가 비어 있음)",
    "The model was told about these parts along with its messages. They become part of the system prompt with the next compaction: {parts}": (
        "모델은 다음 부분을 메시지와 함께 전달받았습니다. 다음 압축 때 전송되는 프롬프트 자체에 들어갑니다: {parts}"
    ),
    # /help
    "Available commands:": "사용할 수 있는 명령:",
    "Commands": "명령",
    "(aliases: {names})": "(별칭: {names})",
    "Keyboard shortcuts:": "키보드 단축키:",
    "Submit message": "메시지 보내기",
    "Insert newline": "줄 바꿈",
    "Go on in a new line": "다음 줄에 이어 쓰기",
    "Move in the input (at its start or end: through the history)": "입력 안에서 이동(끝에서는 기록으로)",
    "Force prev / next in history": "기록의 이전 / 다음",
    "Reverse-incremental history search": "기록을 거슬러 검색",
    "Start / end of line": "줄 처음 / 끝",
    "Delete previous word": "앞 단어 삭제",
    "Cut to end / start of line": "줄 끝 / 처음까지 잘라내기",
    "Paste what was cut last": "잘라낸 글 붙여넣기",
    "Interrupt the running creature": "실행 중인 크리처 중단",
    "Clear input, or Ctrl+C again to interrupt": "입력 지우기, Ctrl+C를 다시 누르면 중단",
    "Quit": "종료",
    "Clear the screen": "화면 지우기",
    "Expand/collapse the most recent tool block": "최근 도구 블록 펼치기/접기",
    "Send the running tool to background": "실행 중인 도구를 백그라운드로 보내기",
    "Cancel the most recent backgrounded tool": "최근 백그라운드 도구 취소",
    "Open slash-command hint bar (try /model, /help, /exit)": (
        "슬래시 명령 힌트 열기(/model, /help, /exit 등)"
    ),
    "(completer) insert a file reference": "(자동 완성) 파일 참조 넣기",
    "TUI shortcuts:": "TUI 단축키:",
    "Open module manager": "모듈 관리 열기",
    "Open model picker": "모델 선택 열기",
    "Open Drive panel": "드라이브 패널 열기",
    "Interrupt, or close a modal": "중단하거나 대화 상자 닫기",
    "Rich CLI model picker (opens on `/model` with no args):": (
        "Rich CLI 모델 선택(인수 없이 `/model`로 열기):"
    ),
    "Move through the models": "모델 목록에서 이동",
    "Switch the variation of the selected row": "선택한 줄의 변형 옵션 바꾸기",
    "Go to another group of variations": "바꿀 변형 그룹 전환",
    "Apply the selected model + variations": "선택한 모델과 변형 적용",
    "Cancel": "취소",
    "TUI model picker (opens on `/model` with no args or F3):": (
        "TUI 모델 선택(인수 없이 `/model` 또는 F3로 열기):"
    ),
    # /memory
    "The memory is empty": "메모리가 비어 있습니다",
    "'{words}' still stands in '{name}'": "'{words}'이(가) '{name}'에 아직 남아 있습니다",
    "Deleted: {names}. /memory back <name> brings one back": "삭제됨: {names}. /memory back <이름>으로 되돌립니다",
    "Nothing is known of what '{name}' said before": "'{name}'의 이전 내용은 알 수 없습니다",
    "/memory back {name} [number] saves one of them again": "/memory back {name} [번호]로 그중 하나를 다시 저장합니다",
    "There is no former project '{name}' here": "여기에 이전 프로젝트 '{name}'이(가) 없습니다",
    "{name} had {n} kept notes, and its folder is gone. If it is this project "
    "under its former name: /memory from {name}": (
        "{name}에 보관 노트 {n}개가 있었지만 폴더가 없어졌습니다. 이 프로젝트의 이전 이름이라면: /memory from {name}"
    ),
    "[{n} characters in all: /memory {name}]": "[모두 {n}자: /memory {name}]",
    "Not read, too large or no text: {files}": "읽지 못함(너무 크거나 텍스트가 아님): {files}",
    "There is no note '{name}'": "'{name}' 노트가 없습니다",
    "What should '{name}' say?": "'{name}'에 무엇을 적을까요?",
    "Not done: '{name}' says something else already:\n{text}": (
        "저장하지 않았습니다. '{name}'의 내용이 이미 다릅니다:\n{text}"
    ),
    "Saved note '{name}'": "'{name}' 노트를 저장했습니다",
    "Deleted note '{name}'": "'{name}' 노트를 삭제했습니다",
    "Saved team note '{name}'": "'{name}' 팀 노트를 저장했습니다",
    "Deleted team note '{name}'": "'{name}' 팀 노트를 삭제했습니다",
    "Saved kept note '{name}'": "'{name}' 보관 노트를 저장했습니다",
    "Deleted kept note '{name}'": "'{name}' 보관 노트를 삭제했습니다",
    "'{name}' is kept: later sessions have it too": (
        "'{name}' 노트를 보관합니다. 이후 세션에도 있습니다"
    ),
    "'{name}' is only in this session now": "'{name}' 노트는 이제 이 세션에만 있습니다",
    "'{name}' is a team note: every creature of the graph has it": (
        "'{name}'은(는) 팀 노트입니다. 그래프의 모든 크리처에게 있습니다"
    ),
    "Deleted {n} note": "노트 {n}개를 삭제했습니다",
    "Deleted {n} notes": "노트 {n}개를 삭제했습니다",
    "{n} team note stays": "팀 노트 {n}개는 남습니다",
    "{n} team notes stay": "팀 노트 {n}개는 남습니다",
    "{n} kept note stays": "보관 노트 {n}개는 남습니다",
    "{n} kept notes stay": "보관 노트 {n}개는 남습니다",
    "team": "팀",
    "kept": "보관",
    "you": "나",
    "sub-agent {name}": "하위 에이전트 {name}",
    "someone who opened its file": "파일을 직접 연 사람",
    "a program": "프로그램",
    # /model
    "Current model: {name}": "현재 모델: {name}",
    "Available models:": "사용할 수 있는 모델:",
    "{count} more. To list all: {command}": "{count}개 더 있음. 모두 보기: {command}",
    "No models with API keys configured.": "API 키가 설정된 모델이 없습니다.",
    "Run: {command}": "실행: {command}",
    "Switch: /model <provider>/<name>  (e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)": (
        "전환: /model <provider>/<name>(예: /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)"
    ),
    "Switch Model": "모델 전환",
    "There is no creature here whose model could be switched.": "모델을 전환할 크리처가 없습니다.",
    "Switched to: {name}": "전환됨: {name}",
    "Model switched to {name}": "모델을 {name}(으)로 전환했습니다",
    # /module, /plugin, /tool_options
    "Unknown subcommand: {name!r}. Try /module (list / show / enable / disable / toggle / set / edit / reset).": (
        "알 수 없는 하위 명령: {name!r}. /module (list / show / enable / disable / toggle / set / edit / reset)을 쓰세요."
    ),
    "Module not found: {name!r}": "모듈을 찾을 수 없습니다: {name!r}",
    "Ambiguous: {name!r} matches multiple types. Use one of: {types}": (
        "{name!r}에 해당하는 종류가 여럿입니다. 하나를 고르세요: {types}"
    ),
    "No configurable modules.": "설정할 수 있는 모듈이 없습니다.",
    "Plugins": "플러그인",
    "Enabled": "사용 중",
    "Disabled": "사용 안 함",
    "Native tools": "제공자 기본 도구",
    "Edit: {commands}": "편집: {commands}",
    "Turn a tool off / on: {commands}": "도구 끄기 / 켜기: {commands}",
    "{n} opt": "옵션 {n}개",
    "(priority {n})": "(우선순위 {n})",
    "part of {name}": "{name}의 일부",
    "from {origin}": "출처: {origin}",
    "No options that can be changed while running.": "실행 중에 바꿀 수 있는 옵션이 없습니다.",
    "{name} has no options that can be changed while running.": "{name}에는 실행 중에 바꿀 수 있는 옵션이 없습니다.",
    "Options:": "옵션:",
    "options:": "옵션:",
    "unavailable: {value} — {reason}": "사용 불가: {value} — {reason}",
    "Plugin not found: {name}": "플러그인을 찾을 수 없습니다: {name}",
    "Plugin '{name}' enabled.": "'{name}' 플러그인을 켰습니다.",
    "Plugin '{name}' disabled.": "'{name}' 플러그인을 껐습니다.",
    "Tool '{name}' turned on.": "'{name}' 도구를 켰습니다.",
    "Tool '{name}' turned off, for its sub-agents too.": "'{name}' 도구를 껐습니다. 하위 에이전트도 쓸 수 없습니다.",
    "Sub-agents": "하위 에이전트",
    "MCP servers": "MCP 서버",
    "MCP server '{name}' turned on for this creature.": "이 크리처의 MCP 서버 '{name}'을(를) 켰습니다.",
    "MCP server '{name}' turned off for this creature.": "이 크리처의 MCP 서버 '{name}'을(를) 껐습니다.",
    "Sub-agent '{name}' turned on.": "'{name}' 하위 에이전트를 켰습니다.",
    "Sub-agent '{name}' turned off.": "'{name}' 하위 에이전트를 껐습니다.",
    "{name} is not available here.": "{name}을(를) 사용할 수 없습니다.",
    "Reset all options on {name} to defaults.": "{name}의 모든 옵션을 기본값으로 되돌렸습니다.",
    "Cleared overrides on {name}.": "{name}의 재정의를 지웠습니다.",
    "Unknown option {key!r} for {name}.": "{name}에 {key!r} 옵션이 없습니다.",
    "(config baseline)": "(설정 파일 값)",
    "(default)": "(기본값)",
    "No $EDITOR / $VISUAL set. Use /module set <name> <key> <value> for individual edits.": (
        "$EDITOR / $VISUAL이 설정되어 있지 않습니다. /module set <name> <key> <value>로 하나씩 바꾸세요."
    ),
    "Edit cancelled (file unchanged).": "편집을 취소했습니다(파일 변경 없음).",
    "Validation failed: {error}. (No changes applied.)": (
        "검증 실패: {error}. (변경 사항 없음)"
    ),
    "Saved {name} options. ({n} key active.)": "{name} 옵션을 저장했습니다. ({n}개 적용)",
    "Saved {name} options. ({n} keys active.)": "{name} 옵션을 저장했습니다. ({n}개 적용)",
    "No plugins loaded.": "불러온 플러그인이 없습니다.",
    "No description": "설명 없음",
    "Select a plugin to toggle it, or use /plugin enable|disable <name>": (
        "플러그인을 골라 전환하거나 /plugin enable|disable <name>을 쓰세요"
    ),
    "Tip: /module covers plugins + provider-native tools in one place.": (
        "팁: /module에서 플러그인과 제공자 기본 도구를 함께 다룰 수 있습니다."
    ),
    "This creature does not expose native_tool_options.": (
        "이 크리처는 native_tool_options를 제공하지 않습니다."
    ),
    "Tool {name!r} is not a registered provider-native tool on this creature.": (
        "{name!r}은(는) 이 크리처의 제공자 기본 도구가 아닙니다."
    ),
    "Reset {name} options.": "{name} 옵션을 초기화했습니다.",
    "Cleared {name} options.": "{name} 옵션을 지웠습니다.",
    "Set {name}: {options}": "{name} 설정: {options}",
    "Expected key=value, got {text!r}": "key=value 형식이어야 하는데 {text!r}입니다",
    "Missing key in {text!r}": "{text!r}에 이름이 없습니다",
    "There is no list of tools here.": "도구 목록이 없습니다.",
    "(defaults)": "(기본값)",
    "No provider-native tools with editable options on this creature.": (
        "이 크리처에는 옵션을 바꿀 수 있는 제공자 기본 도구가 없습니다."
    ),
    "Edit with: /tool_options <tool> key=value …  (or --reset)": (
        "편집: /tool_options <tool> key=value … (또는 --reset)"
    ),
    "Edit: /tool_options {name} key=value …  (--reset to clear)": (
        "편집: /tool_options {name} key=value … (--reset으로 지우기)"
    ),
    "Tool: {name}": "도구: {name}",
    "(no editable options)": "(바꿀 수 있는 옵션 없음)",
    # /skill
    "This creature cannot use skills.": "이 크리처는 스킬을 쓸 수 없습니다.",
    "Unknown /skill subcommand: {name!r}. Use list / enable / disable / toggle / show.": (
        "/skill의 알 수 없는 하위 명령: {name!r}. list / enable / disable / toggle / show를 쓰세요."
    ),
    "No procedural skills discovered.\nDrop a SKILL.md under .kt/skills/<name>/ or ~/.kohakuterrarium/skills/<name>/ to get started.": (
        "스킬이 없습니다.\n.kt/skills/<name>/ 또는 ~/.kohakuterrarium/skills/<name>/에 SKILL.md를 두면 됩니다."
    ),
    "(hidden)": "(숨김)",
    "Toggle with /skill enable|disable|toggle <name>. Show body with /skill show <name>.": (
        "전환은 /skill enable|disable|toggle <name>, 내용 보기는 /skill show <name>."
    ),
    "Skills": "스킬",
    "Unknown skill: {name}": "알 수 없는 스킬: {name}",
    "Skill '{name}' enabled.": "'{name}' 스킬을 켰습니다.",
    "Skill '{name}' disabled.": "'{name}' 스킬을 껐습니다.",
    "Origin": "출처",
    "Description": "설명",
    "Paths": "경로",
    "Allowed tools": "허용된 도구",
    "(empty body)": "(내용 없음)",
    # /spawn, /start, /stop, /triggers
    "/spawn requires a privileged focused creature": "/spawn은 특권 크리처에 포커스해야 합니다",
    "spawn failed: {error}": "생성 실패: {error}",
    "Spawned {name}": "{name}을(를) 생성했습니다",
    "{name} is already running": "{name}은(는) 이미 실행 중입니다",
    "start failed: {error}": "시작 실패: {error}",
    "Started {name}": "{name}을(를) 시작했습니다",
    "{name} is already stopped": "{name}은(는) 이미 중지되었습니다",
    "stop failed: {error}": "중지 실패: {error}",
    "Stopped {name}": "{name}을(를) 중지했습니다",
    "This creature cannot use triggers.": "이 크리처는 트리거를 쓸 수 없습니다.",
    "No active triggers.": "활성 트리거가 없습니다.",
    "Active triggers ({n}):": "활성 트리거({n}):",
    "every day at {time}": "매일 {time}",
    "every hour at minute {n}": "매시 {n}분",
    "every second": "매초",
    "every {n:g} seconds": "{n:g}초마다",
    "every minute": "매분",
    "every {n} minutes": "{n}분마다",
    "every hour": "매시간",
    "every {n} hours": "{n}시간마다",
    "{when}, only on {days}": "{when}, {days}에만",
    "when a phone begins to charge": "휴대폰이 충전을 시작할 때",
    "when a phone is unplugged": "휴대폰 충전기를 뽑을 때",
    "when the tag “{name}” is touched": "‘{name}’ 태그에 댈 때",
    "when any tag is touched": "아무 태그에나 댈 때",
    "when a phone arrives at “{name}”": "휴대폰이 ‘{name}’에 도착할 때",
    "when a phone arrives at a place": "휴대폰이 아무 장소에나 도착할 때",
    "when a phone leaves “{name}”": "휴대폰이 ‘{name}’에서 떠날 때",
    "when a phone leaves a place": "휴대폰이 아무 장소에서나 떠날 때",
    "when {what} happens": "{what}이(가) 일어날 때",
    "{when}, between {start} and {end}": "{when}, {start}~{end} 사이",
    "next {when}": "다음 {when}",
    "A time that comes while it works is left out.": "작업 중에 온 시각은 건너뜁니다.",
    "No timed check {which}; /triggers shows them": "정해진 알림 {which}이(가) 없습니다. /triggers로 볼 수 있습니다",
    "Removed: {what}": "삭제함: {what}",
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | when charging: <text> | remove <number>": "/triggers every 30m <글> | hourly 15 <글> | daily 09:00 on mon,thu <글> | when charging: <글> | remove <번호>",
    "timer": "타이머",
    "schedule": "예약",
    "happening": "휴대폰에서 일어난 일",
    "channel": "채널",
    "context change": "컨텍스트 변경",
    # /unsent
    "{n} message was not sent: {first}": "보내지 않은 메시지 {n}개: {first}",
    "{n} messages were not sent: {first}, …": "보내지 않은 메시지 {n}개: {first}, …",
    "(/unsent send sends, /unsent drop discards)": "(/unsent send로 보내기, /unsent drop으로 버리기)",
    "Not sent:": "보내지 않음:",
    "Every message was sent": "모든 메시지를 보냈습니다",
    "No unsent message {number}": "보내지 않은 메시지 {number}이(가) 없습니다",
    "Nothing left to do": "남은 것이 없습니다",
    "Sent: {text}": "보냄: {text}",
    "Dropped: {text}": "버림: {text}",
    "Sent {messages}": "{messages} 보냄",
    "Dropped {messages}": "{messages} 버림",
    # /repair-images
    "Replaced {n} missing historical image with a text note. Retry your message.": (
        "기록에서 누락된 이미지 {n}개를 텍스트로 바꿨습니다. 메시지를 다시 보내세요."
    ),
    "Replaced {n} missing historical images with text notes. Retry your message.": (
        "기록에서 누락된 이미지 {n}개를 텍스트로 바꿨습니다. 메시지를 다시 보내세요."
    ),
    "Replace {n} missing historical image with a text note?": (
        "기록에서 누락된 이미지 {n}개를 텍스트로 바꿀까요?"
    ),
    "Replace {n} missing historical images with text notes?": (
        "기록에서 누락된 이미지 {n}개를 텍스트로 바꿀까요?"
    ),
    "No repairable missing historical images. Current, unfinished, and unidentified turns remain protected.": (
        "바꿀 수 있는 누락된 이미지가 없습니다. 현재 턴, 끝나지 않은 턴, 식별할 수 없는 턴은 그대로 둡니다."
    ),
    "turn {turn}, message {message}, part {part}: {url}": (
        "턴 {turn}, 메시지 {message}, 부분 {part}: {url}"
    ),
    "Only this branch's context will change; recorded events are preserved.": (
        "이 분기의 컨텍스트만 바뀌며 기록된 이벤트는 그대로 남습니다."
    ),
    "Confirm with {command}": "{command}(으)로 승인",
    # /drives and /goal
    "Drive": "드라이브",
    "Drives": "드라이브",
    "Drive created": "드라이브 생성됨",
    "Drive woken": "드라이브를 깨웠습니다",
    "Drive paused": "드라이브 일시 중지됨",
    "Drive resumed": "드라이브 재개됨",
    "Drive cancelled": "드라이브 취소됨",
    "No drives in this graph.": "이 그래프에는 드라이브가 없습니다.",
    "no such drive: {name}": "해당 드라이브 없음: {name}",
    "recorded progress on {name}": "{name}의 진행 상황을 기록했습니다",
    "/drives needs a running terrarium; there is none here": (
        "/drives에는 실행 중인 테라리움이 필요하지만 여기에는 없습니다"
    ),
    "/drives has no focused creature to act on": "/drives를 적용할 포커스된 크리처가 없습니다",
    "this change needs --revision N; run /drives show <id> to read it": (
        "이 변경에는 --revision N이 필요합니다. /drives show <id>로 확인하세요"
    ),
    "--{name} must be an integer, got {value!r}": (
        "--{name}은(는) 정수여야 하는데 {value!r}입니다"
    ),
    "--{name} must be valid JSON: {error}": "--{name}은(는) 올바른 JSON이어야 합니다: {error}",
    "--{name} must be a JSON object": "--{name}은(는) JSON 객체여야 합니다",
    "registration unavailable: {error}": "이 종류의 드라이브를 쓸 수 없습니다: {error}",
    "conflict: {error}; run /drives show <id> to refetch the revision": (
        "충돌: {error}. /drives show <id>로 리비전을 다시 확인하세요"
    ),
    "permission denied: {error}": "권한 없음: {error}",
    "drive error: {error}": "드라이브 오류: {error}",
    "title": "제목",
    "last change": "최근 변경",
    "revision": "리비전",
    "kind": "종류",
    "owner": "소유자",
    "assignee": "담당",
    "scope": "범위",
    "availability": "사용 가능 여부",
    "priority": "우선순위",
    "objective": "목표",
    "autonomy": "자율성",
    "completion": "완료 방식",
    "Drive completed": "드라이브 완료됨",
    "Drive assigned to {name}": "드라이브를 {name}에게 맡겼습니다",
    "No live drives with a goal in this graph.": "이 그래프에는 목표가 있는 진행 중인 드라이브가 없습니다.",
    "No live drive with a goal for this creature.": "이 크리처에는 목표가 있는 진행 중인 드라이브가 없습니다.",
    "list shows live drives with a goal in the graph; show <id> can display finished ones too; actions without an id select an eligible live drive on the focused creature; resume wakes a manual drive for its next turn, and resume <id> starts a cancelled one again": "list는 그래프에서 목표가 있는 진행 중인 드라이브를 보여 주고 show <id>는 끝난 것도 보여 줍니다. id가 없으면 포커스된 크리처의 해당 드라이브를 고릅니다. resume은 수동 드라이브를 다음 한 턴 진행하고, resume <id>는 취소한 드라이브를 다시 시작합니다",
    "/goal needs a running terrarium; there is none here": (
        "/goal에는 실행 중인 테라리움이 필요하지만 여기에는 없습니다"
    ),
    "/goal has no focused creature to act on": "/goal을 적용할 포커스된 크리처가 없습니다",
    "only the user can use /goal": "/goal은 사용자만 실행할 수 있습니다",
    "note: {text}": "참고: {text}",
    "autonomy=manual: one turn now; /goal resume wakes the next": (
        "autonomy=manual: 지금 한 턴 진행합니다. 다음 턴은 /goal resume으로 깨웁니다"
    ),
    "goes on by itself until it is reached; /goal pause holds it": (
        "이룰 때까지 스스로 계속합니다. /goal pause로 멈춥니다"
    ),
    "(+{n} more)": "(외 {n}개)",
    "{n} other live drive stays assigned here: {drives}; pause or cancel it with /goal pause|cancel <id>": "여기에 진행 중인 다른 드라이브가 {n}개 있습니다: {drives}. /goal pause|cancel <id>로 일시 중지하거나 취소하세요",
    "{n} other live drives stay assigned here: {drives}; pause or cancel them with /goal pause|cancel <id>": "여기에 진행 중인 다른 드라이브가 {n}개 있습니다: {drives}. /goal pause|cancel <id>로 일시 중지하거나 취소하세요",
    "drive {name} has no goal (kind={kind!r}); use /drives for it": "드라이브 {name}에는 목표가 없습니다(kind={kind!r}). /drives를 쓰세요",
    "cannot {action} drive {name}: status is {status}; eligible statuses: {allowed}": "드라이브 {name}에 {action}을(를) 할 수 없습니다. 상태: {status}, 가능한 상태: {allowed}",
    "no drive eligible to {action} (statuses: {allowed}; give an id)": "{action}할 수 있는 드라이브가 없습니다(상태: {allowed}, id를 지정하세요)",
    "completion rejected: {error}": "완료 거부됨: {error}",
    "invalid goal: {error}": "잘못된 목표: {error}",
    "drives with a goal are not enabled on this terrarium; enable them in Drive settings": "이 테라리움에서 목표가 있는 드라이브가 켜져 있지 않습니다. 드라이브 설정에서 켜세요",
    "at the drive limit: {error}; pause or cancel a live drive (/goal list, then /goal pause|cancel <id>) before setting another": "드라이브 수가 한도에 달했습니다: {error}. 먼저 하나를 일시 중지하거나 취소하세요(/goal list, 그다음 /goal pause|cancel <id>)",
    "conflict: {error}; refresh and retry": "충돌: {error}. 새로 고친 뒤 다시 시도하세요",
    "Started by {who}": "{who}이(가) 시작",
    "Resumed by {who}": "{who}이(가) 재개",
    "Started again by {who}": "{who}이(가) 다시 시작",
    "Set to wait by {who}": "{who}이(가) 대기로 설정",
    "Blocked by {who}": "{who}이(가) 막힘으로 표시",
    "Paused by {who}": "{who}이(가) 일시 중지",
    "Completed by {who}": "{who}이(가) 완료",
    "Marked as failed by {who}": "{who}이(가) 실패로 표시",
    "Cancelled by {who}": "{who}이(가) 취소",
    "Retired by {who}": "{who}이(가) 보관",
    "Paused: the user interrupted its turn": "일시 중지됨: 사용자가 턴을 중단했습니다",
    "the user": "사용자",
    # /more, and the line of a turn that a money limit ended
    "Go on beyond the money limit that ended the turn": "턴을 끝낸 금액 한도를 넘어 계속하기",
    "The creature goes on.": "크리처가 계속합니다.",
    "The money limit of {name} is reached. Allow more there.": "{name}의 금액 한도에 도달했습니다. 그쪽에서 더 허용하세요.",
    "The money limit is not reached, so nothing was changed.": "금액 한도에 도달하지 않아 아무것도 바꾸지 않았습니다.",
    "More is allowed. Ask again.": "한도를 늘렸습니다. 다시 물어보세요.",
    "{command} goes on.": "{command}: 계속합니다.",
    "Stopped": "중지됨",
    # /persistent and /computer
    "Persistent mode is off.": "지속 모드가 꺼져 있습니다.",
    "Persistent mode is on (for {time}).": "지속 모드가 켜져 있습니다({time} 경과).",
    "Paused until your next message.": "다음 메시지를 보낼 때까지 멈춰 있습니다.",
    "{n} wake pending:": "예정된 깨우기 {n}개:",
    "{n} wakes pending:": "예정된 깨우기 {n}개:",
    "Next check in {time}.": "{time} 후에 다시 확인합니다.",
    "Next check now.": "지금 확인합니다.",
    "About to ask the agent whether the task is finished.": (
        "곧 크리처에게 작업이 끝났는지 묻습니다."
    ),
    "Nothing is scheduled.": "예정된 것이 없습니다.",
    "in {time}": "{time} 후",
    "{time} overdue": "{time} 지남",
    "/computer [list] shows the desktops that are kept, /computer reset starts this creature's desktop over, /computer delete <id> removes one": (
        "/computer [list]는 보관된 데스크톱을 보여 주고, /computer reset은 이 크리처의 데스크톱을 새로 시작하며, /computer delete <id>는 하나를 삭제합니다"
    ),
    (
        "This desktop is yours and is not started over; sign it out in "
        "Settings > Computer and browser."
    ): (
        "이 데스크톱은 사용자의 것이라 새로 시작하지 않습니다. 설정의 ‘컴퓨터와 브라우저’에서 로그아웃하세요."
    ),
    "The next use starts a new desktop.": "다음에 쓸 때 새 데스크톱으로 시작합니다.",
    "No desktop is kept.": "보관된 데스크톱이 없습니다.",
    "There is no desktop {name!r}.": "{name!r} 데스크톱이 없습니다.",
    "{name} is deleted.": "{name}을(를) 삭제했습니다.",
    "size unknown": "크기 알 수 없음",
    "session {id}": "세션 {id}",
    "There is no model yet": "쓸 수 있는 모델이 없습니다",
    "Model profile not found: {name}. Did you mean {names}?": (
        "'{name}'(이)라는 모델이 없습니다. 혹시 {names}인가요?"
    ),
    "Model profile not found: {name}": "'{name}'(이)라는 모델이 없습니다.",
    "The service of the model cannot be reached": "모델 서비스에 연결할 수 없습니다",
    "Connect one with {command}, then send the message again. The conversation is kept.": (
        "{command}(으)로 모델을 연결한 뒤 메시지를 다시 보내세요. 대화는 그대로 남아 있습니다."
    ),
    # While a service has a request and has not begun to answer
    "The service of {service} has the request and has not begun to answer": (
        "{service} 서비스가 요청을 받았고 아직 답을 시작하지 않았습니다"
    ),
    "The service of {service} is at work and has not begun to answer": (
        "{service} 서비스가 처리 중이며 아직 답을 시작하지 않았습니다"
    ),
    "The model of {service} is thinking and has not begun to answer": (
        "{service} 모델이 생각하는 중이며 아직 답을 시작하지 않았습니다"
    ),
    "The service of {service} did not answer and is asked again, try {n} of {of}": (
        "{service} 서비스가 답하지 않아 다시 묻고 있습니다({of}번 중 {n}번째)"
    ),
    # While the service of a model does not answer
    "The service of {service} does not answer.": "{service} 서비스가 응답하지 않습니다.",
    "The service of {service} does not answer {who}.": "{service} 서비스가 {who}에게 응답하지 않습니다.",
    "Trying again at {time} ({nth} of {of}).": "{time}에 다시 시도합니다({of}번 중 {nth}번째).",
    "Trying again at {time} (try {nth}).": "{time}에 다시 시도합니다({nth}번째).",
    "The conversation could not be compacted; it is unchanged": "대화를 압축하지 못했습니다. 내용은 그대로입니다",
    "The service answers again at {time}.": "서비스가 {time}부터 다시 응답합니다.",
}
