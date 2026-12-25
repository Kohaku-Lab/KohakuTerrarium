"""What is said of a session that another KT has open, in the languages of the user.

An English sentence is its own key; its translations are in the order zh-TW, zh-CN, ja,
ko, de.
"""

from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.sentences import LANGUAGES, Table
from kohakuterrarium.utils.wording.template import values_of

OPEN = "This session is open in {name} (process {pid}). Go on with it there, or close it there first. Its file: {path}"
# The same in a list.
OPEN_IN = "open in {name}"

# What has it open: ``utils.process_name``, or a command such as `kt run`.
HOLDERS: Table = {
    "the KohakuTerrarium app": (
        "KohakuTerrarium app",
        "KohakuTerrarium 应用",
        "KohakuTerrarium アプリ",
        "KohakuTerrarium 앱",
        "der KohakuTerrarium-App",
    ),
    "the KohakuTerrarium server on port {port}": (
        "連接埠 {port} 的 KohakuTerrarium 伺服器",
        "端口 {port} 的 KohakuTerrarium 服务器",
        "ポート {port} の KohakuTerrarium サーバー",
        "포트 {port}의 KohakuTerrarium 서버",
        "dem KohakuTerrarium-Server an Port {port}",
    ),
    "`{command}`": (
        "終端機的 `{command}`",
        "终端的 `{command}`",
        "ターミナルの `{command}`",
        "터미널의 `{command}`",
        "`{command}` in einem Terminal",
    ),
    "another process": (
        "另一個 process",
        "另一个进程",
        "別のプロセス",
        "다른 프로세스",
        "einem anderen Prozess",
    ),
}
WORDS: Table = {
    OPEN_IN: (
        "開在：{name}",
        "在{name}里开着",
        "{name}で開いています",
        "{name}에서 열려 있음",
        "offen in {name}",
    ),
    OPEN: (
        "這份紀錄已經在別處開著：{name}（PID {pid}）。請在那裡接著做，或先在那裡關掉。它的檔案：{path}",
        "这个对话已经在别处打开：{name}（进程 {pid}）。请在那里接着做，或先在那里关掉它。它的文件：{path}",
        "このセッションは別の場所で開かれています：{name}（プロセス {pid}）。そちらで続けるか、先にそちらで閉じてください。ファイル：{path}",
        "이 세션은 다른 곳에서 열려 있습니다: {name}(프로세스 {pid}). 거기서 이어 가거나 먼저 거기서 닫으세요. 파일: {path}",
        "Diese Sitzung ist in {name} (Prozess {pid}) geöffnet. Mach dort weiter oder schließ sie zuerst dort. Ihre Datei: {path}",
    ),
}


def _in(table: Table, text: str, language: str) -> str:
    """``text`` in ``language``, "" when ``table`` does not have it."""
    for sentence, others in table.items():
        if (values := values_of(sentence, text)) is not None:
            if name := values.get("name"):
                values["name"] = _in(HOLDERS, name, language) or name
            return others[LANGUAGES.index(language)].format(**values)
    return ""


def translated(text: str) -> str:
    """``text`` in the language of the terminal; "" when it is no sentence of these."""
    language = system_language()
    return _in(WORDS, text, language) if language in LANGUAGES else ""


def in_all_languages(text: str) -> dict[str, str]:
    """``text`` in every language, empty when it is no sentence of these."""
    said = {language: _in(WORDS, text, language) for language in LANGUAGES}
    return said if all(said.values()) else {}


__all__ = ["HOLDERS", "OPEN", "OPEN_IN", "WORDS", "in_all_languages", "translated"]
