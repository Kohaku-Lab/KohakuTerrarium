"""What is said of a session that somebody has open, in the languages of the user.

An English sentence is its own key; its translations are in the order zh-TW, zh-CN, ja,
ko, de.
"""

from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.sentences import LANGUAGES, Table
from kohakuterrarium.utils.wording.template import values_of

OPEN = "This session is open in {name} (process {pid}). Go on with it there, or close it there first. Its file: {path}"
# This KT itself has it open, or writes to it for a moment.
HERE = "Session is open in this process (pid {pid}): {path}. Stop it first."
CHANGING = "Session is being changed: {path}. Try again in a moment."
# What a page says of each: no process and no file.
PLAIN = {
    OPEN: "This session is open in {name}. Go on with it there, or close it there first.",
    HERE: "KohakuTerrarium still uses this session for something else. Try again in a moment; if that does not help, start KohakuTerrarium again.",
    CHANGING: "This session is being changed right now. Try again in a moment.",
}
# In a list.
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
        "开在：{name}",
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
    PLAIN[OPEN]: (
        "這份紀錄已經在別處開著：{name}。請在那裡接著做，或先在那裡關掉。",
        "这个对话已经在别处打开：{name}。请在那里接着做，或先在那里关掉它。",
        "このセッションは別の場所で開かれています：{name}。そちらで続けるか、先にそちらで閉じてください。",
        "이 세션은 다른 곳에서 열려 있습니다: {name}. 거기서 이어 가거나 먼저 거기서 닫으세요.",
        "Diese Sitzung ist in {name} geöffnet. Mach dort weiter oder schließ sie zuerst dort.",
    ),
    PLAIN[HERE]: (
        "KohakuTerrarium 還在用這份紀錄做別的事。請稍後再試；如果還是不行，請重新啟動 KohakuTerrarium。",
        "KohakuTerrarium 还在用这个对话做别的事。请稍后再试；如果还是不行，请重新启动 KohakuTerrarium。",
        "KohakuTerrarium がこのセッションを別の処理で使っています。少し待ってからもう一度お試しください。それでも開けないときは KohakuTerrarium を再起動してください。",
        "KohakuTerrarium이 이 세션을 다른 작업에 쓰고 있습니다. 잠시 후 다시 시도하세요. 그래도 안 되면 KohakuTerrarium을 다시 시작하세요.",
        "KohakuTerrarium verwendet diese Sitzung noch für etwas anderes. Versuch es gleich noch einmal; hilft das nicht, starte KohakuTerrarium neu.",
    ),
    PLAIN[CHANGING]: (
        "這份紀錄正在修改中，請稍後再試。",
        "这个对话正在修改中，请稍后再试。",
        "このセッションは変更中です。少し待ってからもう一度お試しください。",
        "이 세션은 지금 변경 중입니다. 잠시 후 다시 시도하세요.",
        "Diese Sitzung wird gerade geändert. Versuch es gleich noch einmal.",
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


def _plain(text: str) -> str:
    """What a page says instead of ``text``, in English; "" when it says the same."""
    for sentence, plain in PLAIN.items():
        if (values := values_of(sentence, text)) is not None:
            return plain.format(**values)
    return ""


def translated(text: str) -> str:
    """``text`` in the language of the terminal; "" when it is no sentence of these."""
    language = system_language()
    if language not in LANGUAGES:
        return ""
    return _in(WORDS, text, language) or _in(WORDS, _plain(text), language)


def in_all_languages(text: str) -> dict[str, str]:
    """``text`` as a page says it in every language, empty when it is no sentence of
    these; ``en`` is there when that is not ``text`` itself."""
    plain = _plain(text)
    said = {language: _in(WORDS, plain or text, language) for language in LANGUAGES}
    if not all(said.values()):
        return {}
    return {"en": plain, **said} if plain else said


__all__ = [
    "CHANGING",
    "HERE",
    "HOLDERS",
    "OPEN",
    "OPEN_IN",
    "PLAIN",
    "WORDS",
    "in_all_languages",
    "translated",
]
