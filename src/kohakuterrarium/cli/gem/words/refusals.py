"""Why a command of ``kt gem`` was not carried out."""

WORDS = {
    "This Gem lives in another KT that is running now": (
        "這隻 Gem 在另一個正在執行的 KT 裡",
        "这只 Gem 在另一个正在运行的 KT 里",
        "この Gem は今動いている別の KT にいます",
        "이 Gem은 지금 실행 중인 다른 KT에 있습니다",
        "Dieses Gem lebt in einem anderen KT, das gerade läuft",
    ),
    "There is no Gem '{name}'": (
        "沒有叫「{name}」的 Gem",
        "没有叫“{name}”的 Gem",
        "「{name}」という Gem はいません",
        "'{name}'(이)라는 Gem이 없습니다",
        "Es gibt kein Gem „{name}“",
    ),
    "A Gem needs a name of 1 to {most} letters": (
        "Gem 的名字要有 1 到 {most} 個字",
        "Gem 的名字要有 1 到 {most} 个字",
        "Gem の名前は 1〜{most} 文字です",
        "Gem의 이름은 1~{most}자여야 합니다",
        "Ein Gem braucht einen Namen mit 1 bis {most} Zeichen",
    ),
    "There is a Gem called '{name}' already": (
        "已經有一隻 Gem 叫「{name}」",
        "已经有一只 Gem 叫“{name}”",
        "「{name}」という Gem はもういます",
        "'{name}'(이)라는 Gem이 이미 있습니다",
        "Es gibt schon ein Gem namens „{name}“",
    ),
    "Somebody called '{name}' looks after KT already": (
        "已經有叫「{name}」的在照顧 KT",
        "已经有叫“{name}”的在照顾 KT",
        "「{name}」という名前の誰かがもう KT を見ています",
        "'{name}'(이)라는 이름으로 이미 KT를 돌보고 있습니다",
        "Jemand namens „{name}“ kümmert sich schon um KT",
    ),
    "the KT server did not start (log: {path})": (
        "KT 伺服器沒有啟動（紀錄檔：{path}）",
        "KT 服务器没有启动（日志：{path}）",
        "KT サーバーが起動しませんでした（ログ: {path}）",
        "KT 서버가 시작되지 않았습니다(로그: {path})",
        "Der KT-Server ist nicht gestartet (Protokoll: {path})",
    ),
    "the KT server is not answering (log: {path})": (
        "KT 伺服器沒有回應（紀錄檔：{path}）",
        "KT 服务器没有响应（日志：{path}）",
        "KT サーバーが応答しません（ログ: {path}）",
        "KT 서버가 응답하지 않습니다(로그: {path})",
        "Der KT-Server antwortet nicht (Protokoll: {path})",
    ),
}

__all__ = ["WORDS"]
