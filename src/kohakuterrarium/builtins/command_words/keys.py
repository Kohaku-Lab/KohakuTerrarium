"""What ``/model key`` says."""

# In the order of the other tables: zh-TW, zh-CN, ja, ko, de.
WORDS = {
    "The key it uses: /model key": (
        "使用的金鑰：/model key",
        "使用的密钥：/model key",
        "使うキー：/model key",
        "사용하는 키: /model key",
        "Der Schlüssel dafür: /model key",
    ),
    "Key": ("金鑰", "密钥", "キー", "키", "Schlüssel"),
    "Key 1": ("金鑰 1", "密钥 1", "キー 1", "키 1", "Schlüssel 1"),
    "in use": ("使用中", "使用中", "使用中", "사용 중", "wird benutzt"),
    "rests for a moment": (
        "暫時休息",
        "暂时休息",
        "一時休止中",
        "잠시 쉬는 중",
        "ruht kurz",
    ),
    "nothing left": (
        "額度用完了",
        "额度已用完",
        "残高なし",
        "잔액 없음",
        "aufgebraucht",
    ),
    "not accepted": (
        "服務不接受",
        "服务不接受",
        "受け付けられません",
        "거부됨",
        "nicht angenommen",
    ),
    "The model here is not used with a key.": (
        "這裡的模型不需要金鑰。",
        "这里的模型不使用密钥。",
        "ここのモデルはキーを使いません。",
        "여기 모델은 키를 쓰지 않습니다.",
        "Das Modell hier braucht keinen Schlüssel.",
    ),
    "There is no key “{key}” here.": (
        "這裡沒有「{key}」這把金鑰。",
        "这里没有密钥“{key}”。",
        "「{key}」というキーはありません。",
        "‘{key}’라는 키가 없습니다.",
        "Einen Schlüssel „{key}“ gibt es hier nicht.",
    ),
    "The keys are used in the order of Settings.": (
        "金鑰會照設定裡的順序使用。",
        "密钥会按设置中的顺序使用。",
        "キーは設定の順番どおりに使われます。",
        "키는 설정에 있는 순서대로 사용됩니다.",
        "Die Schlüssel werden in der Reihenfolge der Einstellungen benutzt.",
    ),
    "This key comes first now: {key}": (
        "現在優先使用這把金鑰：{key}",
        "现在优先使用这个密钥：{key}",
        "これからはこのキーを優先します：{key}",
        "이제 이 키를 먼저 사용합니다: {key}",
        "Dieser Schlüssel kommt jetzt zuerst: {key}",
    ),
    "Keys of {provider}, in their order:": (
        "{provider} 的金鑰，依使用順序：",
        "{provider} 的密钥，按使用顺序：",
        "{provider} のキー（使う順）：",
        "{provider}의 키(사용 순서):",
        "Schlüssel von {provider} in ihrer Reihenfolge:",
    ),
    "In the order of Settings": (
        "照設定裡的順序",
        "按设置中的顺序",
        "設定の順番どおり",
        "설정에 있는 순서대로",
        "In der Reihenfolge der Einstellungen",
    ),
    "Choose: /model key <name>, or default to follow Settings": (
        "選擇：/model key <名稱>，或用 default 照設定裡的順序",
        "选择：/model key <名称>，或用 default 按设置中的顺序",
        "選ぶ：/model key <名前>、設定に従うなら default",
        "선택: /model key <이름>, 설정을 따르려면 default",
        "Wählen: /model key <Name>, oder default wie in den Einstellungen",
    ),
}


def words(place: int) -> dict[str, str]:
    """The sentences of the language at ``place`` in ``WORDS``."""
    return {sentence: said[place] for sentence, said in WORDS.items()}


__all__ = ["WORDS", "words"]
