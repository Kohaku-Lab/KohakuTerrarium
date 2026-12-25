"""What is said of the node process while it is stopped, hangs or starts again.

The last four are the sentences of the page (``locales/machines/nodeProcess.js``).

The translations are in the order of the other tables: zh-TW, zh-CN, ja, ko, de.
"""

STOPPED_UNTIL = (
    "The part of KohakuTerrarium that runs the creatures kept ending. It tries again "
    "at {time}. To try now, press Start again on the page or restart KT."
)
STANDS = (
    "The process that runs your creatures kept ending, so it waits now. Your sessions "
    "are saved."
)
STANDS_UNTIL = (
    "The process that runs your creatures kept ending, so it is stopped. It tries again "
    "at {time}. Your sessions are saved."
)
RESTARTING = "The process of the creatures ended and is starting again."
HANGS = (
    "Your creatures have not answered since {time}: one step holds up all of them. It "
    "may still be at work. A restart ends it, and its turn then waits for you."
)

WORDS = {
    STOPPED_UNTIL: (
        "跑生物的 process 一直掛掉，{time} 會再試一次。想現在就試，在頁面上按「重新啟動」，或重新啟動 KT。",
        "运行生物的进程一再结束，{time} 会再试一次。想现在就试，在页面上按“重新启动”，"
        "或重新启动 KT。",
        "クリーチャーを動かすプロセスが何度も終了しました。{time} にもう一度試します。"
        "今すぐ試すには、ページの「もう一度起動」を押すか、KT を再起動してください。",
        "크리처를 실행하는 프로세스가 계속 종료되었습니다. {time}에 다시 시도합니다. "
        "지금 시도하려면 페이지에서 '다시 시작'을 누르거나 KT를 다시 시작하세요.",
        "Der Prozess, in dem die Kreaturen laufen, endete immer wieder. Um {time} versucht er es noch einmal. Um es jetzt zu versuchen, drücke auf der Seite „Neu starten“ oder starte KT neu.",
    ),
    STANDS: (
        "跑生物的 process 一直掛掉，現在停著等你。對話紀錄都在。",
        "运行生物的进程一再结束，现在停下来等你。会话都已保存。",
        "クリーチャーを動かすプロセスが何度も終了したため、いまは待機しています。セッションは保存されています。",
        "크리처를 실행하는 프로세스가 계속 종료되어 지금은 대기 중입니다. 세션은 저장되어 있습니다.",
        "Der Prozess, in dem deine Kreaturen laufen, endete immer wieder und wartet jetzt. Deine Sitzungen sind gespeichert.",
    ),
    STANDS_UNTIL: (
        "跑生物的 process 一直掛掉，所以先停下，{time} 再試一次。對話紀錄都在。",
        "运行生物的进程一再结束，所以先停下，{time} 会再试一次。会话都已保存。",
        "クリーチャーを動かすプロセスが何度も終了したため、停止しています。{time} にもう一度試します。セッションは保存されています。",
        "크리처를 실행하는 프로세스가 계속 종료되어 멈춰 있습니다. {time}에 다시 시도합니다. 세션은 저장되어 있습니다.",
        "Der Prozess, in dem deine Kreaturen laufen, endete immer wieder und ist jetzt angehalten. Neuer Versuch um {time}. Deine Sitzungen sind gespeichert.",
    ),
    RESTARTING: (
        "跑生物的 process 結束了，正在重新啟動。",
        "运行生物的进程结束了，正在重新启动。",
        "クリーチャーのプロセスが終了し、再起動しています。",
        "크리처 프로세스가 종료되어 다시 시작하는 중입니다.",
        "Der Prozess der Kreaturen hat sich beendet und startet neu.",
    ),
    HANGS: (
        "生物從 {time} 起都沒有回應：有一個步驟卡住了全部生物。它可能還在做。重新啟動會停掉這個步驟，那一輪之後等你決定。",
        "生物从 {time} 起就没有回应：有一个步骤卡住了全部生物。它可能还在做。重新启动会结束这个步骤，那一轮之后等你决定。",
        "{time} からクリーチャーの応答がありません。ひとつの処理が全体を止めています。まだ作業中かもしれません。再起動するとその処理は終わり、そのターンはあなたを待ちます。",
        "{time}부터 크리처가 응답하지 않습니다. 한 작업이 모든 크리처를 막고 있습니다. 아직 작업 중일 수도 있습니다. 다시 시작하면 그 작업은 끝나고, 그 턴은 사용자가 정할 때까지 기다립니다.",
        "Seit {time} antworten deine Kreaturen nicht: Ein Schritt hält alle auf. Vielleicht arbeitet er noch. Ein Neustart beendet ihn, und seine Runde wartet dann auf dich.",
    ),
}

__all__ = [
    "HANGS",
    "RESTARTING",
    "STANDS",
    "STANDS_UNTIL",
    "STOPPED_UNTIL",
    "WORDS",
]
