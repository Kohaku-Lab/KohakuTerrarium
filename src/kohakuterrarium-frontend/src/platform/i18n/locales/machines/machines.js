/** What the page says about other machines of a laboratory, in every supported locale. */
export default {
  en: {
    "machine.brings.package": "Starting it installs {package} on {machine} first.",
    "machine.brings.creature": "Starting it sends it to {machine}.",
    "machine.own.startCutOff":
      "The process that runs the creatures ended while this session was starting. KohakuTerrarium starts that process again by itself. If the session did start, it appears in the list.",
    "machine.own.addCutOff":
      "The process that runs the creatures ended while this creature was being added. KohakuTerrarium starts that process again by itself. If the creature was added, it appears in the session.",
    "machine.notThere":
      "{machine} is not connected now, so nothing was changed. Try again when it is back.",
    "machine.own.notThere":
      "The host is not connected now, so nothing was changed. Try again when it is back.",
    "machine.own.lost":
      "The process that runs the creatures ended before it answered. KohakuTerrarium starts it again by itself. If nothing has changed then, try again.",
    "machine.own.slow":
      "The process that runs the creatures takes long to answer. This may still be done; if it is not, try again later.",
    "machine.own.starting":
      "The process that runs the creatures is still starting. Nothing was done; try again in a moment.",
    "machine.startCutOff":
      "The connection to {machine} broke while this session was starting. If it did start, it appears in the list when {machine} is back.",
    "machine.addCutOff":
      "The connection to {machine} broke while this creature was being added. If it was added, it appears in the session when {machine} is back.",
    "machine.startSlow":
      "{machine} takes long to start this session. It may still start; it appears in the list if it does.",
    "machine.addSlow":
      "{machine} takes long to add this creature. It may still be added; it appears in the session if it is.",
    "machine.lost":
      "The connection to {machine} broke before it answered. If nothing has changed when {machine} is back, try again.",
    "machine.slow":
      "{machine} takes long to answer. This may still be done; if it is not, try again later.",
    "machine.own.ended": "The process of the creatures ended",
    "machine.own.silent": "The process of the creatures does not answer yet",
    "machine.lineBroke": "Connection to {machine} broke",
    "lab.history.status.away": "machine away",
    "lab.history.status.awayOn": "{machine} away",
    "lab.history.status.awayHint": "The machine this session ran on is not connected",
    "machine.messageWaits": "Not on {machines} yet: the message arrives there once it is back.",
    "machine.sentWhileAway":
      "Sent while {machines} was away. It arrives there once {machines} is back.",
    "machine.messageLost": "Not delivered to {machines}: nobody there hears this channel any more.",
    "machine.rerunThen": "{machine} is away. This can be saved and rerun once it is back.",
    "machine.composer": "Message… {machine} gets it once it is back",
    "machine.oldAddress":
      "This computer had the address {address} when it joined. If it does not come back, run the command above there once more.",
    "machine.clockAhead": "Its clock is {time} ahead. The lists here are corrected.",
    "machine.clockBehind": "Its clock is {time} behind. The lists here are corrected.",
    "machine.waitsFor": "waits for {machine} since {time}",
    "machine.waitsForHint":
      "Arrives once {machine} is back. The server keeps it until then, also over a restart.",
    "machine.undelivered": "not delivered",
    "machine.undeliveredHint": "{machine} did not get this message. Take it back to send it again.",
    "machine.takeBack": "Take the message back",
    "machine.notTakenBack": "The message could not be taken back. It may be on its way already.",
    "machine.callAway": "{machine} is away. How this went shows once it is back.",
    "machine.away": "{machine} is away.",
    "machine.awaySince": "{machine} is away since {time}.",
    "machine.sinceShort": "away since {time}",
    "machine.awayShort": "away",
    "machine.newer": "Has a newer KohakuTerrarium. Update the one here, then start it there again.",
    "machine.awayTitle": "Away",
    "machine.noSessions": "No session waits for it.",
    "machine.wait": "Wait until it is back, or resume the session on another machine.",
    "machine.returning": "{machine} is back and starts this session again.",
    "machine.waitOnly": "Wait until it is back. No other machine is connected now.",
    "machine.readSaved": "Read what was saved",
    "machine.readConversation": "Read the conversation",
    "machine.silent": "{machine} does not answer right now.",
    "machine.silentHint":
      "You see what it said last. Wait: if it stays silent it soon counts as away, and the session can be resumed on another machine.",
    "machine.takeover.choose": "Machine to resume on",
    "machine.takeover.resumeOn": "Resume on {machine}",
    "machine.takeover.onReturn":
      "When {machine} returns, its copy stops; what it did alone becomes a branch of this session.",
    "machine.status.online": "connected",
    "machine.lastKnown": "last known",
    "machine.status.silent": "does not answer",
    "machine.status.unknown": "unknown",
    "machine.copy.chip": "kept from {machine}",
    "machine.copy.hint": "What {machine} did alone while the session went on on another machine.",
    "machine.sessions": ({ n }) => (n === 1 ? "1 session" : `${n} sessions`),
    "machine.removedLater": "{names} on {machine}: removed as soon as that machine is back",
    "machine.stoppedLater": "{names} on {machine}: stopped as soon as that machine is back",
    "machine.stopsThen": "stops once it is back",
    "machine.endedLater": "{names} on {machine}: ended as soon as that machine is back",
    "machine.endsThen": "ends once it is back",
    "machine.sessionStops": "This session stops once {machine} is back.",
    "machine.sessionEnds": "This session ends once {machine} is back.",
    "machine.keep": "Keep it running",
    "machine.pausesThen": "pauses once it is back",
    "machine.changeThen": "can be changed once {machine} is back",
    "machine.notBack": "did not come back",
    "machine.notBackOn": "{name} did not come back on {machine}",
    "machine.triesAgain": "Tries again at {time}",
    "machine.changeBack": "can be changed once it runs again",
    "machine.countAway": "{n} away",
    "machine.keptAsOf": "As of {time}. {machine} is away.",
    "machine.keptThere": "These messages are on {machine}. They show here once it is back.",
    "machine.removed": "The creatures of this session were removed.",
    "machine.partAway": "{machine} is away. What {names} did there since shows once it is back.",
    "machine.partGone": "What ran on {machine} is no longer saved here.",
  },
  "zh-TW": {
    "machine.brings.package": "開始時會先在 {machine} 安裝 {package}。",
    "machine.brings.creature": "開始時會把它傳到 {machine}。",
    "machine.own.startCutOff":
      "工作階段啟動途中，執行生物的程序結束了。KohakuTerrarium 會自己重新啟動它。如果工作階段已經啟動，就會出現在清單裡。",
    "machine.own.addCutOff":
      "加入生物途中，執行生物的程序結束了。KohakuTerrarium 會自己重新啟動它。如果生物已經加入，就會出現在工作階段裡。",
    "machine.notThere": "{machine} 現在沒有連線，所以什麼都沒有改。等它回來後再試一次。",
    "machine.own.notThere": "主機現在沒有連線，所以什麼都沒有改。等它回來後再試一次。",
    "machine.own.lost":
      "執行生物的程序還沒回應就結束了。KohakuTerrarium 會自己重新啟動它。如果之後沒有任何改變，請再試一次。",
    "machine.own.slow": "執行生物的程序很久沒有回應。這件事可能還會完成；如果沒有，請晚點再試。",
    "machine.own.starting": "執行生物的程序還在啟動。什麼都還沒做，請稍後再試。",
    "machine.startCutOff":
      "工作階段啟動途中，與 {machine} 的連線中斷了。如果已經啟動，{machine} 回來後它就會出現在清單裡。",
    "machine.addCutOff":
      "加入生物途中，與 {machine} 的連線中斷了。如果已經加入，{machine} 回來後它就會出現在工作階段裡。",
    "machine.startSlow":
      "{machine} 啟動這個工作階段花了很久。它可能還會啟動；啟動後就會出現在清單裡。",
    "machine.addSlow":
      "{machine} 加入這隻生物花了很久。它可能還會加入；加入後就會出現在工作階段裡。",
    "machine.lost":
      "{machine} 還沒回應，連線就中斷了。如果 {machine} 回來後沒有任何改變，請再試一次。",
    "machine.slow": "{machine} 很久沒有回應。這件事可能還會完成；如果沒有，請晚點再試。",
    "machine.own.ended": "執行生物的程序結束了",
    "machine.own.silent": "執行生物的程序還沒回應",
    "machine.lineBroke": "與 {machine} 的連線中斷了",
    "lab.history.status.away": "機器不在線",
    "lab.history.status.awayOn": "{machine} 不在線",
    "lab.history.status.awayHint": "執行這個工作階段的機器沒有連線",
    "machine.messageWaits": "{machines} 還沒收到，等它回來就會送達。",
    "machine.sentWhileAway": "送出時 {machines} 不在線，等它回來就會送達。",
    "machine.messageLost": "沒有送到 {machines}：那裡已經沒有生物在聽這個頻道。",
    "machine.rerunThen": "{machine} 不在線，它回來後才能儲存並重新執行。",
    "machine.composer": "輸入訊息… {machine} 回來後會收到",
    "machine.oldAddress":
      "它加入時這台電腦的位址是 {address}，現在已經換了。如果它沒有自己回來，請在那裡再執行一次上面的指令。",
    "machine.clockAhead": "它的時鐘快了 {time}，這裡的清單已經校正。",
    "machine.clockBehind": "它的時鐘慢了 {time}，這裡的清單已經校正。",
    "machine.waitsFor": "{time} 起等待 {machine}",
    "machine.waitsForHint": "{machine} 回來後就會送達。伺服器會一直保留，重新啟動也不會遺失。",
    "machine.undelivered": "未送達",
    "machine.undeliveredHint": "{machine} 沒有收到這則訊息。可以取回後再送一次。",
    "machine.takeBack": "取回訊息",
    "machine.notTakenBack": "無法取回訊息，它可能已經送出。",
    "machine.callAway": "{machine} 不在線，回來後才會顯示結果。",
    "machine.away": "{machine} 不在線。",
    "machine.awaySince": "{machine} 從 {time} 起不在線。",
    "machine.sinceShort": "{time} 起不在線",
    "machine.awayShort": "不在線",
    "machine.newer": "那裡的 KohakuTerrarium 比較新。先更新這裡的，再到那裡重新啟動。",
    "machine.awayTitle": "不在線",
    "machine.noSessions": "沒有工作階段在等它。",
    "machine.wait": "可以等它回來，或在另一台機器上繼續這個工作階段。",
    "machine.returning": "{machine} 回來了，正在恢復這個工作階段。",
    "machine.waitOnly": "請等它回來，目前沒有其他機器連線。",
    "machine.readSaved": "閱讀已儲存的內容",
    "machine.readConversation": "閱讀對話",
    "machine.silent": "{machine} 目前沒有回應。",
    "machine.silentHint":
      "你看到的是它最後回報的內容。可以先等等；如果一直沒有回應，它很快會被視為不在線，屆時就能在另一台機器上繼續。",
    "machine.takeover.choose": "要在哪台機器上繼續",
    "machine.takeover.resumeOn": "在 {machine} 上繼續",
    "machine.takeover.onReturn":
      "{machine} 回來後，它那一份會停止；它獨自做過的事會成為這個工作階段的一個分支。",
    "machine.status.online": "已連線",
    "machine.lastKnown": "上次得知的狀態",
    "machine.status.silent": "沒有回應",
    "machine.status.unknown": "未知",
    "machine.copy.chip": "保留自 {machine}",
    "machine.copy.hint": "工作階段在另一台機器上繼續時，{machine} 獨自做過的事。",
    "machine.sessions": "{n} 個工作階段",
    "machine.removedLater": "{machine} 上的 {names}：那台機器回來後就會移除",
    "machine.stoppedLater": "{machine} 上的 {names}：那台機器回來後就會停止",
    "machine.stopsThen": "回來後就會停止",
    "machine.endedLater": "{machine} 上的 {names}：那台機器回來後就會結束",
    "machine.endsThen": "回來後就會結束",
    "machine.sessionStops": "{machine} 回來後，這個工作階段就會停止。",
    "machine.sessionEnds": "{machine} 回來後，這個工作階段就會結束。",
    "machine.keep": "繼續執行",
    "machine.pausesThen": "回來後就會暫停",
    "machine.changeThen": "{machine} 回來後才能更改",
    "machine.notBack": "沒能恢復",
    "machine.notBackOn": "{name} 沒能在 {machine} 上恢復",
    "machine.triesAgain": "{time} 會再試一次",
    "machine.changeBack": "恢復執行後才能更改",
    "machine.countAway": "{n} 個不在線",
    "machine.keptAsOf": "截至 {time} 的內容，{machine} 不在線。",
    "machine.keptThere": "這些訊息在 {machine} 上，它回來後就會顯示。",
    "machine.removed": "這個工作階段的生物都已移除。",
    "machine.partAway": "{machine} 不在線。{names} 之後在那裡做的事，等它回來才會顯示。",
    "machine.partGone": "在 {machine} 上執行的部分已不再保存在這裡。",
  },
  "zh-CN": {
    "machine.brings.package": "开始时会先在 {machine} 安装 {package}。",
    "machine.brings.creature": "开始时会把它传到 {machine}。",
    "machine.own.startCutOff":
      "会话启动途中，运行生物的进程结束了。KohakuTerrarium 会自己重新启动它。如果会话已经启动，就会出现在列表里。",
    "machine.own.addCutOff":
      "添加生物途中，运行生物的进程结束了。KohakuTerrarium 会自己重新启动它。如果生物已经添加，就会出现在会话里。",
    "machine.notThere": "{machine} 现在没有连接，所以什么都没有改。等它回来后再试一次。",
    "machine.own.notThere": "主机现在没有连接，所以什么都没有改。等它回来后再试一次。",
    "machine.own.lost":
      "运行生物的进程还没回应就结束了。KohakuTerrarium 会自己重新启动它。如果之后没有任何改变，请再试一次。",
    "machine.own.slow": "运行生物的进程很久没有回应。这件事可能还会完成；如果没有，请晚点再试。",
    "machine.own.starting": "运行生物的进程还在启动。什么都还没做，请稍后再试。",
    "machine.startCutOff":
      "会话启动途中，与 {machine} 的连接断开了。如果已经启动，{machine} 回来后它就会出现在列表里。",
    "machine.addCutOff":
      "添加生物途中，与 {machine} 的连接断开了。如果已经添加，{machine} 回来后它就会出现在会话里。",
    "machine.startSlow": "{machine} 启动这个会话花了很久。它可能还会启动；启动后就会出现在列表里。",
    "machine.addSlow": "{machine} 添加这只生物花了很久。它可能还会添加；添加后就会出现在会话里。",
    "machine.lost":
      "{machine} 还没回应，连接就断开了。如果 {machine} 回来后没有任何改变，请再试一次。",
    "machine.slow": "{machine} 很久没有回应。这件事可能还会完成；如果没有，请晚点再试。",
    "machine.own.ended": "运行生物的进程结束了",
    "machine.own.silent": "运行生物的进程还没回应",
    "machine.lineBroke": "与 {machine} 的连接断开了",
    "lab.history.status.away": "机器不在线",
    "lab.history.status.awayOn": "{machine} 不在线",
    "lab.history.status.awayHint": "运行这个会话的机器没有连接",
    "machine.messageWaits": "{machines} 还没收到，等它回来就会送达。",
    "machine.sentWhileAway": "发出时 {machines} 不在线，等它回来就会送达。",
    "machine.messageLost": "没有送到 {machines}：那里已经没有生物在听这个频道。",
    "machine.rerunThen": "{machine} 不在线，它回来后才能保存并重新运行。",
    "machine.composer": "输入消息… {machine} 回来后会收到",
    "machine.oldAddress":
      "它加入时这台电脑的地址是 {address}，现在已经换了。如果它没有自己回来，请在那里再运行一次上面的命令。",
    "machine.clockAhead": "它的时钟快了 {time}，这里的列表已经校正。",
    "machine.clockBehind": "它的时钟慢了 {time}，这里的列表已经校正。",
    "machine.waitsFor": "{time} 起等待 {machine}",
    "machine.waitsForHint": "{machine} 回来后就会送达。服务器会一直保留，重新启动也不会丢失。",
    "machine.undelivered": "未送达",
    "machine.undeliveredHint": "{machine} 没有收到这条消息。可以取回后再发一次。",
    "machine.takeBack": "取回消息",
    "machine.notTakenBack": "无法取回消息，它可能已经送出。",
    "machine.callAway": "{machine} 不在线，回来后才会显示结果。",
    "machine.away": "{machine} 不在线。",
    "machine.awaySince": "{machine} 从 {time} 起不在线。",
    "machine.sinceShort": "{time} 起不在线",
    "machine.awayShort": "不在线",
    "machine.newer": "那里的 KohakuTerrarium 比较新。先更新这里的，再到那里重新启动。",
    "machine.awayTitle": "不在线",
    "machine.noSessions": "没有会话在等它。",
    "machine.wait": "可以等它回来，或在另一台机器上继续这个会话。",
    "machine.returning": "{machine} 回来了，正在恢复这个会话。",
    "machine.waitOnly": "请等它回来，目前没有其他机器连接。",
    "machine.readSaved": "阅读已保存的内容",
    "machine.readConversation": "阅读对话",
    "machine.silent": "{machine} 目前没有回应。",
    "machine.silentHint":
      "你看到的是它最后报告的内容。可以先等等；如果一直没有回应，它很快会被视为不在线，到时就能在另一台机器上继续。",
    "machine.takeover.choose": "要在哪台机器上继续",
    "machine.takeover.resumeOn": "在 {machine} 上继续",
    "machine.takeover.onReturn":
      "{machine} 回来后，它那一份会停止；它独自做过的事会成为这个会话的一个分支。",
    "machine.status.online": "已连接",
    "machine.lastKnown": "上次得知的状态",
    "machine.status.silent": "没有回应",
    "machine.status.unknown": "未知",
    "machine.copy.chip": "保留自 {machine}",
    "machine.copy.hint": "会话在另一台机器上继续时，{machine} 独自做过的事。",
    "machine.sessions": "{n} 个会话",
    "machine.removedLater": "{machine} 上的 {names}：那台机器回来后就会移除",
    "machine.stoppedLater": "{machine} 上的 {names}：那台机器回来后就会停止",
    "machine.stopsThen": "回来后就会停止",
    "machine.endedLater": "{machine} 上的 {names}：那台机器回来后就会结束",
    "machine.endsThen": "回来后就会结束",
    "machine.sessionStops": "{machine} 回来后，这个会话就会停止。",
    "machine.sessionEnds": "{machine} 回来后，这个会话就会结束。",
    "machine.keep": "继续运行",
    "machine.pausesThen": "回来后就会暂停",
    "machine.changeThen": "{machine} 回来后才能更改",
    "machine.notBack": "没能恢复",
    "machine.notBackOn": "{name} 没能在 {machine} 上恢复",
    "machine.triesAgain": "{time} 会再试一次",
    "machine.changeBack": "恢复运行后才能更改",
    "machine.countAway": "{n} 个不在线",
    "machine.keptAsOf": "截至 {time} 的内容，{machine} 不在线。",
    "machine.keptThere": "这些消息在 {machine} 上，它回来后就会显示。",
    "machine.removed": "这个会话的生物都已移除。",
    "machine.partAway": "{machine} 不在线。{names} 之后在那里做的事，等它回来才会显示。",
    "machine.partGone": "在 {machine} 上运行的部分已不再保存在这里。",
  },
  ja: {
    "machine.brings.package": "開始するときに {package} を {machine} にインストールします。",
    "machine.brings.creature": "開始するときに {machine} へ送ります。",
    "machine.own.startCutOff":
      "セッションの開始中に、クリーチャーを動かすプロセスが終了しました。KohakuTerrarium が自動で起動し直します。セッションが開始できていれば、一覧に表示されます。",
    "machine.own.addCutOff":
      "クリーチャーの追加中に、クリーチャーを動かすプロセスが終了しました。KohakuTerrarium が自動で起動し直します。追加できていれば、セッションに表示されます。",
    "machine.notThere":
      "{machine} は現在接続されていないため、何も変更していません。戻ったらもう一度試してください。",
    "machine.own.notThere":
      "ホストは現在接続されていないため、何も変更していません。戻ったらもう一度試してください。",
    "machine.own.lost":
      "クリーチャーを動かすプロセスが応答する前に終了しました。KohakuTerrarium が自動で起動し直します。そのあとも何も変わっていなければ、もう一度試してください。",
    "machine.own.slow":
      "クリーチャーを動かすプロセスの応答に時間がかかっています。このあと実行されることもあります。実行されていなければ、あとでもう一度試してください。",
    "machine.own.starting":
      "クリーチャーを動かすプロセスはまだ起動中です。何も行われていません。少し待ってからもう一度試してください。",
    "machine.startCutOff":
      "セッションの開始中に {machine} との接続が切れました。開始できていれば、{machine} が戻ったときに一覧に表示されます。",
    "machine.addCutOff":
      "クリーチャーの追加中に {machine} との接続が切れました。追加できていれば、{machine} が戻ったときにセッションに表示されます。",
    "machine.startSlow":
      "{machine} でのセッションの開始に時間がかかっています。このあと開始されれば、一覧に表示されます。",
    "machine.addSlow":
      "{machine} でのクリーチャーの追加に時間がかかっています。このあと追加されれば、セッションに表示されます。",
    "machine.lost":
      "{machine} が応答する前に接続が切れました。{machine} が戻っても何も変わっていなければ、もう一度試してください。",
    "machine.slow":
      "{machine} の応答に時間がかかっています。このあと実行されることもあります。実行されていなければ、あとでもう一度試してください。",
    "machine.own.ended": "クリーチャーのプロセスが終了しました",
    "machine.own.silent": "クリーチャーのプロセスがまだ応答しません",
    "machine.lineBroke": "{machine} との接続が切れました",
    "lab.history.status.away": "マシン未接続",
    "lab.history.status.awayOn": "{machine} 未接続",
    "lab.history.status.awayHint": "このセッションを実行していたマシンが接続されていません",
    "machine.messageWaits": "{machines} にはまだ届いていません。戻ったときに届きます。",
    "machine.sentWhileAway": "{machines} が離れている間に送りました。戻ったときに届きます。",
    "machine.messageLost":
      "{machines} には届きませんでした。このチャンネルを聞いているクリーチャーがもういません。",
    "machine.rerunThen": "{machine} は接続されていません。戻ると、保存して再実行できます。",
    "machine.composer": "メッセージを入力… {machine} が戻ると届きます",
    "machine.oldAddress":
      "参加したとき、このコンピューターのアドレスは {address} でした。今は変わっています。戻らない場合は、上のコマンドをそこでもう一度実行してください。",
    "machine.clockAhead": "時計が {time} 進んでいます。ここの一覧では補正しています。",
    "machine.clockBehind": "時計が {time} 遅れています。ここの一覧では補正しています。",
    "machine.waitsFor": "{time} から {machine} を待っています",
    "machine.waitsForHint":
      "{machine} が戻ると届きます。それまでサーバーが保持し、再起動しても残ります。",
    "machine.undelivered": "未配信",
    "machine.undeliveredHint":
      "{machine} はこのメッセージを受け取っていません。送信を取り消すと、送り直せます。",
    "machine.takeBack": "送信を取り消す",
    "machine.notTakenBack": "送信を取り消せませんでした。すでに配信中かもしれません。",
    "machine.callAway": "{machine} は接続されていません。戻ると結果が表示されます。",
    "machine.away": "{machine} は接続されていません。",
    "machine.awaySince": "{machine} は {time} から接続されていません。",
    "machine.sinceShort": "{time} から未接続",
    "machine.awayShort": "未接続",
    "machine.newer":
      "そちらの KohakuTerrarium のほうが新しいです。ここを更新してから、そちらで起動し直してください。",
    "machine.awayTitle": "未接続のマシン",
    "machine.noSessions": "待っているセッションはありません。",
    "machine.wait": "戻るまで待つか、別のマシンでこのセッションを再開できます。",
    "machine.returning": "{machine} が戻りました。このセッションを再開しています。",
    "machine.waitOnly": "戻るまでお待ちください。いま接続中の別のマシンはありません。",
    "machine.readSaved": "保存された内容を読む",
    "machine.readConversation": "会話を読む",
    "machine.silent": "{machine} はいま応答していません。",
    "machine.silentHint":
      "表示しているのは最後に届いた内容です。しばらくお待ちください。応答がないままならまもなく未接続として扱われ、別のマシンで再開できます。",
    "machine.takeover.choose": "再開するマシン",
    "machine.takeover.resumeOn": "{machine} で再開",
    "machine.takeover.onReturn":
      "{machine} が戻ると、そちらのコピーは停止し、単独で行った分はこのセッションの分岐になります。",
    "machine.status.online": "接続中",
    "machine.lastKnown": "前回の情報",
    "machine.status.silent": "応答なし",
    "machine.status.unknown": "不明",
    "machine.copy.chip": "{machine} の分",
    "machine.copy.hint":
      "セッションが別のマシンで続いている間に {machine} が単独で行ったことです。",
    "machine.sessions": "{n} 件のセッション",
    "machine.removedLater": "{machine} の {names}：そのマシンが戻りしだい削除されます",
    "machine.stoppedLater": "{machine} の {names}：そのマシンが戻りしだい停止します",
    "machine.stopsThen": "戻りしだい停止します",
    "machine.endedLater": "{machine} の {names}：そのマシンが戻りしだい終了します",
    "machine.endsThen": "戻りしだい終了します",
    "machine.sessionStops": "このセッションは {machine} が戻りしだい停止します。",
    "machine.sessionEnds": "このセッションは {machine} が戻りしだい終了します。",
    "machine.keep": "実行を続ける",
    "machine.pausesThen": "戻りしだい一時停止します",
    "machine.changeThen": "{machine} が戻ると変更できます",
    "machine.notBack": "復元できませんでした",
    "machine.notBackOn": "{name} を {machine} で復元できませんでした",
    "machine.triesAgain": "{time} にもう一度試します",
    "machine.changeBack": "再び動き出すと変更できます",
    "machine.countAway": "{n} 体は未接続",
    "machine.keptAsOf": "{time} 時点の内容です。{machine} は接続されていません。",
    "machine.keptThere": "このメッセージは {machine} にあります。戻るとここに表示されます。",
    "machine.removed": "このセッションのクリーチャーは削除されました。",
    "machine.partAway":
      "{machine} は接続されていません。その後 {names} がそこで行ったことは、戻ると表示されます。",
    "machine.partGone": "{machine} で動いていた部分は、もうここに保存されていません。",
  },
  ko: {
    "machine.brings.package": "시작할 때 {machine}에 {package}을(를) 먼저 설치합니다.",
    "machine.brings.creature": "시작할 때 {machine}(으)로 보냅니다.",
    "machine.own.startCutOff":
      "세션을 시작하는 중에 크리처를 실행하는 프로세스가 종료되었습니다. KohakuTerrarium이 자동으로 다시 시작합니다. 세션이 시작되었다면 목록에 나타납니다.",
    "machine.own.addCutOff":
      "크리처를 추가하는 중에 크리처를 실행하는 프로세스가 종료되었습니다. KohakuTerrarium이 자동으로 다시 시작합니다. 크리처가 추가되었다면 세션에 나타납니다.",
    "machine.notThere":
      "{machine}이(가) 지금 연결되어 있지 않아 아무것도 바꾸지 않았습니다. 돌아오면 다시 시도하세요.",
    "machine.own.notThere":
      "호스트가 지금 연결되어 있지 않아 아무것도 바꾸지 않았습니다. 돌아오면 다시 시도하세요.",
    "machine.own.lost":
      "크리처를 실행하는 프로세스가 응답하기 전에 종료되었습니다. KohakuTerrarium이 자동으로 다시 시작합니다. 그 뒤에도 바뀐 것이 없으면 다시 시도하세요.",
    "machine.own.slow":
      "크리처를 실행하는 프로세스의 응답이 오래 걸립니다. 아직 처리될 수 있습니다. 처리되지 않으면 나중에 다시 시도하세요.",
    "machine.own.starting":
      "크리처를 실행하는 프로세스가 아직 시작되는 중입니다. 아무것도 처리되지 않았습니다. 잠시 후 다시 시도하세요.",
    "machine.startCutOff":
      "세션을 시작하는 중에 {machine}과(와)의 연결이 끊어졌습니다. 시작되었다면 {machine}이(가) 돌아왔을 때 목록에 나타납니다.",
    "machine.addCutOff":
      "크리처를 추가하는 중에 {machine}과(와)의 연결이 끊어졌습니다. 추가되었다면 {machine}이(가) 돌아왔을 때 세션에 나타납니다.",
    "machine.startSlow":
      "{machine}에서 이 세션을 시작하는 데 오래 걸립니다. 아직 시작될 수 있으며, 시작되면 목록에 나타납니다.",
    "machine.addSlow":
      "{machine}에서 이 크리처를 추가하는 데 오래 걸립니다. 아직 추가될 수 있으며, 추가되면 세션에 나타납니다.",
    "machine.lost":
      "{machine}이(가) 응답하기 전에 연결이 끊어졌습니다. {machine}이(가) 돌아온 뒤에도 바뀐 것이 없으면 다시 시도하세요.",
    "machine.slow":
      "{machine}의 응답이 오래 걸립니다. 아직 처리될 수 있습니다. 처리되지 않으면 나중에 다시 시도하세요.",
    "machine.own.ended": "크리처 프로세스가 종료되었습니다",
    "machine.own.silent": "크리처 프로세스가 아직 응답하지 않습니다",
    "machine.lineBroke": "{machine}과(와)의 연결이 끊어졌습니다",
    "lab.history.status.away": "컴퓨터 연결 끊김",
    "lab.history.status.awayOn": "{machine} 연결 끊김",
    "lab.history.status.awayHint": "이 세션을 실행하던 컴퓨터가 연결되어 있지 않습니다",
    "machine.messageWaits": "{machines}에는 아직 전달되지 않았습니다. 다시 연결되면 전달됩니다.",
    "machine.sentWhileAway":
      "{machines}이(가) 떨어져 있을 때 보냈습니다. 다시 연결되면 전달됩니다.",
    "machine.messageLost":
      "{machines}에 전달되지 않았습니다. 그곳에는 이 채널을 듣는 크리처가 더 이상 없습니다.",
    "machine.rerunThen":
      "{machine}이(가) 연결되어 있지 않습니다. 다시 연결되면 저장하고 다시 실행할 수 있습니다.",
    "machine.composer": "메시지 입력… {machine}이(가) 돌아오면 전달됩니다",
    "machine.oldAddress":
      "참가할 때 이 컴퓨터의 주소는 {address}였고 지금은 바뀌었습니다. 돌아오지 않으면 위 명령을 그곳에서 다시 실행하세요.",
    "machine.clockAhead": "시계가 {time} 빠릅니다. 이곳의 목록은 보정되어 있습니다.",
    "machine.clockBehind": "시계가 {time} 느립니다. 이곳의 목록은 보정되어 있습니다.",
    "machine.waitsFor": "{time}부터 {machine} 대기 중",
    "machine.waitsForHint":
      "{machine}이(가) 돌아오면 전달됩니다. 그때까지 서버가 보관하며 다시 시작해도 남아 있습니다.",
    "machine.undelivered": "전달되지 않음",
    "machine.undeliveredHint":
      "{machine}이(가) 이 메시지를 받지 못했습니다. 되돌려서 다시 보낼 수 있습니다.",
    "machine.takeBack": "메시지 되돌리기",
    "machine.notTakenBack": "메시지를 되돌리지 못했습니다. 이미 보내지고 있을 수 있습니다.",
    "machine.callAway": "{machine}이(가) 연결되어 있지 않습니다. 돌아오면 결과가 표시됩니다.",
    "machine.away": "{machine}이(가) 연결되어 있지 않습니다.",
    "machine.awaySince": "{machine}이(가) {time}부터 연결되어 있지 않습니다.",
    "machine.sinceShort": "{time}부터 연결 끊김",
    "machine.awayShort": "연결 끊김",
    "machine.newer":
      "그쪽 KohakuTerrarium이 더 최신 버전입니다. 이쪽을 먼저 업데이트한 뒤 그쪽에서 다시 시작하세요.",
    "machine.awayTitle": "연결이 끊긴 컴퓨터",
    "machine.noSessions": "기다리는 세션이 없습니다.",
    "machine.wait": "돌아올 때까지 기다리거나 다른 컴퓨터에서 이 세션을 이어갈 수 있습니다.",
    "machine.returning": "{machine}이(가) 돌아와 이 세션을 다시 시작하고 있습니다.",
    "machine.waitOnly": "돌아올 때까지 기다리세요. 지금 연결된 다른 컴퓨터가 없습니다.",
    "machine.readSaved": "저장된 내용 읽기",
    "machine.readConversation": "대화 읽기",
    "machine.silent": "{machine}이(가) 지금 응답하지 않습니다.",
    "machine.silentHint":
      "마지막으로 받은 내용입니다. 잠시 기다리세요. 계속 응답이 없으면 곧 연결이 끊긴 것으로 처리되며, 그때 다른 컴퓨터에서 이어갈 수 있습니다.",
    "machine.takeover.choose": "이어갈 컴퓨터",
    "machine.takeover.resumeOn": "{machine}에서 이어가기",
    "machine.takeover.onReturn":
      "{machine}이(가) 돌아오면 그쪽 사본은 멈추고, 혼자 한 일은 이 세션의 분기가 됩니다.",
    "machine.status.online": "연결됨",
    "machine.lastKnown": "마지막으로 확인된 상태",
    "machine.status.silent": "응답 없음",
    "machine.status.unknown": "알 수 없음",
    "machine.copy.chip": "{machine}에서 보존",
    "machine.copy.hint": "세션이 다른 컴퓨터에서 이어지는 동안 {machine}이(가) 혼자 한 일입니다.",
    "machine.sessions": "세션 {n}개",
    "machine.removedLater": "{machine}의 {names}: 그 컴퓨터가 돌아오면 제거됩니다",
    "machine.stoppedLater": "{machine}의 {names}: 그 컴퓨터가 돌아오면 중지됩니다",
    "machine.stopsThen": "돌아오면 중지됩니다",
    "machine.endedLater": "{machine}의 {names}: 그 컴퓨터가 돌아오면 종료됩니다",
    "machine.endsThen": "돌아오면 종료됩니다",
    "machine.sessionStops": "이 세션은 {machine}이(가) 돌아오면 중지됩니다.",
    "machine.sessionEnds": "이 세션은 {machine}이(가) 돌아오면 종료됩니다.",
    "machine.keep": "계속 실행",
    "machine.pausesThen": "돌아오면 일시 중지됩니다",
    "machine.changeThen": "{machine}이(가) 돌아오면 변경할 수 있음",
    "machine.notBack": "되살리지 못함",
    "machine.notBackOn": "{machine}에서 {name}을(를) 되살리지 못했습니다",
    "machine.triesAgain": "{time}에 다시 시도합니다",
    "machine.changeBack": "다시 실행되면 변경할 수 있음",
    "machine.countAway": "{n}마리 연결 안 됨",
    "machine.keptAsOf": "{time} 기준 내용입니다. {machine}이(가) 연결되어 있지 않습니다.",
    "machine.keptThere": "이 메시지는 {machine}에 있습니다. 돌아오면 여기에 표시됩니다.",
    "machine.removed": "이 세션의 크리처가 모두 제거되었습니다.",
    "machine.partAway":
      "{machine}이(가) 연결되어 있지 않습니다. 그 뒤 {names}이(가) 거기서 한 일은 다시 연결되면 표시됩니다.",
    "machine.partGone": "{machine}에서 실행된 부분은 더 이상 여기에 저장되어 있지 않습니다.",
  },
  de: {
    "machine.brings.package": "Beim Start wird zuerst {package} auf {machine} installiert.",
    "machine.brings.creature": "Beim Start wird es an {machine} geschickt.",
    "machine.own.startCutOff":
      "Der Prozess, in dem die Kreaturen laufen, endete, während diese Sitzung startete. KohakuTerrarium startet ihn von selbst neu. Falls die Sitzung gestartet ist, erscheint sie in der Liste.",
    "machine.own.addCutOff":
      "Der Prozess, in dem die Kreaturen laufen, endete, während diese Kreatur hinzugefügt wurde. KohakuTerrarium startet ihn von selbst neu. Falls die Kreatur hinzugefügt ist, erscheint sie in der Sitzung.",
    "machine.notThere":
      "{machine} ist gerade nicht verbunden, es wurde nichts geändert. Versuche es noch einmal, wenn die Maschine wieder da ist.",
    "machine.own.notThere":
      "Der Host ist gerade nicht verbunden, es wurde nichts geändert. Versuche es noch einmal, wenn er wieder da ist.",
    "machine.own.lost":
      "Der Prozess, in dem die Kreaturen laufen, endete, bevor er geantwortet hat. KohakuTerrarium startet ihn von selbst neu. Falls sich dann nichts geändert hat, versuche es noch einmal.",
    "machine.own.slow":
      "Der Prozess, in dem die Kreaturen laufen, braucht lange für eine Antwort. Vielleicht wird es trotzdem noch erledigt; falls nicht, versuche es später noch einmal.",
    "machine.own.starting":
      "Der Prozess, in dem die Kreaturen laufen, startet noch. Es wurde nichts getan; versuche es gleich noch einmal.",
    "machine.startCutOff":
      "Die Verbindung zu {machine} brach ab, während diese Sitzung startete. Falls sie gestartet ist, erscheint sie in der Liste, sobald {machine} wieder da ist.",
    "machine.addCutOff":
      "Die Verbindung zu {machine} brach ab, während diese Kreatur hinzugefügt wurde. Falls sie hinzugefügt ist, erscheint sie in der Sitzung, sobald {machine} wieder da ist.",
    "machine.startSlow":
      "{machine} braucht lange, um diese Sitzung zu starten. Sie kann noch starten; dann erscheint sie in der Liste.",
    "machine.addSlow":
      "{machine} braucht lange, um diese Kreatur hinzuzufügen. Sie kann noch hinzukommen; dann erscheint sie in der Sitzung.",
    "machine.lost":
      "Die Verbindung zu {machine} brach ab, bevor eine Antwort kam. Falls sich nichts geändert hat, wenn {machine} wieder da ist, versuche es noch einmal.",
    "machine.slow":
      "{machine} braucht lange für eine Antwort. Vielleicht wird es trotzdem noch erledigt; falls nicht, versuche es später noch einmal.",
    "machine.own.ended": "Der Prozess der Kreaturen ist beendet",
    "machine.own.silent": "Der Prozess der Kreaturen antwortet noch nicht",
    "machine.lineBroke": "Verbindung zu {machine} abgebrochen",
    "lab.history.status.away": "Maschine nicht verbunden",
    "lab.history.status.awayOn": "{machine} nicht verbunden",
    "lab.history.status.awayHint": "Die Maschine, auf der diese Sitzung lief, ist nicht verbunden",
    "machine.messageWaits":
      "Noch nicht auf {machines}: Die Nachricht kommt dort an, sobald die Maschine zurück ist.",
    "machine.sentWhileAway":
      "Gesendet, während {machines} weg war. Die Nachricht kommt dort an, sobald {machines} zurück ist.",
    "machine.messageLost":
      "Nicht bei {machines} angekommen: Dort hört niemand mehr auf diesen Kanal.",
    "machine.rerunThen":
      "{machine} ist nicht da. Speichern und erneut ausführen geht, sobald sie wieder da ist.",
    "machine.composer": "Nachricht… {machine} erhält sie nach der Rückkehr",
    "machine.oldAddress":
      "Beim Beitritt hatte dieser Computer die Adresse {address}; sie hat sich geändert. Kommt die Maschine nicht zurück, führe den Befehl oben dort noch einmal aus.",
    "machine.clockAhead": "Die Uhr geht {time} vor. Die Listen hier sind berichtigt.",
    "machine.clockBehind": "Die Uhr geht {time} nach. Die Listen hier sind berichtigt.",
    "machine.waitsFor": "wartet seit {time} auf {machine}",
    "machine.waitsForHint":
      "Kommt an, sobald {machine} zurück ist. Der Server bewahrt sie bis dahin auf, auch über einen Neustart hinweg.",
    "machine.undelivered": "nicht zugestellt",
    "machine.undeliveredHint":
      "{machine} hat diese Nachricht nicht erhalten. Hol sie zurück, um sie erneut zu senden.",
    "machine.takeBack": "Nachricht zurückholen",
    "machine.notTakenBack":
      "Die Nachricht ließ sich nicht zurückholen. Sie ist vielleicht schon unterwegs.",
    "machine.callAway": "{machine} ist nicht verbunden. Das Ergebnis erscheint nach der Rückkehr.",
    "machine.away": "{machine} ist nicht verbunden.",
    "machine.awaySince": "{machine} ist seit {time} nicht verbunden.",
    "machine.sinceShort": "getrennt seit {time}",
    "machine.awayShort": "getrennt",
    "machine.newer":
      "Hat ein neueres KohakuTerrarium. Aktualisiere erst das hier, dann starte es dort neu.",
    "machine.awayTitle": "Nicht verbunden",
    "machine.noSessions": "Keine Sitzung wartet auf sie.",
    "machine.wait":
      "Warte, bis sie zurück ist, oder setze die Sitzung auf einer anderen Maschine fort.",
    "machine.returning": "{machine} ist zurück und startet diese Sitzung wieder.",
    "machine.waitOnly": "Warte, bis sie zurück ist. Zurzeit ist keine andere Maschine verbunden.",
    "machine.readSaved": "Gespeichertes lesen",
    "machine.readConversation": "Das Gespräch lesen",
    "machine.silent": "{machine} antwortet gerade nicht.",
    "machine.silentHint":
      "Du siehst, was sie zuletzt gemeldet hat. Warte: Schweigt sie weiter, gilt sie bald als nicht verbunden, und die Sitzung lässt sich auf einer anderen Maschine fortsetzen.",
    "machine.takeover.choose": "Maschine zum Fortsetzen",
    "machine.takeover.resumeOn": "Auf {machine} fortsetzen",
    "machine.takeover.onReturn":
      "Kommt {machine} zurück, wird ihre Kopie angehalten; was sie allein getan hat, wird ein Zweig dieser Sitzung.",
    "machine.status.online": "verbunden",
    "machine.lastKnown": "zuletzt bekannt",
    "machine.status.silent": "antwortet nicht",
    "machine.status.unknown": "unbekannt",
    "machine.copy.chip": "von {machine} behalten",
    "machine.copy.hint":
      "Was {machine} allein getan hat, während die Sitzung auf einer anderen Maschine weiterlief.",
    "machine.sessions": ({ n }) => (n === 1 ? "1 Sitzung" : `${n} Sitzungen`),
    "machine.removedLater":
      "{names} auf {machine}: wird entfernt, sobald die Maschine wieder da ist",
    "machine.stoppedLater":
      "{names} auf {machine}: wird angehalten, sobald die Maschine wieder da ist",
    "machine.stopsThen": "hält an, sobald sie wieder da ist",
    "machine.endedLater": "{names} auf {machine}: wird beendet, sobald die Maschine wieder da ist",
    "machine.endsThen": "endet, sobald sie wieder da ist",
    "machine.sessionStops": "Diese Sitzung wird angehalten, sobald {machine} wieder da ist.",
    "machine.sessionEnds": "Diese Sitzung endet, sobald {machine} wieder da ist.",
    "machine.keep": "Weiterlaufen lassen",
    "machine.pausesThen": "pausiert, sobald sie wieder da ist",
    "machine.changeThen": "änderbar, sobald {machine} wieder da ist",
    "machine.notBack": "nicht wiederhergestellt",
    "machine.notBackOn": "{name} konnte auf {machine} nicht wiederhergestellt werden",
    "machine.triesAgain": "Nächster Versuch um {time}",
    "machine.changeBack": "änderbar, sobald sie wieder läuft",
    "machine.countAway": "{n} nicht verbunden",
    "machine.keptAsOf": "Stand {time}. {machine} ist nicht verbunden.",
    "machine.keptThere":
      "Diese Nachrichten liegen auf {machine}. Sie erscheinen hier nach der Rückkehr.",
    "machine.removed": "Die Kreaturen dieser Sitzung wurden entfernt.",
    "machine.partAway":
      "{machine} ist nicht verbunden. Was {names} dort seitdem getan hat, erscheint, sobald die Maschine zurück ist.",
    "machine.partGone": "Was auf {machine} lief, ist hier nicht mehr gespeichert.",
  },
}
