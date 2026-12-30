"""What is said about an install that is not whole. The translations are in the order of
``utils.sentences.LANGUAGES``."""

from kohakuterrarium.utils.wording.sentences import Table, speaker

NOT_WHOLE = (
    "KohakuTerrarium cannot do this: parts of it are missing or do not fit together."
)
OUTDATED = "Some libraries are older than the code of this KohakuTerrarium needs:"
INSTALL_AGAIN = (
    "Install KohakuTerrarium again from {site}. Sessions, settings and packages stay."
)
NO_CPP_RUNTIME = (
    "This Windows lacks the Microsoft Visual C++ Redistributable. Install it from {url} "
    "and start KT again."
)

WORDS: Table = {
    NOT_WHOLE: (
        "KohakuTerrarium 無法執行這個指令：安裝的檔案缺了一部分，或彼此不相容。",
        "KohakuTerrarium 无法执行这个命令：安装的文件缺了一部分，或彼此不兼容。",
        "KohakuTerrarium はこれを実行できません。インストールされたものの一部がないか、"
        "互いに合っていません。",
        "KohakuTerrarium이 이 작업을 할 수 없습니다. 설치된 파일 일부가 없거나 서로 맞지 "
        "않습니다.",
        "KohakuTerrarium kann das nicht ausführen: Teile davon fehlen oder passen nicht "
        "zusammen.",
    ),
    OUTDATED: (
        "有些函式庫的版本太舊，跟不上這份 KohakuTerrarium 的程式碼：",
        "有些库的版本太旧，跟不上这份 KohakuTerrarium 的代码：",
        "この KohakuTerrarium のコードに対して、古すぎるライブラリがあります。",
        "이 KohakuTerrarium의 코드에 비해 버전이 너무 낮은 라이브러리가 있습니다.",
        "Einige Bibliotheken sind älter, als der Code dieses KohakuTerrarium sie braucht:",
    ),
    "{package} is missing": (
        "缺少 {package}",
        "缺少 {package}",
        "{package} がありません",
        "{package}: 없음",
        "{package} fehlt",
    ),
    "{package} {version} does not fit, {needs} is needed": (
        "{package} {version} 不相容，需要 {needs}",
        "{package} {version} 不兼容，需要 {needs}",
        "{package} {version} は合いません。{needs} が必要です",
        "{package} {version}: 맞지 않음, 필요한 버전 {needs}",
        "{package} {version} passt nicht, gebraucht wird {needs}",
    ),
    "{package} {version} is newer than the one KT is tested with; nothing needs to be done": (
        "{package} {version} 比 KT 測試過的版本新，不需要處理",
        "{package} {version} 比 KT 测试过的版本新，不需要处理",
        "{package} {version} は KT で確認済みのものより新しいバージョンです。何もする必要はありません",
        "{package} {version}: KT에서 테스트한 버전보다 새 버전이며, 따로 할 일은 없음",
        "{package} {version} ist neuer als die mit KT getestete Version; du musst nichts tun",
    ),
    "files of {package} are missing or not its own": (
        "{package} 的檔案有缺少或不是它原來的",
        "{package} 的文件有缺少或不是它原来的",
        "{package} のファイルが足りないか、元のものではありません",
        "{package}: 파일이 없거나 원래 파일이 아님",
        "Dateien von {package} fehlen oder sind nicht die eigenen",
    ),
    "the kt command was made for {needs}, which is gone": (
        "kt 指令是為 {needs} 建立的，但它已經不在了",
        "kt 命令是为 {needs} 建立的，但它已经不在了",
        "kt コマンドは {needs} 用に作られましたが、それがなくなっています",
        "kt 명령은 {needs}용으로 만들어졌지만 그것이 없어졌습니다",
        "der Befehl kt wurde für {needs} gemacht, das es nicht mehr gibt",
    ),
    "and {number} more": (
        "還有 {number} 個",
        "还有 {number} 个",
        "ほか {number} 件",
        "그 밖에 {number}개",
        "und {number} weitere",
    ),
    "Repair it with:": (
        "修復指令：",
        "修复命令：",
        "修復するには：",
        "복구 명령:",
        "So wird es repariert:",
    ),
    INSTALL_AGAIN: (
        "請從 {site} 重新安裝 KohakuTerrarium；紀錄、設定和套件都會保留。",
        "请从 {site} 重新安装 KohakuTerrarium；对话记录、设置和扩展包都会保留。",
        "{site} から KohakuTerrarium を入れ直してください。セッション、設定、パッケージは"
        "残ります。",
        "{site}에서 KohakuTerrarium을 다시 설치하세요. 세션, 설정, 패키지는 그대로 남습니다.",
        "Installiere KohakuTerrarium neu von {site}. Sitzungen, Einstellungen und Pakete "
        "bleiben erhalten.",
    ),
    NO_CPP_RUNTIME: (
        "這台 Windows 缺少 Microsoft Visual C++ 可轉散發套件。請從 {url} 安裝，再重新啟動 KT。",
        "这台 Windows 缺少 Microsoft Visual C++ 可再发行组件。请从 {url} 安装，再重新启动 KT。",
        "この Windows には Microsoft Visual C++ 再頒布可能パッケージがありません。{url} から"
        "インストールして、KT をもう一度起動してください。",
        "이 Windows에는 Microsoft Visual C++ 재배포 가능 패키지가 없습니다. {url}에서 설치한 "
        "뒤 KT를 다시 시작하세요.",
        "Diesem Windows fehlt das Microsoft Visual C++ Redistributable. Installiere es "
        "von {url} und starte KT noch einmal.",
    ),
    "The terminal UI needs kohakutui, which is not installed. Install it with:": (
        "終端機介面需要 kohakutui，但還沒有安裝。安裝指令：",
        "终端界面需要 kohakutui，但还没有安装。安装命令：",
        "ターミナル UI には kohakutui が必要ですが、入っていません。インストールするには：",
        "터미널 UI에는 kohakutui가 필요하지만 설치되어 있지 않습니다. 설치 명령:",
        "Die Terminal-Oberfläche braucht kohakutui, das nicht installiert ist. So wird "
        "es installiert:",
    ),
    "The terminal UI needs a newer kohakutui than {version}. Install it with:": (
        "終端機介面需要比 {version} 更新的 kohakutui。安裝指令：",
        "终端界面需要比 {version} 更新的 kohakutui。安装命令：",
        "ターミナル UI には {version} より新しい kohakutui が必要です。インストールするには：",
        "터미널 UI에는 {version}보다 새로운 kohakutui가 필요합니다. 설치 명령:",
        "Die Terminal-Oberfläche braucht ein neueres kohakutui als {version}. So wird es "
        "installiert:",
    ),
}
say = speaker(WORDS)

__all__ = [
    "INSTALL_AGAIN",
    "NOT_WHOLE",
    "NO_CPP_RUNTIME",
    "OUTDATED",
    "WORDS",
    "say",
]
