"""What is said about servers that become machines over SSH (``/machines``)."""

from kohakuterrarium.machines.by_ssh.words import WORDS as OF_THE_SERVERS

WORDS = {
    **OF_THE_SERVERS,
    "A server over SSH": (
        "用 SSH 連的伺服器",
        "用 SSH 连接的服务器",
        "SSH でつなぐサーバー",
        "SSH로 연결하는 서버",
        "Ein Server über SSH",
    ),
    "Add a server over SSH": (
        "用 SSH 加入伺服器",
        "用 SSH 添加服务器",
        "SSH でサーバーを追加",
        "SSH로 서버 추가",
        "Einen Server über SSH hinzufügen",
    ),
    "Keep it": ("先留著", "先留着", "残しておく", "그대로 두기", "Behalten"),
    "Delete it and lose that": (
        "照樣刪除，那些內容不要了",
        "仍然删除，那些内容不要了",
        "削除してそれを失う",
        "삭제하고 그 내용을 버리기",
        "Löschen und das verlieren",
    ),
    "Another server": (
        "另一台伺服器",
        "另一台服务器",
        "別のサーバー",
        "다른 서버",
        "Ein anderer Server",
    ),
    "Server: user@server, or a name of your SSH config": (
        "伺服器：使用者@伺服器，或你 SSH 設定裡的名稱",
        "服务器：用户名@服务器，或你 SSH 配置里的名称",
        "サーバー：ユーザー@サーバー、または SSH 設定の名前",
        "서버: 사용자@서버 또는 SSH 설정의 이름",
        "Server: nutzer@server oder ein Name aus deiner SSH-Konfiguration",
    ),
    "KT goes on with it when you close this.": (
        "關掉這個視窗，KT 也會繼續處理。",
        "关掉这个窗口，KT 也会继续处理。",
        "これを閉じても KT は続けます。",
        "이 창을 닫아도 KT는 계속합니다.",
        "KT macht weiter, auch wenn du das hier schließt.",
    ),
    "{machine} is a machine of this KT now": (
        "{machine} 已經加入這個 KT",
        "{machine} 已经加入这个 KT",
        "{machine} がこの KT のマシンになりました",
        "{machine}이(가) 이 KT의 컴퓨터가 되었습니다",
        "{machine} ist jetzt eine Maschine dieses KT",
    ),
    "You disconnected it. Change one connects it again.": (
        "你已中斷它的連線。在「變更連線」可以重新連線。",
        "你已断开它的连接。在“更改连接”可以重新连接。",
        "あなたが切断しました。「接続を変える」で再びつなげます。",
        "사용자가 연결을 끊었습니다. ‘연결 바꾸기’에서 다시 연결할 수 있습니다.",
        "Du hast ihn getrennt. „eine ändern“ verbindet ihn wieder.",
    ),
    "try again": (
        "再試一次",
        "再试一次",
        "もう一度試す",
        "다시 시도",
        "noch einmal versuchen",
    ),
    "Remove {machine} and KT there": (
        "移除 {machine}，連同那裡的 KT",
        "移除 {machine}，连同那里的 KT",
        "{machine} と、そこの KT を取り除く",
        "{machine}과(와) 그곳의 KT 없애기",
        "{machine} entfernen, samt KT dort",
    ),
    "its work ends, and what KT put at the server is deleted; its conversations stay here": (
        "那裡的工作會結束，KT 放在伺服器上的東西會刪除；對話留在這裡",
        "那里的工作会结束，KT 放在服务器上的东西会删除；对话留在这里",
        "作業は終わり、サーバーに KT が置いたものは消えます。会話はここに残ります",
        "그곳의 작업이 끝나고 KT가 서버에 둔 것은 지워집니다. 대화는 여기에 남습니다",
        "seine Arbeit endet, und was KT auf dem Server abgelegt hat, wird gelöscht; seine Unterhaltungen bleiben hier",
    ),
}

__all__ = ["WORDS"]
