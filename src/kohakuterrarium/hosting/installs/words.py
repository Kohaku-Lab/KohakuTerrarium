"""What the commands in the terminal say of how KT is installed."""

from kohakuterrarium.utils.wording.sentences import Table, speaker

WORDS: Table = {
    "{manager} package {name}": (
        "{manager} 套件 {name}",
        "{manager} 包 {name}",
        "{manager} パッケージ {name}",
        "{manager} 패키지 {name}",
        "Paket {name} von {manager}",
    ),
    "package {name} of an external package manager": (
        "外部套件管理工具的套件 {name}",
        "外部包管理器的包 {name}",
        "外部のパッケージマネージャーのパッケージ {name}",
        "외부 패키지 관리자의 패키지 {name}",
        "Paket {name} von einem externen Paketmanager",
    ),
    "by its own installer (kt self-update)": (
        "由它自己的安裝程式（kt self-update）",
        "由它自己的安装程序（kt self-update）",
        "KT のインストーラー（kt self-update）",
        "자체 설치 프로그램(kt self-update)",
        "mit eigenem Installer (kt self-update)",
    ),
    "from source, not installed": (
        "原始碼，未安裝",
        "源代码，未安装",
        "ソースから（未インストール）",
        "소스에서, 설치 안 됨",
        "aus dem Quelltext, nicht installiert",
    ),
    "from source, editable": (
        "原始碼，可編輯安裝",
        "源代码，可编辑安装",
        "ソースから（編集可能）",
        "소스에서, 편집 가능",
        "aus dem Quelltext, editierbar",
    ),
    "from a folder": (
        "從資料夾",
        "从文件夹",
        "フォルダーから",
        "폴더에서",
        "aus einem Ordner",
    ),
    "from git": (
        "從 git",
        "从 git",
        "git から",
        "git에서",
        "aus git",
    ),
    "with pip or its like": (
        "用 pip 之類的工具",
        "用 pip 之类的工具",
        "pip などで",
        "pip 등으로",
        "mit pip oder Ähnlichem",
    ),
    "from source": (
        "原始碼",
        "源代码",
        "ソースから",
        "소스에서",
        "aus dem Quelltext",
    ),
    "{path} stays: it is not a command of KT": (
        "{path} 保留：它不是 KT 的指令",
        "{path} 保留：它不是 KT 的命令",
        "{path} は残します：KT のコマンドではありません",
        "{path}은(는) 그대로 둡니다: KT의 명령이 아닙니다",
        "{path} bleibt: Das ist kein Befehl von KT",
    ),
    "{name} is left out: {path} is not there": (
        "略過 {name}：沒有 {path}",
        "跳过 {name}：没有 {path}",
        "{name} は省きます：{path} がありません",
        "{name}은(는) 건너뜁니다: {path}이(가) 없습니다",
        "{name} entfällt: {path} gibt es nicht",
    ),
    "{path} could not be replaced: {reason}": (
        "無法取代 {path}：{reason}",
        "无法替换 {path}：{reason}",
        "{path} を置き換えられませんでした：{reason}",
        "{path}을(를) 바꿀 수 없었습니다: {reason}",
        "{path} ließ sich nicht ersetzen: {reason}",
    ),
    "{path} leads to {target}": (
        "{path} 指向 {target}",
        "{path} 指向 {target}",
        "{path} は {target} につながっています",
        "{path} → {target}",
        "{path} führt zu {target}",
    ),
    "{path} is written": (
        "已寫入 {path}",
        "已写入 {path}",
        "{path} を書き込みました",
        "{path}을(를) 썼습니다",
        "{path} ist geschrieben",
    ),
    "The commands start KT with its own Python (desktop app or terminal install).": (
        "這些指令用 KT 自己的 Python 啟動（桌面 app 或終端機安裝）。",
        "这些命令用 KT 自己的 Python 启动（桌面应用或终端安装）。",
        "これらのコマンドは KT 専用の Python で起動します（デスクトップアプリまたはターミナルからのインストール）。",
        "이 명령들은 KT 자체의 Python으로 시작합니다(데스크톱 앱 또는 터미널 설치).",
        "Die Befehle starten KT mit seinem eigenen Python (Desktop-App oder Installation im Terminal).",
    ),
    "The commands lead to the desktop app.": (
        "這些指令會交給桌面 app。",
        "这些命令会交给桌面应用处理。",
        "これらのコマンドはデスクトップアプリにつながります。",
        "이 명령들은 데스크톱 앱으로 이어집니다.",
        "Die Befehle führen zur Desktop-App.",
    ),
    "On Windows, install for the terminal with: {command}": (
        "在 Windows 上，要在終端機使用請安裝：{command}",
        "在 Windows 上，要在终端使用请安装：{command}",
        "Windows では、ターミナル用に次で入れてください：{command}",
        "Windows에서는 터미널용으로 이렇게 설치하세요: {command}",
        "Unter Windows installierst du es für das Terminal mit: {command}",
    ),
}

say = speaker(WORDS)
