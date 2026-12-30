"""What the choice of a creature or a team says."""

from kohakuterrarium.utils.wording.sentences import Table, speaker

WORDS: Table = {
    "There is no creature here yet.": (
        "這裡還沒有生物。",
        "这里还没有生物。",
        "ここにはまだクリーチャーがいません。",
        "여기에는 아직 크리처가 없습니다.",
        "Hier gibt es noch keine Kreatur.",
    ),
    "Get some: {command}": (
        "裝幾隻現成的：{command}",
        "安装几只现成的：{command}",
        "入手するには：{command}",
        "가져오기: {command}",
        "Welche holen: {command}",
    ),
    "Or make your own in {path}": (
        "或自己做一個，放在 {path}",
        "或自己做一个，放在 {path}",
        "または自分で作ってここに置きます：{path}",
        "또는 직접 만들어 여기에 두세요: {path}",
        "Oder mach deine eigene in {path}",
    ),
    "Choose a creature or a team": (
        "選一隻生物或一個團隊",
        "选一只生物或一个团队",
        "クリーチャーかチームを選ぶ",
        "크리처나 팀 고르기",
        "Wähle eine Kreatur oder ein Team",
    ),
    "team": (
        "團隊",
        "团队",
        "チーム",
        "팀",
        "Team",
    ),
    "nothing fits": (
        "沒有符合的",
        "没有符合的",
        "該当なし",
        "맞는 것 없음",
        "nichts passt",
    ),
    "{count} more": (
        "還有 {count} 個",
        "还有 {count} 个",
        "あと {count} 件",
        "{count}개 더",
        "noch {count}",
    ),
    "search": (
        "搜尋",
        "搜索",
        "検索",
        "검색",
        "suchen",
    ),
    "(type to search)": (
        "（打字搜尋）",
        "（输入文字搜索）",
        "（入力して検索）",
        "(입력해 검색)",
        "(tippen, um zu suchen)",
    ),
    "move": (
        "移動",
        "移动",
        "移動",
        "이동",
        "bewegen",
    ),
    "open and close": (
        "展開收合",
        "展开收起",
        "開閉",
        "펼치기/접기",
        "auf- und zuklappen",
    ),
    "type": (
        "打字",
        "输入",
        "入力",
        "입력",
        "tippen",
    ),
    "start": (
        "啟動",
        "启动",
        "開始",
        "시작",
        "starten",
    ),
    "cancel": (
        "取消",
        "取消",
        "取消",
        "취소",
        "abbrechen",
    ),
    "creatures": ("生物", "生物", "クリーチャー", "크리처", "Kreaturen"),
}

say = speaker(WORDS)
