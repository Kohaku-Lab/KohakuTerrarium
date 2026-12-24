"""What a request is told while the node process is stopped, and its translations.

The translations are in the order of the other tables: zh-TW, zh-CN, ja, ko, de.
"""

STOPPED_UNTIL = (
    "The part of KohakuTerrarium that runs the creatures kept ending. It tries again "
    "at {time}. To try now, press Start again on the page or restart KT."
)

WORDS = {
    STOPPED_UNTIL: (
        "執行生物的程序一再結束，{time} 會再試一次。想現在就試，在頁面上按「重新啟動」，"
        "或重新啟動 KT。",
        "运行生物的进程一再结束，{time} 会再试一次。想现在就试，在页面上按“重新启动”，"
        "或重新启动 KT。",
        "クリーチャーを動かすプロセスが何度も終了しました。{time} にもう一度試します。"
        "今すぐ試すには、ページの「もう一度起動」を押すか、KT を再起動してください。",
        "크리처를 실행하는 프로세스가 계속 종료되었습니다. {time}에 다시 시도합니다. "
        "지금 시도하려면 페이지에서 '다시 시작'을 누르거나 KT를 다시 시작하세요.",
        "Der Prozess, in dem die Kreaturen laufen, endete immer wieder. Um {time} "
        "versucht er es noch einmal. Für einen Versuch jetzt: auf der Seite „Neu "
        "starten“ drücken oder KT neu starten.",
    ),
}

__all__ = ["STOPPED_UNTIL", "WORDS"]
