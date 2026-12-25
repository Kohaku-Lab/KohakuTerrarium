"""What stands over a creature until the user acts, as the terminals say it."""

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from kohakuterrarium.core.config.words import translated
from kohakuterrarium.core.conversation.file_note import GUARD, LEFT_OUT

UNLOCK = "KT_SANDBOX_ALLOW_UNLOCK=1"

FAILED = "{name}: the plugin {plugin} failed, so calls are refused until it works again. {error}"
OFF = "Repair it, or switch it off with {command}."
LOCKED = "Repair it. It is locked: to switch it off, start KT again with {setting}."
WITHIN = "It is the one of the sub-agent {agent}: repair it in the config of that."
ELSEWHERE = "This session comes from elsewhere. KT left out what only its file names:"
ALL = "Use all of it in this session, from now on?"
WITH_OPTION = "{option} uses all of it, from then on."
SOME = (
    "{command} shows and uses what was left out of this session from elsewhere: {parts}"
)

WORDS: dict[str, tuple[str, ...]] = {
    FAILED: (
        "{name}：外掛 {plugin} 出錯，在它恢復正常之前，呼叫都會被拒絕。{error}",
        "{name}：插件 {plugin} 出错，在它恢复正常之前，调用都会被拒绝。{error}",
        "{name}: プラグイン {plugin} が失敗したため、直るまで呼び出しは拒否されます。{error}",
        "{name}: 플러그인 {plugin}이(가) 실패해 다시 작동할 때까지 호출이 거부됩니다. {error}",
        "{name}: Das Plugin {plugin} ist gescheitert, daher werden Aufrufe abgelehnt, bis es wieder läuft. {error}",
    ),
    OFF: (
        "請修好它，或用 {command} 把它關掉。",
        "请修好它，或用 {command} 把它关掉。",
        "直すか、{command} でオフにしてください。",
        "고치거나 {command} 명령으로 끄세요.",
        "Repariere es, oder schalte es mit {command} aus.",
    ),
    LOCKED: (
        "請修好它。它已鎖定：要關掉它，請用 {setting} 重新啟動 KT。",
        "请修好它。它已锁定：要关掉它，请用 {setting} 重新启动 KT。",
        "直してください。ロックされているため、オフにするには {setting} を付けて KT を起動し直します。",
        "고치세요. 잠겨 있으므로 끄려면 {setting} 설정으로 KT를 다시 시작해야 합니다.",
        "Repariere es. Es ist gesperrt: Zum Ausschalten KT mit {setting} neu starten.",
    ),
    WITHIN: (
        "它屬於子代理 {agent}：請在那個子代理的設定裡修好它。",
        "它属于子代理 {agent}：请在那个子代理的配置里修好它。",
        "サブエージェント {agent} のものです。その設定で直してください。",
        "하위 에이전트 {agent}의 것입니다. 그 설정에서 고치세요.",
        "Es gehört zum Sub-Agenten {agent}: Repariere es in dessen Konfiguration.",
    ),
    ELSEWHERE: (
        "這個工作階段來自別處。只有它的檔案提到的東西，KT 都沒有使用：",
        "这个会话来自别处。只有它的文件提到的东西，KT 都没有使用：",
        "このセッションはほかの場所から来たものです。そのファイルだけが挙げているものを KT は使っていません：",
        "이 세션은 다른 곳에서 왔습니다. 그 파일에만 적힌 것은 KT가 쓰지 않았습니다:",
        "Diese Sitzung kommt von woanders. KT hat weggelassen, was nur ihre Datei nennt:",
    ),
    ALL: (
        "從現在起，在這個工作階段裡全部使用嗎？",
        "从现在起，在这个会话里全部使用吗？",
        "これからこのセッションですべて使いますか？",
        "이제부터 이 세션에서 모두 사용할까요?",
        "Ab jetzt alles davon in dieser Sitzung verwenden?",
    ),
    WITH_OPTION: (
        "加上 {option} 就會全部使用，之後也是。",
        "加上 {option} 就会全部使用，之后也是。",
        "{option} を付けるとすべて使い、その後も使い続けます。",
        "{option} 옵션을 붙이면 모두 사용하며, 이후에도 계속 사용합니다.",
        "Mit {option} wird alles davon verwendet, auch danach.",
    ),
    SOME: (
        "{command} 可以查看並使用這個外來工作階段略過的東西：{parts}",
        "{command} 可以查看并使用这个外来会话略过的东西：{parts}",
        "{command} で、ほかから来たこのセッションで使っていないものを確認して使えます：{parts}",
        "{command} 명령으로 다른 곳에서 온 이 세션에서 빠진 것을 보고 사용할 수 있습니다: {parts}",
        "{command} zeigt und verwendet, was in dieser Sitzung von woanders weggelassen ist: {parts}",
    ),
    "tool {name}": (
        "工具 {name}",
        "工具 {name}",
        "ツール {name}",
        "도구 {name}",
        "Werkzeug {name}",
    ),
    "plugin {name}": (
        "外掛 {name}",
        "插件 {name}",
        "プラグイン {name}",
        "플러그인 {name}",
        "Plugin {name}",
    ),
    "trigger {name}": (
        "觸發器 {name}",
        "触发器 {name}",
        "トリガー {name}",
        "트리거 {name}",
        "Trigger {name}",
    ),
    "MCP server {name}": (
        "MCP 伺服器 {name}",
        "MCP 服务器 {name}",
        "MCP サーバー {name}",
        "MCP 서버 {name}",
        "MCP-Server {name}",
    ),
    "options of {name}": (
        "{name} 的選項",
        "{name} 的选项",
        "{name} のオプション",
        "{name}의 옵션",
        "Optionen von {name}",
    ),
    "address of the model {name}": (
        "模型 {name} 的位址",
        "模型 {name} 的地址",
        "モデル {name} のアドレス",
        "모델 {name}의 주소",
        "Adresse des Modells {name}",
    ),
    "extra settings of the model {name}": (
        "模型 {name} 的額外設定",
        "模型 {name} 的额外设置",
        "モデル {name} の追加設定",
        "모델 {name}의 추가 설정",
        "zusätzliche Einstellungen des Modells {name}",
    ),
    "search model {name}": (
        "搜尋模型 {name}",
        "搜索模型 {name}",
        "検索モデル {name}",
        "검색 모델 {name}",
        "Suchmodell {name}",
    ),
    "file on another computer": (
        "另一台電腦上的檔案",
        "另一台电脑上的文件",
        "別のコンピューターのファイル",
        "다른 컴퓨터의 파일",
        "Datei auf einem anderen Computer",
    ),
    "working folder": (
        "工作資料夾",
        "工作文件夹",
        "作業フォルダー",
        "작업 폴더",
        "Arbeitsordner",
    ),
    "input {name}": (
        "輸入 {name}",
        "输入 {name}",
        "入力 {name}",
        "입력 {name}",
        "Eingabe {name}",
    ),
    "output {name}": (
        "輸出 {name}",
        "输出 {name}",
        "出力 {name}",
        "출력 {name}",
        "Ausgabe {name}",
    ),
    "switches the sandbox off": (
        "關掉沙盒",
        "关掉沙盒",
        "サンドボックスをオフにする",
        "샌드박스를 끔",
        "schaltet die Sandbox aus",
    ),
    "does not ask before changes": (
        "變更前不先詢問",
        "改动前不先询问",
        "変更の前に確認しない",
        "변경 전에 묻지 않음",
        "fragt vor Änderungen nicht nach",
    ),
    "switches the plugin {name} off": (
        "關掉外掛 {name}",
        "关掉插件 {name}",
        "プラグイン {name} をオフにする",
        "플러그인 {name}을(를) 끔",
        "schaltet das Plugin {name} aus",
    ),
    "loosens the sandbox": (
        "放寬沙盒",
        "放宽沙盒",
        "サンドボックスの制限をゆるめる",
        "샌드박스 제한을 완화함",
        "lockert die Sandbox",
    ),
    "asks before fewer changes": (
        "較少變更會先詢問",
        "较少改动会先询问",
        "確認する変更を減らす",
        "묻는 변경을 줄임",
        "fragt vor weniger Änderungen nach",
    ),
    "changes what the plugin {name} lets through": (
        "改變外掛 {name} 放行的內容",
        "改变插件 {name} 放行的内容",
        "プラグイン {name} が通すものを変える",
        "플러그인 {name}이(가) 허용하는 것을 바꿈",
        "ändert, was das Plugin {name} durchlässt",
    ),
    "never asks before {name}": (
        "使用 {name} 前從不詢問",
        "使用 {name} 前从不询问",
        "{name} の前に確認しない",
        "{name} 사용 전에 묻지 않음",
        "fragt vor {name} nie nach",
    ),
}

