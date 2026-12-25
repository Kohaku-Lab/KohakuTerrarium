"""What KT itself writes into a chat, in the language of the people there."""

import re

SORRY: dict[str, str] = {
    "en": "⚠️ I could not answer just now. I keep trying and answer as soon as it "
    "works; KT shows the reason.",
    "zh-TW": "⚠️ 我剛才沒能回答。我會自己再試，恢復後馬上回覆你；原因可以在 KT 裡看到。",
    "zh-CN": "⚠️ 我刚才没能回答。我会自己再试，恢复后马上回复你；原因可以在 KT 里看到。",
    "ja": "⚠️ 今は答えられませんでした。自動でやり直し、直りしだいお返事します。理由は KT で確認できます。",
    "ko": "⚠️ 방금은 답하지 못했습니다. 계속 다시 시도하고, 되는 대로 답하겠습니다. "
    "이유는 KT에서 볼 수 있습니다.",
    "de": "⚠️ Ich konnte gerade nicht antworten. Ich versuche es weiter und antworte, "
    "sobald es geht; den Grund zeigt KT.",
}
LIMIT: dict[str, str] = {
    "en": "⏸️ My money limit of ${limit} is reached, so I have stopped. Write /more "
    "here and I go on with ${more} more.",
    "zh-TW": "⏸️ 我的金額上限 ${limit} 已到，所以先停下來了。在這裡回 /more，"
    "我就能再用 ${more} 繼續。",
    "zh-CN": "⏸️ 我的金额上限 ${limit} 已到，所以先停下来了。在这里回 /more，"
    "我就能再用 ${more} 继续。",
    "ja": "⏸️ 金額の上限 ${limit} に達したので止まりました。ここに /more と書くと、"
    "あと ${more} 使って続けます。",
    "ko": "⏸️ 금액 한도 ${limit}에 도달해서 멈췄습니다. 여기에 /more라고 쓰면 "
    "${more}를 더 써서 계속합니다.",
    "de": "⏸️ Meine Geldgrenze von ${limit} ist erreicht, deshalb habe ich angehalten. "
    "Schreib hier /more, dann mache ich mit ${more} mehr weiter.",
}
NOT_ACCEPTED: dict[str, str] = {
    "en": "⚠️ A message was not accepted here. You can read it in KT.",
    "zh-TW": "⚠️ 有一則訊息這裡不接受，可以在 KT 裡看到。",
    "zh-CN": "⚠️ 有一条消息这里不接受，可以在 KT 里看到。",
    "ja": "⚠️ ここでは受け付けられなかったメッセージがあります。KT で読めます。",
    "ko": "⚠️ 여기서 받아들여지지 않은 메시지가 있습니다. KT에서 볼 수 있습니다.",
    "de": "⚠️ Eine Nachricht wurde hier nicht angenommen. In KT ist sie zu lesen.",
}
MORE_WAITS: dict[str, str] = {
    "en": "⏳ There is more. Write anything here, then it comes.",
    "zh-TW": "⏳ 還有後續。在這裡隨便回一句，就會送來。",
    "zh-CN": "⏳ 还有后续。在这里随便回一句，就会发来。",
    "ja": "⏳ 続きがあります。ここに何か書くと届きます。",
    "ko": "⏳ 이어지는 내용이 있습니다. 여기에 아무 말이나 쓰면 도착합니다.",
    "de": "⏳ Es geht noch weiter. Schreib hier irgendetwas, dann kommt es.",
}
CONNECTED: dict[str, str] = {
    "en": "✅ Connected to KohakuTerrarium.",
    "zh-TW": "✅ 已連接到 KohakuTerrarium。",
    "zh-CN": "✅ 已连接到 KohakuTerrarium。",
    "ja": "✅ KohakuTerrarium に接続しました。",
    "ko": "✅ KohakuTerrarium에 연결되었습니다.",
    "de": "✅ Mit KohakuTerrarium verbunden.",
}
HELLO: dict[str, str] = {
    "en": "👋 {name} is here, from your KohakuTerrarium. Write to me here any time: "
    "words, pictures, files.",
    "zh-TW": "👋 我是 {name}，從你的 KohakuTerrarium 來的。之後可以直接在這裡找我，"
    "文字、圖片、檔案都行。",
    "zh-CN": "👋 我是 {name}，来自你的 KohakuTerrarium。之后可以直接在这里找我，"
    "文字、图片、文件都行。",
    "ja": "👋 KohakuTerrarium の {name} です。文章も画像もファイルも、いつでもここに送ってください。",
    "ko": "👋 당신의 KohakuTerrarium에서 온 {name}입니다. 글, 사진, 파일 모두 "
    "언제든 여기로 보내 주세요.",
    "de": "👋 {name} ist da, aus deinem KohakuTerrarium. Schreib mir hier jederzeit: "
    "Text, Bilder, Dateien.",
}
LANGUAGES = tuple(SORRY)

_KANA = re.compile(r"[\u3041-\u30ff]")
_HANGUL = re.compile(r"[\uac00-\ud7a3]")
_HAN = re.compile(r"[\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")
# Frequent characters that only one of the two ways to write Chinese has.
_SIMPLIFIED = frozenset("们这个来时说对会过还没为什样么现开关问间让给请吗吧应该无发经")
_TRADITIONAL = frozenset("們這個來時說對會過還沒為什樣麼現開關問間讓給請嗎應該無發經")


def text_language(setup: str) -> str:
    """``setup`` where there are texts for it, else English."""
    return setup if setup in LANGUAGES else "en"


def language_of(text: str, setup: str) -> str:
    """The language ``text`` is written in; ``setup`` decides where that is open."""
    setup = text_language(setup)
    if _KANA.search(text):
        return "ja"
    if _HANGUL.search(text):
        return "ko"
    if _HAN.search(text):
        simplified = len(set(text) & (_SIMPLIFIED - _TRADITIONAL))
        traditional = len(set(text) & (_TRADITIONAL - _SIMPLIFIED))
        if simplified != traditional:
            return "zh-CN" if simplified > traditional else "zh-TW"
        return setup if setup in ("zh-TW", "zh-CN", "ja") else "zh-CN"
    if _LATIN.search(text):
        return setup if setup in ("en", "de") else "en"
    return setup


__all__ = [
    "CONNECTED",
    "HELLO",
    "LANGUAGES",
    "LIMIT",
    "MORE_WAITS",
    "NOT_ACCEPTED",
    "SORRY",
    "language_of",
    "text_language",
]
