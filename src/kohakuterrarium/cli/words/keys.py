"""The table of the API keys."""

WORDS: dict[str, tuple[str, ...]] = {
    "variable": (
        "環境變數",
        "环境变量",
        "環境変数",
        "환경 변수",
        "Variable",
    ),
    "key": (
        "金鑰",
        "密钥",
        "キー",
        "키",
        "Schlüssel",
    ),
    "none yet": (
        "還沒有",
        "还没有",
        "まだない",
        "아직 없음",
        "noch keiner",
    ),
    "from the variable": (
        "來自環境變數",
        "来自环境变量",
        "環境変数から",
        "환경 변수에서",
        "aus der Variable",
    ),
    "Its name (default: show which one it is)": (
        "模型的名稱（不寫就顯示現在是哪個）",
        "模型的名称（不写就显示现在是哪个）",
        "モデルの名前（省略すると今のものを表示）",
        "모델 이름(생략하면 지금 것을 표시)",
        "Sein Name (ohne ihn: zeigen, welches es ist)",
    ),
    "There is no settings file '{name}'. There are: {names}": (
        "沒有「{name}」這個設定檔。有的是：{names}",
        "没有“{name}”这个配置文件。有的是：{names}",
        "「{name}」という設定ファイルはありません。あるもの: {names}",
        "'{name}'이라는 설정 파일이 없습니다. 있는 것: {names}",
        "Eine Konfigurationsdatei „{name}“ gibt es nicht. Es gibt: {names}",
    ),
    "provider": (
        "供應商",
        "供应商",
        "プロバイダー",
        "제공자",
        "Anbieter",
    ),
    "saved": (
        "已儲存",
        "已保存",
        "保存済み",
        "저장됨",
        "gespeichert",
    ),
    "The editor {name} could not be started: {why}": (
        "編輯器 {name} 無法啟動：{why}",
        "编辑器 {name} 无法启动：{why}",
        "エディター {name} を起動できませんでした: {why}",
        "편집기 {name}을(를) 시작할 수 없습니다: {why}",
        "Der Editor {name} ließ sich nicht starten: {why}",
    ),
    "There is no default model yet. To set one: {command}": (
        "還沒有預設模型。設定一個：{command}",
        "还没有默认模型。设置一个：{command}",
        "既定のモデルはまだありません。決めるには: {command}",
        "기본 모델이 아직 없습니다. 정하려면: {command}",
        "Es gibt noch kein Standardmodell. Lege eines fest: {command}",
    ),
}