_KINDS = {
    "tool": "tool {name}",
    "subagent": "sub-agent {name}",
    "plugin": "plugin {name}",
    "trigger": "trigger {name}",
    "mcp_server": "MCP server {name}",
    "options": "options of {name}",
    "model": "address of the model {name}",
    "model_options": "extra settings of the model {name}",
    "search": "search model {name}",
    "file": "file on another computer",
    "folder": "working folder",
    "input": "input {name}",
    "output": "output {name}",
    "guard_off.sandbox": "switches the sandbox off",
    "guard_off.permgate": "does not ask before changes",
    "guard_off": "switches the plugin {name} off",
    "guard_options.sandbox": "loosens the sandbox",
    "guard_options.permgate": "asks before fewer changes",
    "guard_options": "changes what the plugin {name} lets through",
    "allowed": "never asks before {name}",
}

Say = Callable[..., str]


def part_named(part: Mapping[str, str], say: Say) -> str:
    """What a part is and is called."""
    kind, name = part["kind"], part["name"]
    found = _KINDS.get(f"{kind}.{name}") or _KINDS.get(kind, "{name}")
    return say(found, name=name)


def part_line(part: Mapping[str, str], say: Say) -> str:
    """A part with its exact command, module, address or options."""
    named = part_named(part, say)
    return f"{named}: {part['runs']}" if part["runs"] else named


