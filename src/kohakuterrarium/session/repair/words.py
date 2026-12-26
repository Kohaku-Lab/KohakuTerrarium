"""What is said of a damaged session file, in the languages of the user.

An English sentence is its own key; its translations are in the order zh-TW, zh-CN, ja,
ko, de. The page has the same in ``platform/i18n/locales/sessions/historyList.js``.
"""

from kohakuterrarium.utils.wording.sentences import LANGUAGES
from kohakuterrarium.utils.wording.template import values_of

UNREADABLE = "unreadable"
REPAIRABLE = "repairable"

# By the kind of damage: a whole sentence, and what stands in a row beside the name.
SENTENCES = {
    UNREADABLE: "The file {name} is damaged and cannot be opened",
    REPAIRABLE: "The file {name} is damaged; resuming the session recovers what can still be read",
}
ROWS = {
    UNREADABLE: "the file is damaged and cannot be opened",
    REPAIRABLE: "the file is damaged; resuming recovers what can still be read",
}

WORDS: dict[str, tuple[str, ...]] = {
    SENTENCES[UNREADABLE]: (
        "檔案 {name} 已損壞，無法開啟",
        "文件 {name} 已损坏，无法打开",
        "ファイル {name} は壊れていて開けません",
        "파일 {name}이(가) 손상되어 열 수 없습니다",
        "Die Datei {name} ist beschädigt und lässt sich nicht öffnen",
    ),
    SENTENCES[REPAIRABLE]: (
        "檔案 {name} 已損壞；接著做的時候會救回還讀得到的內容",
        "文件 {name} 已损坏；继续这个对话时会找回还能读到的内容",
        "ファイル {name} は壊れています。セッションを再開すると、まだ読める内容が復元されます",
        "파일 {name}이(가) 손상되었습니다. 세션을 재개하면 아직 읽을 수 있는 내용을 복구합니다",
        "Die Datei {name} ist beschädigt; beim Fortsetzen der Sitzung wird gerettet, was noch lesbar ist",
    ),
    ROWS[UNREADABLE]: (
        "檔案已損壞，無法開啟",
        "文件已损坏，无法打开",
        "ファイルが壊れていて開けません",
        "파일이 손상되어 열 수 없습니다",
        "die Datei ist beschädigt und lässt sich nicht öffnen",
    ),
    ROWS[REPAIRABLE]: (
        "檔案已損壞；接著做的時候會救回還讀得到的內容",
        "文件已损坏；继续时会找回还能读到的内容",
        "ファイルが壊れています。再開すると、まだ読める内容が復元されます",
        "파일이 손상되었습니다. 재개하면 아직 읽을 수 있는 내용을 복구합니다",
        "die Datei ist beschädigt; beim Fortsetzen wird gerettet, was noch lesbar ist",
    ),
}


def in_all_languages(text: str) -> dict[str, str]:
    """``text`` in every language, empty when it is no sentence of these."""
    for sentence, others in WORDS.items():
        if (values := values_of(sentence, text)) is not None:
            said = (one.format(**values) for one in others)
            return dict(zip(LANGUAGES, said, strict=True))
    return {}
