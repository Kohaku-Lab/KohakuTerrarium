"""What the plain terminal says beside what a creature writes."""

WORDS: dict[str, tuple[str, ...]] = {
    "resumed session": (
        "繼續的工作階段",
        "继续的会话",
        "再開したセッション",
        "이어서 연 세션",
        "fortgesetzte Sitzung",
    ),
    "{n} turn": ("{n} 輪", "{n} 轮", "{n} ターン", "{n}턴", "{n} Runde"),
    "{n} turns": ("{n} 輪", "{n} 轮", "{n} ターン", "{n}턴", "{n} Runden"),
    "choose": ("選擇", "选择", "選ぶ", "선택", "wählen"),
    "Error: {error}": (
        "錯誤：{error}",
        "错误：{error}",
        "エラー: {error}",
        "오류: {error}",
        "Fehler: {error}",
    ),
    "side conversation": (
        "旁支對話",
        "旁支对话",
        "脇の会話",
        "곁가지 대화",
        "Nebengespräch",
    ),
    "it goes on here": (
        "從這裡繼續",
        "从这里继续",
        "ここから続きます",
        "여기서 이어집니다",
        "hier geht es weiter",
    ),
    "tools: {names}": (
        "工具：{names}",
        "工具：{names}",
        "ツール：{names}",
        "도구: {names}",
        "Werkzeuge: {names}",
    ),
    "Are you sure?": (
        "確定嗎？",
        "确定吗？",
        "よろしいですか？",
        "정말입니까?",
        "Bist du sicher?",
    ),
    "Type a number (1 to {n}) or a name; enter alone cancels.": (
        "請輸入號碼（1 到 {n}）或名稱；直接按 enter 就取消。",
        "请输入号码（1 到 {n}）或名称；直接按 enter 就取消。",
        "番号（1〜{n}）か名前を入力してください。enter だけならキャンセルします。",
        "번호(1~{n})나 이름을 입력하세요. enter만 누르면 취소합니다.",
        "Tippe eine Nummer (1 bis {n}) oder einen Namen; Enter allein bricht ab.",
    ),
    "creature": ("生物", "生物", "クリーチャー", "크리처", "Kreatur"),
    "cancelled": ("已取消", "已取消", "キャンセル済み", "취소됨", "abgebrochen"),
    "you": ("你", "你", "あなた", "나", "du"),
}
