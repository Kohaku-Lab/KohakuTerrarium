// Texts about the process that runs the creatures, and turns that ended with it.
export default {
  en: {
    "node.stopped":
      "The process that runs your creatures kept ending, so it waits now. Your sessions are saved.",
    "node.stoppedUntil":
      "The process that runs your creatures kept ending, so it is stopped. It tries again at {time}. Your sessions are saved.",
    "node.start": "Start again",
    "node.diskFull":
      "The disk is full. You can read everything, but nothing new is saved until there is room.",
    "node.restarting": "The process of the creatures ended and is starting again.",
    "node.busy": "The creatures are busy with one long step; messages are read after it.",
    "node.leftOut": "Stays closed, because it was at work each time: {names}",
    "node.turnCutOff": "This turn was cut off before it was done.",
    "node.goOnAsk": "Continue where it broke off?",
    "node.goOn": "Continue",
    "node.goingOn": "The creature goes on",
    "settings.node.title": "Where creatures run",
    "settings.node.hint":
      "In a process of their own, a creature that crashes or hangs does not take this page with it: they come back by themselves, and a turn that was cut off waits for you.",
    "settings.node.same": "In the server",
    "settings.node.separate": "In a process of their own",
    "settings.node.next": "From the next start of KohakuTerrarium on",
    "settings.node.env":
      "The environment variable KT_NODE_PROCESS chooses {value} and overrides this setting.",
    "settings.node.restart": "Restart the creatures",
    "settings.node.restartHint": "Closes their sessions and opens them again; the page stays.",
    "settings.node.restarted": "The creatures are starting again",
  },
  "zh-TW": {
    "node.stopped": "執行生物的程序一再結束，現在停下來等你。工作階段都已保存。",
    "node.stoppedUntil":
      "執行生物的程序一再結束，所以先停下，{time} 會再試一次。工作階段都已保存。",
    "node.start": "重新啟動",
    "node.diskFull": "磁碟滿了。原有的內容都能看，但清出空間之前無法儲存新的內容。",
    "node.restarting": "執行生物的程序結束了，正在重新啟動。",
    "node.busy": "生物正在做一個很長的步驟，做完才會讀訊息。",
    "node.leftOut": "每次結束時它都在工作，所以保持關閉：{names}",
    "node.turnCutOff": "這一輪還沒做完就中斷了。",
    "node.goOnAsk": "要從中斷的地方接著做嗎？",
    "node.goOn": "繼續",
    "node.goingOn": "生物會接著做",
    "settings.node.title": "生物在哪裡執行",
    "settings.node.hint":
      "放在自己的程序裡時，生物當掉或卡住不會連帶影響這個頁面：它們會自己回來，中斷的那一輪會等你決定。",
    "settings.node.same": "在伺服器裡",
    "settings.node.separate": "在自己的程序裡",
    "settings.node.next": "下次啟動 KohakuTerrarium 時生效",
    "settings.node.env": "環境變數 KT_NODE_PROCESS 選了 {value}，優先於這項設定。",
    "settings.node.restart": "重新啟動生物",
    "settings.node.restartHint": "關閉它們的工作階段再重新開啟；頁面不受影響。",
    "settings.node.restarted": "生物正在重新啟動",
  },
  "zh-CN": {
    "node.stopped": "运行生物的进程一再结束，现在停下来等你。会话都已保存。",
    "node.stoppedUntil": "运行生物的进程一再结束，所以先停下，{time} 会再试一次。会话都已保存。",
    "node.start": "重新启动",
    "node.diskFull": "磁盘满了。原有的内容都能看，但清出空间之前无法保存新的内容。",
    "node.restarting": "运行生物的进程结束了，正在重新启动。",
    "node.busy": "生物正在做一个很长的步骤，做完才会读消息。",
    "node.leftOut": "每次结束时它都在工作，所以保持关闭：{names}",
    "node.turnCutOff": "这一轮还没做完就中断了。",
    "node.goOnAsk": "要从中断的地方接着做吗？",
    "node.goOn": "继续",
    "node.goingOn": "生物会接着做",
    "settings.node.title": "生物在哪里运行",
    "settings.node.hint":
      "放在自己的进程里时，生物崩溃或卡住不会影响这个页面：它们会自己回来，中断的那一轮会等你决定。",
    "settings.node.same": "在服务器里",
    "settings.node.separate": "在自己的进程里",
    "settings.node.next": "下次启动 KohakuTerrarium 时生效",
    "settings.node.env": "环境变量 KT_NODE_PROCESS 选择了 {value}，优先于此设置。",
    "settings.node.restart": "重新启动生物",
    "settings.node.restartHint": "关闭它们的会话再重新打开；页面不受影响。",
    "settings.node.restarted": "生物正在重新启动",
  },
  ja: {
    "node.stopped":
      "クリーチャーを動かすプロセスが何度も終了したため、いまは待機しています。セッションは保存されています。",
    "node.stoppedUntil":
      "クリーチャーを動かすプロセスが何度も終了したため、停止しています。{time} にもう一度試します。セッションは保存されています。",
    "node.start": "もう一度起動",
    "node.diskFull":
      "ディスクがいっぱいです。これまでの内容は見られますが、空きができるまで新しい内容は保存されません。",
    "node.restarting": "クリーチャーのプロセスが終了し、再起動しています。",
    "node.busy": "クリーチャーは長い処理の途中です。終わってからメッセージを読みます。",
    "node.leftOut": "終了のたびに作業中だったため、閉じたままです：{names}",
    "node.turnCutOff": "このターンは終わる前に途切れました。",
    "node.goOnAsk": "途切れたところから続けますか？",
    "node.goOn": "続ける",
    "node.goingOn": "クリーチャーが続きを始めます",
    "settings.node.title": "クリーチャーを動かす場所",
    "settings.node.hint":
      "専用のプロセスで動かすと、クリーチャーが落ちたり固まったりしてもこのページは影響を受けません。自動で戻り、途切れたターンはあなたを待ちます。",
    "settings.node.same": "サーバーの中",
    "settings.node.separate": "専用のプロセス",
    "settings.node.next": "次に KohakuTerrarium を起動したときから有効です",
    "settings.node.env":
      "環境変数 KT_NODE_PROCESS が {value} を選んでおり、この設定より優先されます。",
    "settings.node.restart": "クリーチャーを再起動",
    "settings.node.restartHint": "セッションを閉じて開き直します。ページはそのままです。",
    "settings.node.restarted": "クリーチャーを再起動しています",
  },
  ko: {
    "node.stopped":
      "크리처를 실행하는 프로세스가 계속 종료되어 지금은 대기 중입니다. 세션은 저장되어 있습니다.",
    "node.stoppedUntil":
      "크리처를 실행하는 프로세스가 계속 종료되어 멈춰 있습니다. {time}에 다시 시도합니다. 세션은 저장되어 있습니다.",
    "node.start": "다시 시작",
    "node.diskFull":
      "디스크가 가득 찼습니다. 기존 내용은 볼 수 있지만, 공간이 생길 때까지 새 내용은 저장되지 않습니다.",
    "node.restarting": "크리처 프로세스가 종료되어 다시 시작하는 중입니다.",
    "node.busy": "크리처가 긴 작업을 하는 중입니다. 끝난 뒤에 메시지를 읽습니다.",
    "node.leftOut": "종료될 때마다 작업 중이어서 닫힌 채로 둡니다: {names}",
    "node.turnCutOff": "이 턴은 끝나기 전에 끊겼습니다.",
    "node.goOnAsk": "끊긴 곳부터 계속할까요?",
    "node.goOn": "계속",
    "node.goingOn": "크리처가 이어서 진행합니다",
    "settings.node.title": "크리처를 실행하는 곳",
    "settings.node.hint":
      "별도 프로세스에서 실행하면 크리처가 멈추거나 비정상 종료되어도 이 페이지는 영향을 받지 않습니다. 크리처는 자동으로 다시 시작되고, 끊긴 턴은 사용자가 계속할지 정할 때까지 기다립니다.",
    "settings.node.same": "서버 안에서",
    "settings.node.separate": "별도 프로세스에서",
    "settings.node.next": "KohakuTerrarium을 다음에 시작할 때부터 적용됩니다",
    "settings.node.env":
      "환경 변수 KT_NODE_PROCESS가 {value}을(를) 선택했으며 이 설정보다 우선합니다.",
    "settings.node.restart": "크리처 다시 시작",
    "settings.node.restartHint": "세션을 닫았다가 다시 엽니다. 페이지는 그대로입니다.",
    "settings.node.restarted": "크리처를 다시 시작하는 중입니다",
  },
  de: {
    "node.stopped":
      "Der Prozess, in dem deine Kreaturen laufen, endete immer wieder und wartet jetzt. Deine Sitzungen sind gespeichert.",
    "node.stoppedUntil":
      "Der Prozess, in dem deine Kreaturen laufen, endete immer wieder und ist jetzt angehalten. Neuer Versuch um {time}. Deine Sitzungen sind gespeichert.",
    "node.start": "Neu starten",
    "node.diskFull":
      "Die Festplatte ist voll. Alles Vorhandene lässt sich lesen, aber Neues wird erst gespeichert, wenn wieder Platz ist.",
    "node.restarting": "Der Prozess der Kreaturen hat sich beendet und startet neu.",
    "node.busy":
      "Die Kreaturen sind mit einem langen Schritt beschäftigt; Nachrichten lesen sie danach.",
    "node.leftOut": "Bleibt geschlossen, weil sie jedes Mal gerade arbeitete: {names}",
    "node.turnCutOff": "Diese Runde brach ab, bevor sie fertig war.",
    "node.goOnAsk": "Da weitermachen, wo es abbrach?",
    "node.goOn": "Fortsetzen",
    "node.goingOn": "Die Kreatur macht weiter",
    "settings.node.title": "Wo Kreaturen laufen",
    "settings.node.hint":
      "Laufen sie in einem eigenen Prozess, reißt eine Kreatur, die abstürzt oder hängt, diese Seite nicht mit: Die Kreaturen kommen von selbst zurück, und eine abgebrochene Runde wartet auf dich.",
    "settings.node.same": "Im Server",
    "settings.node.separate": "In einem eigenen Prozess",
    "settings.node.next": "Gilt ab dem nächsten Start von KohakuTerrarium",
    "settings.node.env":
      "Die Umgebungsvariable KT_NODE_PROCESS wählt {value} und geht dieser Einstellung vor.",
    "settings.node.restart": "Kreaturen neu starten",
    "settings.node.restartHint": "Schließt ihre Sitzungen und öffnet sie wieder; die Seite bleibt.",
    "settings.node.restarted": "Die Kreaturen starten neu",
  },
}
