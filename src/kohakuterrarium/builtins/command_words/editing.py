"""What showing the options of a module and editing them in a text editor says."""

# In the order zh-TW, zh-CN, ja, ko, de.
WORDS: dict[str, tuple[str, ...]] = {
    "The editor {editor} could not be started: {why}": (
        "編輯器 {editor} 無法啟動：{why}",
        "编辑器 {editor} 无法启动：{why}",
        "エディター {editor} を起動できませんでした: {why}",
        "편집기 {editor}을(를) 시작할 수 없습니다: {why}",
        "Der Editor {editor} ließ sich nicht starten: {why}",
    ),
    "The editor ended with an error ({code}). Nothing was changed.": (
        "編輯器結束時出錯（{code}）。什麼都沒有改。",
        "编辑器结束时出错（{code}）。什么都没有改。",
        "エディターがエラーで終わりました（{code}）。何も変えていません。",
        "편집기가 오류로 끝났습니다({code}). 아무것도 바뀌지 않았습니다.",
        "Der Editor endete mit einem Fehler ({code}). Nichts wurde geändert.",
    ),
    "What you saved is not valid YAML, so nothing was changed: {why}": (
        "存下的內容不是正確的 YAML，所以什麼都沒有改：{why}",
        "存下的内容不是正确的 YAML，所以什么都没有改：{why}",
        "保存した内容が正しい YAML ではないため、何も変えていません: {why}",
        "저장한 내용이 올바른 YAML이 아니어서 아무것도 바꾸지 않았습니다: {why}",
        "Das Gespeicherte ist kein gültiges YAML, deshalb wurde nichts geändert: {why}",
    ),
    "What you saved has no line of the form name: value, so nothing was changed.": (
        "存下的內容裡沒有「名稱: 值」這樣的行，所以什麼都沒有改。",
        "存下的内容里没有“名称: 值”这样的行，所以什么都没有改。",
        "「名前: 値」の形の行がないため、何も変えていません。",
        "'이름: 값' 형식의 줄이 없어 아무것도 바꾸지 않았습니다.",
        "Darin steht keine Zeile der Form Name: Wert, deshalb wurde nichts geändert.",
    ),
    "Change the values below. Saving takes them, closing without saving keeps the old ones.": (
        "改下面的值。存檔就會生效，不存檔直接關掉就維持原樣。",
        "改下面的值。存盘就会生效，不存盘直接关掉就保持原样。",
        "下の値を変えてください。保存すると反映され、保存せずに閉じると元のままです。",
        "아래 값을 바꾸세요. 저장하면 적용되고, 저장하지 않고 닫으면 그대로 남습니다.",
        "Ändere die Werte unten. Speichern übernimmt sie, Schließen ohne Speichern lässt alles, wie es war.",
    ),
    "kind: {kind}": (
        "種類：{kind}",
        "种类：{kind}",
        "種類: {kind}",
        "종류: {kind}",
        "Art: {kind}",
    ),
    "string": ("文字", "文字", "文字列", "글자", "Text"),
    "int": ("整數", "整数", "整数", "정수", "ganze Zahl"),
    "float": ("數字", "数字", "数値", "숫자", "Zahl"),
    "bool": ("開或關", "开或关", "オンかオフ", "켜기 또는 끄기", "ein oder aus"),
    "enum": ("選一個", "选一个", "1 つ選ぶ", "하나 고르기", "eines davon"),
    "dict": ("名稱和值", "名称和值", "名前と値", "이름과 값", "Namen und Werte"),
    "list": ("清單", "列表", "リスト", "목록", "Liste"),
}


def words(nth: int) -> dict[str, str]:
    """The sentences in the ``nth`` language."""
    return {english: translated[nth] for english, translated in WORDS.items()}


__all__ = ["WORDS", "words"]
