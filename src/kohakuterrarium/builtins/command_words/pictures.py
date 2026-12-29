"""What ``/model pictures`` and the settings for pictures say."""

# In the order of the other tables: zh-TW, zh-CN, ja, ko, de.
WORDS = {
    "List models or switch: /model [name], for pictures /model pictures": (
        "列出或更換模型：/model [名稱]，畫圖用的模型用 /model pictures",
        "列出或切换模型：/model [名称]，画图用的模型用 /model pictures",
        "モデルを一覧・切り替え：/model [名前]、画像用は /model pictures",
        "모델을 보거나 바꿉니다: /model [이름], 이미지용은 /model pictures",
        "Modelle zeigen oder wechseln: /model [Name], für Bilder /model pictures",
    ),
    "The model that draws: /model pictures": (
        "畫圖用的模型：/model pictures",
        "画图用的模型：/model pictures",
        "画像を描くモデル：/model pictures",
        "이미지를 그리는 모델: /model pictures",
        "Das Modell, das zeichnet: /model pictures",
    ),
    "Pictures": ("圖片", "图片", "画像", "이미지", "Bilder"),
    "Pictures: {model}": (
        "圖片：{model}",
        "图片：{model}",
        "画像：{model}",
        "이미지: {model}",
        "Bilder: {model}",
    ),
    "Last pictures that go along: {count}": (
        "一起送出的最近圖片：{count}",
        "一起发送的最近图片：{count}",
        "一緒に送る直近の画像：{count}",
        "함께 보내는 최근 이미지: {count}",
        "Letzte Bilder, die mitgehen: {count}",
    ),
    "the creature decides": (
        "生物自己決定",
        "生物自己决定",
        "クリーチャーが決める",
        "크리처가 정함",
        "die Kreatur entscheidet",
    ),
    "no pictures": (
        "不送圖片",
        "不发送图片",
        "送らない",
        "보내지 않음",
        "keine Bilder",
    ),
    "chosen in this conversation": (
        "在這段對話裡選的",
        "在这个对话里选的",
        "この会話で選んだもの",
        "이 대화에서 고름",
        "in diesem Gespräch gewählt",
    ),
    "from the creature's config": (
        "生物的設定檔寫的",
        "生物配置里指定的",
        "クリーチャーの設定ファイルより",
        "크리처 설정 파일에서",
        "aus der Konfiguration der Kreatur",
    ),
    "as in Settings": (
        "照「設定」",
        "跟随“设置”",
        "設定のとおり",
        "설정대로",
        "wie in den Einstellungen",
    ),
    "the one you are signed in to": (
        "用你已經登入的服務",
        "使用已登录的服务",
        "サインイン済みのサービス",
        "로그인된 서비스",
        "der Dienst, bei dem du angemeldet bist",
    ),
    "none yet": (
        "還沒有",
        "还没有",
        "まだない",
        "아직 없음",
        "noch keiner",
    ),
    "This creature has no tool for pictures.": (
        "這隻生物沒有畫圖的工具。",
        "这只生物没有画图的工具。",
        "このクリーチャーには画像のツールがありません。",
        "이 크리처에는 이미지 도구가 없습니다.",
        "Diese Kreatur hat kein Werkzeug für Bilder.",
    ),
    "No service that draws is signed in or has a key.": (
        "還沒有登入任何會畫圖的服務，也沒有設定金鑰。",
        "尚未登录任何支持绘图的供应商，也未配置对应密钥。",
        "画像を描けるサービスにサインインしておらず、キーもありません。",
        "이미지를 그리는 서비스에 로그인하지 않았고 키도 없습니다.",
        "Bei keinem Dienst, der zeichnet, besteht eine Anmeldung oder ein Schlüssel.",
    ),
    "Say how many: /model pictures last 0-16, creature or default": (
        "請說要幾張：/model pictures last 0-16、creature 或 default",
        "请指定张数：/model pictures last 0-16、creature 或 default",
        "枚数を指定してください：/model pictures last 0-16、creature、default",
        "몇 장인지 적으세요: /model pictures last 0-16, creature 또는 default",
        "Sag, wie viele: /model pictures last 0-16, creature oder default",
    ),
    "Switch: /model pictures <provider>/<model>, or default to follow Settings; "
    "/model pictures last 0-16, creature or default": (
        "更換：/model pictures <供應商>/<模型>，default 是照「設定」；"
        "/model pictures last 0-16、creature 或 default",
        "切换：/model pictures <供应商>/<模型>，default 是按“设置”；"
        "/model pictures last 0-16、creature 或 default",
        "切り替え：/model pictures <プロバイダー>/<モデル>、default で設定に従う；"
        "/model pictures last 0-16、creature、default",
        "바꾸기: /model pictures <제공자>/<모델>, default는 설정대로; "
        "/model pictures last 0-16, creature 또는 default",
        "Wechseln: /model pictures <Anbieter>/<Modell>, default folgt den "
        "Einstellungen; /model pictures last 0-16, creature oder default",
    ),
}


def words(place: int) -> dict[str, str]:
    """The sentences of the language at ``place`` in ``WORDS``."""
    return {sentence: said[place] for sentence, said in WORDS.items()}


__all__ = ["WORDS", "words"]
