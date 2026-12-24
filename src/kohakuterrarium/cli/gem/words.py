"""What ``kt gem connect`` says on the way, in the language of the user."""

from typing import Any

from kohakuterrarium.utils.language import system_language

_LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")
WORDS = {
    "Chat app": ("聊天軟體", "聊天软件", "チャットアプリ", "채팅 앱", "Chat-App"),
    "Token (it is not shown): ": (
        "Token（不會顯示）：",
        "Token（不会显示）：",
        "トークン（表示されません）: ",
        "토큰(표시되지 않음): ",
        "Token (wird nicht angezeigt): ",
    ),
    "{name} is connected.": (
        "{name} 已連接。",
        "{name} 已连接。",
        "{name} を接続しました。",
        "{name}이(가) 연결되었습니다.",
        "{name} ist verbunden.",
    ),
    "Open this link and press Start: {url}": (
        "打開這個連結，按「開始」：{url}",
        "打开这个链接，按“开始”：{url}",
        "このリンクを開いて「開始」を押してください: {url}",
        "이 링크를 열고 '시작'을 누르세요: {url}",
        "Öffne diesen Link und drücke „Starten“: {url}",
    ),
    "Send this to {name}, so that it knows you: {code}": (
        "把這個傳給 {name}，讓它認得你：{code}",
        "把这个发给 {name}，让它认得你：{code}",
        "これを {name} に送ると、あなただと分かります: {code}",
        "{name}에게 이것을 보내면 당신을 알아봅니다: {code}",
        "Schick das an {name}, damit es dich kennt: {code}",
    ),
    "To have it in a server or group, open: {url}": (
        "要讓它進伺服器或群組，打開：{url}",
        "要让它进服务器或群组，打开：{url}",
        "サーバーやグループに入れるには、こちらを開きます: {url}",
        "서버나 그룹에 넣으려면 여세요: {url}",
        "Für einen Server oder eine Gruppe öffne: {url}",
    ),
    "Then write to {name}: a direct message, or @{name} in a channel.": (
        "然後寫訊息給 {name}：私訊，或在頻道裡寫 @{name}。",
        "然后写消息给 {name}：私信，或在频道里写 @{name}。",
        "それから {name} に書いてください。ダイレクトメッセージか、チャンネルで @{name} です。",
        "그런 다음 {name}에게 쓰세요. 다이렉트 메시지나 채널에서 @{name}입니다.",
        "Schreib dann an {name}: eine Direktnachricht, oder @{name} in einem Kanal.",
    ),
    "Waiting for it; ctrl+c leaves, and it works all the same.": (
        "正在等你完成；按 ctrl+c 可以離開，之後照樣有效。",
        "正在等你完成；按 ctrl+c 可以离开，之后照样有效。",
        "待っています。ctrl+c で離れても、そのまま使えます。",
        "기다리는 중입니다. ctrl+c로 나가도 그대로 작동합니다.",
        "Warte darauf; ctrl+c beendet das Warten, es klappt trotzdem.",
    ),
}


def say(text: str, **values: Any) -> str:
    language = system_language()
    if language in _LANGUAGES:
        text = WORDS[text][_LANGUAGES.index(language)]
    return text.format(**values) if values else text


__all__ = ["WORDS", "say"]