def guard_lines(name: str, guard: Mapping[str, Any], say: Say) -> tuple[str, str]:
    """What the creature ``name`` cannot do because of a guard, and what helps."""
    failed = say(
        FAILED, name=name, plugin=guard["plugin"], error=translated(guard["error"])
    )
    if guard.get("within"):
        helps = say(WITHIN, agent=guard["within"])
    elif guard.get("locked"):
        helps = say(LOCKED, setting=UNLOCK)
    else:
        helps = say(OFF, command=f"/plugin disable {guard['plugin']}")
    return failed, helps


def parts_in(standing: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    """The parts that are left out, each one once."""
    found = [
        part for one in standing if one["kind"] == LEFT_OUT for part in one["parts"]
    ]
    return list(
        {(one["kind"], one["name"], one["runs"]): one for one in found}.values()
    )


def guards_in(standing: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The guards that fail."""
    return [one for one in standing if one["kind"] == GUARD]


def beside_guards(
    notes: Iterable[str], guards: Iterable[Mapping[str, Any]]
) -> list[str]:
    """The notes on a config without those whose fault one of the failing guards tells."""
    failing = [(f"plugin {one['plugin']!r} ", one["error"]) for one in guards]
    return [
        note
        for note in notes
        if not any(plugin in note and error in note for plugin, error in failing)
    ]


__all__ = [
    "ALL",
    "ELSEWHERE",
    "SOME",
    "WITH_OPTION",
    "WORDS",
    "beside_guards",
    "guard_lines",
    "guards_in",
    "part_line",
    "part_named",
    "parts_in",
]
