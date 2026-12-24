"""What stands around the question of Windows for the password, in the user's language."""

_WORDS = {
    "en": (
        "KohakuTerrarium: second Windows seat",
        "Enter your Windows password, not the PIN. Windows asks for it; KohakuTerrarium "
        "does not see it.",
    ),
    "zh-TW": (
        "KohakuTerrarium：第二個 Windows 座位",
        "請輸入 Windows 密碼，不是 PIN。這是 Windows 在問，KohakuTerrarium 看不到密碼。",
    ),
    "zh-CN": (
        "KohakuTerrarium：第二个 Windows 座位",
        "请输入 Windows 密码，不是 PIN。这是 Windows 在问，KohakuTerrarium 看不到密码。",
    ),
    "ja": (
        "KohakuTerrarium：Windows の 2 つ目の席",
        "PIN ではなく Windows のパスワードを入力してください。尋ねているのは Windows で、"
        "KohakuTerrarium からは見えません。",
    ),
    "ko": (
        "KohakuTerrarium: 두 번째 Windows 자리",
        "PIN이 아니라 Windows 암호를 입력하세요. 묻는 것은 Windows이며 KohakuTerrarium은 "
        "암호를 볼 수 없습니다.",
    ),
    "de": (
        "KohakuTerrarium: zweiter Windows-Platz",
        "Gib dein Windows-Passwort ein, nicht die PIN. Windows fragt danach; "
        "KohakuTerrarium sieht es nicht.",
    ),
}
_TRADITIONAL = ("zh-tw", "zh-hk", "zh-mo", "zh-hant")


def words_in(language: str) -> tuple[str, str]:
    """The title and the line above the question; English for any other language."""
    name = language.lower()
    if name.startswith("zh"):
        return _WORDS["zh-TW" if name.startswith(_TRADITIONAL) else "zh-CN"]
    return _WORDS.get(name.partition("-")[0], _WORDS["en"])
