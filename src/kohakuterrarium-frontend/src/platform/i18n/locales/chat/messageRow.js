// Texts of one row of the conversation: where it came from, its edit form, its versions.
export default {
  en: {
    "chat.row.folderMoved": "The working folder was changed from {from} to {to}",
    "chat.row.folderThere":
      "The messages above were made on {machine}, in {from}. The files changed there are not in {to}.",
    "chat.row.folderNow": "The working folder is now {to}",
    "chat.noModel.title": "There is no model yet",
    "chat.noModel.text": "Add a provider, then send the message again. The conversation is kept.",
    "chat.noModel.ask":
      "Ask whoever runs this KT to add a provider, then send the message again. The conversation is kept.",
    "chat.noModel.open": "Add a provider",
    "chat.noModel.package.title": "{machine} lacks {package}",
    "chat.noModel.package.text":
      "The model of this creature needs it. Install it, then send the message again. The conversation is kept.",
    "chat.noModel.package.ask":
      "The model of this creature needs it. Ask whoever runs this KT to install it there, then send the message again.",
    "chat.noModel.package.install": "Install on {machine}",
    "chat.noModel.package.running": "Installing…",
    "chat.noModel.package.done": "Installed. Send the message again.",
    "chat.row.inboundFrom": "From {name}",
    "chat.row.inboundCount": ({ count }) => `${count} message${count === 1 ? "" : "s"}`,
    "chat.row.you": "You",
    "chat.row.inboundDirect": "direct",
    "chat.row.sender.nothing": "(finished without a written answer)",
    "chat.row.sender.failed": "(did not finish: {why})",
    "chat.row.sender.stopped": "(was stopped: {why})",
    "chat.row.sender.interrupted": "(was interrupted)",
    "chat.row.ping": "· ping (no content)",
    "chat.row.triggered": "A trigger fired",
    "chat.row.triggeredBy": "Triggered by {name}",
    "trigger.kind.timer": "timer",
    "trigger.kind.schedule": "schedule",
    "trigger.kind.happening": "something on your phone",
    "trigger.kind.channel": "channel",
    "trigger.kind.context": "context change",
    "chat.row.queued": "Queued",
    "chat.row.editHint": "Ctrl/Cmd+Enter to rerun · Esc to cancel",
    "chat.row.saveRerun": "Save & Rerun",
    "chat.row.saveRerunLabel": "Save and rerun",
    "chat.row.starting": "Starting...",
    "chat.row.prevEdit": "Previous edit",
    "chat.row.nextEdit": "Next edit",
    "chat.row.prevUserEdit": "Previous user edit",
    "chat.row.nextUserEdit": "Next user edit",
    "chat.row.edit": "Edit & rerun",
    "chat.row.editLabel": "Edit and rerun message",
    "chat.row.prevRegen": "Previous version of the reply",
    "chat.row.nextRegen": "Next version of the reply",
    "chat.row.regenerate": "Regenerate",
    "chat.row.regenerateLabel": "Regenerate response",
    "chat.row.apart": "Go on from here in a new session",
    "chat.row.apartDone": "This is a copy up to that answer; the first session stays as it is.",
    "chat.row.apartFailed": "Could not go on from here: {message}",
    "chat.row.compacting": "Compacting context...",
    "chat.row.compactAway": "Was compacting context when the machine went away",
    "chat.row.compactSkipped": "Compaction skipped",
    "chat.row.memoryKept": "memory kept word for word",
    "chat.row.compactIdle": "while you were away, before the model's cache of it ran out",
    "chat.row.compactBy": "by {model}",
    "chat.row.compactInstead": "{failed} failed ({error}); {model} wrote the summary",
    "chat.row.compactModelFailed": "{failed} failed ({error})",
    "chat.compactSkip.nothing": "nothing to summarize yet",
    "chat.compactSkip.plugin": "stopped by a plugin",
    "chat.compactSkip.failed": "the summary could not be written; nothing was changed",
    "chat.compactSkip.changed": "the conversation changed meanwhile",
    "chat.compactSkip.closing": "KT was shutting down",
    "chat.compactSkip.cancelled": "cancelled",
    "chat.compactSkip.error": "an error occurred",
    "chat.row.compacted": "Context Compacted (round {round})",
    "chat.row.youWrote": "What you wrote",
    "chat.row.youWroteNote": "Word for word, the oldest first.",
    "chat.row.messagesCompacted": ({ count }) =>
      `${count} message${count === 1 ? "" : "s"} summarized`,
    "chat.fileNote.goesOnHere":
      "This session was on {machine} and goes on here now. What is still done on {machine} comes in as a branch once it is connected again. To work with it on {machine}, open it in the app or on the page of KT.",
    "chat.fileNote.answering": "{machine} was answering this when it went out of reach.",
    "chat.fileNote.answerWaits":
      "If it finishes, its answer appears here once the machine is back.",
    "chat.fileNote.answerAgain": "Answer again here",
    "chat.fileNote.away": ({ machine, time, count }) =>
      `${machine} went on by itself (${time}): ${count} ${count === 1 ? "message" : "messages"}.`,
    "chat.fileNote.show": ({ count }) => (count === 1 ? "Show it" : "Show them"),
    "chat.fileNote.back": "Back",
    "chat.fileNote.wentOn":
      "An older version of KT went on in the old file of this session. That part is now the session “{session}”.",
    "chat.fileNote.damaged":
      "The file of this session was damaged. Everything that could still be read is here.",
    "chat.fileNote.damagedWithOld":
      "The file of this session was damaged. What could still be read, and what the older file has, is here.",
    "chat.fileNote.notSavedOn":
      "This session could not be saved on {machine}: {error}. KT keeps trying by itself. Remove the cause on {machine}; if KT is closed there before that works, the latest messages are kept in another folder of {machine} if there is room, and are back when KT opens the session again.",
    "chat.fileNote.notSaved":
      "This session could not be saved: {error}. KT keeps trying by itself. If the session or KT is closed before that works, the latest messages are kept in another folder if there is room, and are back when KT opens the session again.",
    "chat.fileNote.newElsewhere":
      "The former conversation of this creature is on another machine, so it began a new one here. It does not know what was said before.",
    "chat.fileNote.newConversation":
      "This creature could not go on with its former conversation, so it began a new one. It does not know what was said before.",
    "chat.fileNote.newWithText":
      "The program that runs this creature could not copy its conversation up to here, so it began a new one. It was given what was said before as text, without what its tools returned.",
    "chat.fileNote.newWithTextCut":
      "The program that runs this creature could not copy its conversation up to here, so it began a new one. It was given what was said before as text, without what its tools returned, and without the beginning, which was too long.",
    "chat.fileNote.pictureLeftOut": ({ service, count }) =>
      `${service} refused ${count === 1 ? "a picture" : `${count} pictures`}, so the creature goes on without ${count === 1 ? "it" : "them"}.`,
    "chat.fileNote.pictureLeftOutBy": ({ service, count, agent }) =>
      `${service} refused ${count === 1 ? "a picture" : `${count} pictures`}, so the sub-agent ${agent} goes on without ${count === 1 ? "it" : "them"}.`,
    "chat.fileNote.pictureLeftOutSide": ({ service, count }) =>
      `${service} refused ${count === 1 ? "a picture" : `${count} pictures`}, so the side question goes on without ${count === 1 ? "it" : "them"}.`,
    "chat.fileNote.recordingLeftOut": ({ service, count }) =>
      `${service} refused ${count === 1 ? "a recording" : `${count} recordings`}, so the creature goes on without ${count === 1 ? "it" : "them"}.`,
    "chat.fileNote.recordingLeftOutBy": ({ service, count, agent }) =>
      `${service} refused ${count === 1 ? "a recording" : `${count} recordings`}, so the sub-agent ${agent} goes on without ${count === 1 ? "it" : "them"}.`,
    "chat.fileNote.recordingLeftOutSide": ({ service, count }) =>
      `${service} refused ${count === 1 ? "a recording" : `${count} recordings`}, so the side question goes on without ${count === 1 ? "it" : "them"}.`,
    "chat.fileNote.key.limited": "The key “{key}” rests for a moment, because {service} limits it.",
    "chat.fileNote.key.limitedUntil": "{service} limits the key “{key}” until {time}.",
    "chat.fileNote.key.spent": "The key “{key}” of {service} has nothing left.",
    "chat.fileNote.key.spentUntil": "The key “{key}” of {service} has nothing left until {time}.",
    "chat.fileNote.key.wrong": "{service} does not accept the key “{key}”.",
    "chat.fileNote.key.gone": "The key “{key}” that was chosen for {service} is no longer there.",
    "chat.fileNote.key.now": "KT goes on with the key “{key}”.",
    "chat.fileNote.key.nowBy": "The sub-agent {agent} goes on with the key “{key}”.",
    "chat.fileNote.littleRoom":
      "{program} gives {model} only {room} tokens of context. KT leaves out what does not fit, so the creature knows less at a time. This gives it more: {setting}",
    "chat.fileNote.lessRoom":
      "{program} gives {model} only {room} of the {most} tokens of context it can have. KT leaves out what does not fit, so the creature knows less at a time. This gives it more: {setting}",
    "chat.fileNote.requestCut":
      "The last request was about {size} tokens, and {program} gives {model} only {room}. It leaves out the rest without saying so, so the model has not read everything.",
    "chat.fileNote.longMessage":
      "This message is about {size} tokens, too much at once for the {room} tokens of context that {model} has. The creature gets its beginning, its end and the place of a file with all of it, which it can read in parts.",
    "chat.fileNote.callsAsText":
      "{model} takes no tool calls where it runs, so KT has it write them as text. That works less well than with a model that takes them.",
    "chat.fileNote.notInBranchWere":
      "Not in this branch: {names}. They were in the team at that moment, but the first session does not know how they were set up.",
    "chat.fileNote.notInBranchMaybe":
      "Not in this branch: {names}. They left the team, and the first session does not know when.",
    "chat.fileNote.notInBranchMachines":
      "Not in this branch: what the team had on {machines}. The files of that are gone.",
    "chat.fileNote.modelGone":
      "{model}, the model of this creature, cannot be used. {error} It goes on with {now}.",
    "chat.fileNote.noModelLeft":
      "{model}, the model of this creature, cannot be used. {error} Choose another one for it.",
    "chat.fileNote.folderGone":
      "The working folder {folder} is not there. What this creature does with files or commands fails until it is back or another is chosen.",
    "chat.fileNote.mcpMissing": "This creature works without the MCP server “{server}”.",
    "chat.fileNote.keyMissingFile":
      "This creature works without {key}, which is not on the computer it runs on: write it into {file}, then open the session again.",
    "chat.fileNote.keyMissingCommand":
      "This creature works without {key}, which is not on the computer it runs on: give it there with “{command}”, then open the session again.",
    "chat.fileNote.keyMissingOptions":
      "This creature works without {key}, which is not on the computer it runs on: give it again in the options of “{options}”.",
    "chat.fileNote.pluginFailed":
      "The plugin “{plugin}” failed in {hook}, so it did nothing there.",
    "chat.fileNote.guardFailed":
      "The plugin “{plugin}” failed, so calls are refused until it works again or is switched off.",
    "chat.fileNote.callUnchecked":
      "The plugin “{plugin}” failed, so this call of {tool} went on without its check.",
    "chat.fileNote.heldUp":
      "“{part}” held up everything else in KT for {seconds} s within a minute. Its author can change that: long work belongs behind `await`.",
    "chat.fileNote.outputFailed": "The output “{part}” failed, so something is missing there.",
    "chat.fileNote.factsMissing":
      "This session was joined or split, and KT could not write into its new file: {missing}. The conversation is all here.",
    "chat.fileNote.fact.origin": "which sessions it came from",
    "chat.fileNote.fact.settings": "how it is opened again",
    "chat.fileNote.fact.owners": "whose it is",
    "chat.fileNote.fact.team": "who is in the team",
    "chat.fileNote.fact.starter": "who started it",
    "chat.fileNote.fact.trust": "what you allowed in it, so KT may ask again",
    "chat.fileNote.textRepeated":
      "The plugin “{part}” gives the model the same text again with every request, which costs more each time.",
    "chat.row.notCompacted": "Not compacted",
    "chat.fileNote.unreadable": "Part of this session could not be read:",
    "chat.fileNote.entries": ({ count }) =>
      `${count} ${count === 1 ? "entry of the history" : "entries of the history"}`,
    "chat.fileNote.others": ({ count }) =>
      `${count} ${count === 1 ? "other record" : "other records"}`,
    "chat.fileNote.conversation": "the saved conversation, put together again from the history",
    "chat.fileNote.file": "Untouched file:",
    "chat.row.cleared": "Context Cleared",
    "chat.row.stoppedByYou": "Stopped by you",
    "chat.row.stoppedBy": "Stopped by {name}",
    "chat.row.messagesCleared": ({ count }) => `${count} message${count === 1 ? "" : "s"}`,
    "chat.row.thinking": "Thinking",
    "chat.row.generatedImage": "generated image",
    "chat.row.subagentResult": "Sub-agent result · {label}",
    "chat.row.toolResult": "Tool result · {label}",
    "chat.row.stopped": "Stopped",
    "chat.row.error": "Error",
    "chat.stopped.repeat_refused": "The same call was refused {count} times ({tool})",
    "chat.stopped.budget.model_calls":
      "The limit of model calls ({count}) is reached (session → Settings → Tools & Plugins → budget)",
    "chat.stopped.budget.tool_calls":
      "The limit of tool calls ({count}) is reached (session → Settings → Tools & Plugins → budget)",
    "chat.stopped.budget.seconds":
      "The limit of seconds ({count}) is reached (session → Settings → Tools & Plugins → budget)",
    "chat.stopped.budget.money":
      "The money limit of {count} is reached (session → Settings → Tools & Plugins → budget)",
    "chat.stopped.cost_reached_team":
      "The money limit of ${limit} is reached: ${used} used, ${own} by this creature and ${team} by those it spawned ({who})",
    "chat.fileNote.limitAbove":
      "The money limit of ${limit} that {name} and the creatures below it share is reached. This creature goes on once you allow {name} more.",
    "chat.stopped.cost_reached":
      "The money limit of ${limit} is reached: ${used} used, sub-agents and /btw included",
    "chat.stopped.goOn": "Go on with ${more} more",
    "chat.row.moreAllowed": "You allowed more. The creature goes on.",
    "chat.fileNote.notCountedPrice":
      "KT does not know the price of {model}, so what it costs is not counted for the money limit.",
    "chat.fileNote.notCountedPriceBy":
      "A sub-agent or a compaction used a model whose price KT does not know. What that costs is not counted for the money limit.",
    "chat.fileNote.givePrice":
      "You can give it in Settings → Models, under Price; from then on it counts.",
    "chat.fileNote.notCountedSubscription":
      "Your subscription pays for {model}, so nothing of it is counted for the money limit.",
    "chat.fileNote.notCountedSubscriptionBy":
      "A sub-agent or a compaction used a model that your subscription pays for. Nothing of that is counted for the money limit.",
    "chat.stopped.max_turns": "The creature has ended: it reached the limit of its turns ({count})",
    "chat.stopped.max_tokens": "The creature has ended: it reached its limit of {limit} tokens",
    "chat.stopped.max_duration":
      "The creature has ended: it reached its limit of {seconds} seconds of work",
    "chat.stopped.idle_timeout": "The creature has ended: nothing happened for {seconds} seconds",
    "chat.stopped.keyword": "The creature has ended: it said “{keyword}”",
    "chat.stopped.max_iterations": "The creature has ended: its budget of model calls is used up",
  },
  "zh-TW": {
    "chat.row.folderMoved": "工作資料夾已從 {from} 改為 {to}",
    "chat.row.folderThere":
      "上面的訊息是在 {machine} 的 {from} 裡產生的。在那裡改的檔案不在 {to} 裡。",
    "chat.row.folderNow": "工作資料夾現在是 {to}",
    "chat.noModel.title": "還沒有模型可用",
    "chat.noModel.text": "加入供應商後，再把訊息送一次。對話都還在。",
    "chat.noModel.ask": "請管理這個 KT 的人加入供應商，再把訊息送一次。對話都還在。",
    "chat.noModel.open": "加入供應商",
    "chat.noModel.package.title": "{machine} 還沒有 {package}",
    "chat.noModel.package.text": "這隻生物的模型需要它。裝好後再把訊息送一次，對話都還在。",
    "chat.noModel.package.ask":
      "這隻生物的模型需要它。請管理這個 KT 的人裝到那台電腦，再把訊息送一次。",
    "chat.noModel.package.install": "安裝到 {machine}",
    "chat.noModel.package.running": "安裝中…",
    "chat.noModel.package.done": "裝好了，把訊息再送一次吧。",
    "chat.row.inboundFrom": "來自 {name}",
    "chat.row.inboundCount": "{count} 則訊息",
    "chat.row.you": "你",
    "chat.row.inboundDirect": "私訊",
    "chat.row.sender.nothing": "（做完了，沒有寫下回答）",
    "chat.row.sender.failed": "（沒有做完：{why}）",
    "chat.row.sender.stopped": "（被停下：{why}）",
    "chat.row.sender.interrupted": "（被中斷）",
    "chat.row.ping": "· 只有通知（無內容）",
    "chat.row.triggered": "觸發器啟動了",
    "chat.row.triggeredBy": "由 {name} 觸發",
    "trigger.kind.timer": "計時器",
    "trigger.kind.schedule": "排程",
    "trigger.kind.happening": "手機事件",
    "trigger.kind.channel": "頻道",
    "trigger.kind.context": "context 變化",
    "chat.row.queued": "排隊中",
    "chat.row.editHint": "Ctrl/Cmd+Enter 重新執行 · Esc 取消",
    "chat.row.saveRerun": "儲存並重新執行",
    "chat.row.saveRerunLabel": "儲存並重新執行",
    "chat.row.starting": "正在開始…",
    "chat.row.prevEdit": "上一個編輯版本",
    "chat.row.nextEdit": "下一個編輯版本",
    "chat.row.prevUserEdit": "上一個編輯版本",
    "chat.row.nextUserEdit": "下一個編輯版本",
    "chat.row.edit": "編輯並重新執行",
    "chat.row.editLabel": "編輯訊息並重新執行",
    "chat.row.prevRegen": "上一個回覆版本",
    "chat.row.nextRegen": "下一個回覆版本",
    "chat.row.regenerate": "重新產生",
    "chat.row.regenerateLabel": "重新產生回覆",
    "chat.row.apart": "從這裡開新的對話繼續",
    "chat.row.apartDone": "這是到那則回答為止的副本，原本的對話不變。",
    "chat.row.apartFailed": "無法從這裡繼續：{message}",
    "chat.row.compacting": "正在壓縮 context…",
    "chat.row.compactAway": "電腦離線時正在壓縮 context",
    "chat.row.compactSkipped": "已略過壓縮",
    "chat.row.memoryKept": "記憶逐字保留",
    "chat.row.compactIdle": "在你離開時、模型快取過期之前",
    "chat.row.compactBy": "由 {model} 撰寫",
    "chat.row.compactInstead": "{failed} 失敗（{error}），改由 {model} 撰寫摘要",
    "chat.row.compactModelFailed": "{failed} 失敗（{error}）",
    "chat.compactSkip.nothing": "還沒有可以摘要的內容",
    "chat.compactSkip.plugin": "被外掛停止",
    "chat.compactSkip.failed": "無法寫出摘要，內容沒有改動",
    "chat.compactSkip.changed": "期間對話有變動",
    "chat.compactSkip.closing": "KT 正在關閉",
    "chat.compactSkip.cancelled": "已取消",
    "chat.compactSkip.error": "發生錯誤",
    "chat.row.compacted": "context 已壓縮（第 {round} 次）",
    "chat.row.youWrote": "你說過的話",
    "chat.row.youWroteNote": "逐字保留，最早的在前面。",
    "chat.row.messagesCompacted": "已摘要 {count} 則訊息",
    "chat.fileNote.goesOnHere":
      "這段對話原本在 {machine} 上，現在改在這裡繼續。{machine} 上之後若有新進展，重新連上後會以分支併進來。想在 {machine} 上做，請用 App 或那台的網頁打開。",
    "chat.fileNote.answering": "{machine} 正在回答這則訊息時離線了。",
    "chat.fileNote.answerWaits": "如果它答完了，重新連上後回答會出現在這裡。",
    "chat.fileNote.answerAgain": "在這裡重新回答",
    "chat.fileNote.away": "{machine} 離線時自己繼續了對話（{time}）：{count} 則訊息。",
    "chat.fileNote.show": "顯示",
    "chat.fileNote.back": "返回",
    "chat.fileNote.wentOn":
      "舊版 KT 在這份紀錄的舊檔案裡繼續了對話。那一段現在是另一段對話「{session}」。",
    "chat.fileNote.damaged": "這份對話紀錄的檔案損壞了。還讀得出來的都在這裡。",
    "chat.fileNote.damagedWithOld":
      "這份對話紀錄的檔案損壞了。還讀得出來的，加上舊檔案裡有的，都在這裡。",
    "chat.fileNote.notSavedOn":
      "這段對話沒辦法存到 {machine}：{error}。KT 會自己一直重試；請到 {machine} 上排除原因。如果排除之前那邊的 KT 就關掉了，只要 {machine} 還有空間，最新的訊息會暫存在那裡的另一個資料夾，下次打開這段對話時會回來。",
    "chat.fileNote.notSaved":
      "這段對話存不下來：{error}。KT 會自己一直重試。如果成功之前就關掉這段對話或 KT，只要還有空間，最新的訊息會暫存在另一個資料夾，下次打開時會回來。",
    "chat.fileNote.newElsewhere":
      "這隻生物原本的對話在另一台電腦上，所以它在這裡開了新的，不知道之前講過什麼。",
    "chat.fileNote.newConversation":
      "這隻生物沒辦法接著原本的對話做，所以開了新的，不知道之前講過什麼。",
    "chat.fileNote.newWithText":
      "執行這隻生物的程式沒辦法把對話複製到這裡，所以另開了新的。之前講過的內容已用純文字交給它，但不含當時工具回傳的結果。",
    "chat.fileNote.newWithTextCut":
      "執行這隻生物的程式沒辦法把對話複製到這裡，所以另開了新的。之前講過的內容已用純文字交給它，但不含當時工具回傳的結果，開頭也因為太長而省略了。",
    "chat.fileNote.pictureLeftOut":
      "{service} 拒絕了 {count} 張圖片，所以生物略過它們，繼續做下去。",
    "chat.fileNote.pictureLeftOutBy":
      "{service} 拒絕了 {count} 張圖片，所以 sub-agent {agent} 略過它們，繼續做下去。",
    "chat.fileNote.pictureLeftOutSide":
      "{service} 拒絕了 {count} 張圖片，所以「順便問」略過它們，繼續做下去。",
    "chat.fileNote.recordingLeftOut":
      "{service} 拒絕了 {count} 段錄音或影片，所以生物略過它們，繼續做下去。",
    "chat.fileNote.recordingLeftOutBy":
      "{service} 拒絕了 {count} 段錄音或影片，所以 sub-agent {agent} 略過它們，繼續做下去。",
    "chat.fileNote.recordingLeftOutSide":
      "{service} 拒絕了 {count} 段錄音或影片，所以「順便問」略過它們，繼續做下去。",
    "chat.fileNote.key.limited": "{service} 對金鑰「{key}」限流，所以它先休息一下。",
    "chat.fileNote.key.limitedUntil": "{service} 對金鑰「{key}」限流到 {time}。",
    "chat.fileNote.key.spent": "{service} 的金鑰「{key}」額度用完了。",
    "chat.fileNote.key.spentUntil": "{service} 的金鑰「{key}」額度用完了，{time} 恢復。",
    "chat.fileNote.key.wrong": "{service} 不接受金鑰「{key}」。",
    "chat.fileNote.key.gone": "替 {service} 選的金鑰「{key}」已經不在了。",
    "chat.fileNote.key.now": "KT 改用金鑰「{key}」繼續。",
    "chat.fileNote.key.nowBy": "sub-agent {agent} 改用金鑰「{key}」繼續。",
    "chat.fileNote.littleRoom":
      "{program} 只給 {model} {room} token 的 context。放不下的 KT 會省略，所以這隻生物一次記得的比較少。要給它更多，這樣設定：{setting}",
    "chat.fileNote.lessRoom":
      "{model} 最多能有 {most} token 的 context，{program} 只給它 {room}。放不下的 KT 會省略，所以這隻生物一次記得的比較少。要給它更多，這樣設定：{setting}",
    "chat.fileNote.requestCut":
      "剛才的請求大約 {size} token，{program} 只給 {model} {room}。多出來的部分它默默丟掉，所以模型沒有讀到全部。",
    "chat.fileNote.longMessage":
      "這則訊息大約 {size} token，{model} 的 context 只有 {room} token，一次塞不下。生物會拿到開頭、結尾，和存了全文的檔案位置，可以分段讀。",
    "chat.fileNote.callsAsText":
      "{model} 在它執行的地方不支援工具呼叫，KT 改讓它用文字寫出呼叫。效果比不上支援工具呼叫的模型。",
    "chat.fileNote.notInBranchWere":
      "這個分支裡沒有 {names}。那時它們在團隊裡，但原本的對話沒記下它們的設定。",
    "chat.fileNote.notInBranchMaybe":
      "這個分支裡沒有 {names}。它們已經離開團隊，但原本的對話沒記下是什麼時候。",
    "chat.fileNote.notInBranchMachines":
      "這個分支裡沒有團隊在 {machines} 上的部分，那些檔案已經不在了。",
    "chat.fileNote.modelGone": "這隻生物的模型 {model} 現在不能用。{error} 它先改用 {now}。",
    "chat.fileNote.noModelLeft": "這隻生物的模型 {model} 現在不能用。{error} 請幫它選另一個模型。",
    "chat.fileNote.folderGone":
      "工作資料夾 {folder} 不在了。在它回來或換一個之前，這隻生物的檔案操作和指令都會失敗。",
    "chat.fileNote.mcpMissing": "這隻生物現在沒有 MCP 伺服器「{server}」可用。",
    "chat.fileNote.keyMissingFile":
      "這隻生物現在沒有 {key} 可用，因為它執行的那台電腦上沒有：把它寫進 {file}，再重新打開對話。",
    "chat.fileNote.keyMissingCommand":
      "這隻生物現在沒有 {key} 可用，因為它執行的那台電腦上沒有：在那台用「{command}」填入，再重新打開對話。",
    "chat.fileNote.keyMissingOptions":
      "這隻生物現在沒有 {key} 可用，因為它執行的那台電腦上沒有：到「{options}」的選項裡再填一次。",
    "chat.fileNote.pluginFailed": "外掛「{plugin}」在 {hook} 出錯，所以沒有起作用。",
    "chat.fileNote.guardFailed": "外掛「{plugin}」出錯，在它恢復正常或被關掉之前，呼叫都會被拒絕。",
    "chat.fileNote.callUnchecked":
      "外掛「{plugin}」出錯，所以這次 {tool} 呼叫沒有經過它的檢查就繼續了。",
    "chat.fileNote.heldUp":
      "「{part}」在一分鐘內讓 KT 的其他工作等了 {seconds} 秒。它的作者可以改善：耗時的工作要放在 `await` 後面。",
    "chat.fileNote.outputFailed": "輸出「{part}」出錯，所以那裡會少一些內容。",
    "chat.fileNote.factsMissing":
      "這段對話剛合併或分開，KT 沒能把這些寫進新檔案：{missing}。對話都還在。",
    "chat.fileNote.fact.origin": "來自哪些對話",
    "chat.fileNote.fact.settings": "怎麼再次打開",
    "chat.fileNote.fact.owners": "屬於誰",
    "chat.fileNote.fact.team": "團隊裡有誰",
    "chat.fileNote.fact.starter": "由誰開始",
    "chat.fileNote.fact.trust": "你允許過什麼，所以 KT 可能會再問一次",
    "chat.fileNote.textRepeated": "外掛「{part}」每次請求都再給模型同一段文字，所以一次比一次貴。",
    "chat.row.notCompacted": "沒有壓縮",
    "chat.fileNote.unreadable": "這段對話紀錄有一部分讀不出來：",
    "chat.fileNote.entries": "{count} 筆歷史紀錄",
    "chat.fileNote.others": "{count} 筆其他紀錄",
    "chat.fileNote.conversation": "儲存的對話，已從歷史紀錄重新組成",
    "chat.fileNote.file": "未更動的檔案：",
    "chat.row.cleared": "context 已清除",
    "chat.row.stoppedByYou": "你按了停止",
    "chat.row.stoppedBy": "{name} 停止了它",
    "chat.row.messagesCleared": "{count} 則訊息",
    "chat.row.thinking": "思考",
    "chat.row.generatedImage": "產生的圖片",
    "chat.row.subagentResult": "sub-agent 結果 · {label}",
    "chat.row.toolResult": "工具結果 · {label}",
    "chat.row.stopped": "已停止",
    "chat.row.error": "錯誤",
    "chat.stopped.repeat_refused": "同一個呼叫被拒絕了 {count} 次（{tool}）",
    "chat.stopped.budget.model_calls":
      "模型呼叫已達上限 {count} 次（這段對話的「設定」→ 工具與外掛 → budget）",
    "chat.stopped.budget.tool_calls":
      "工具呼叫已達上限 {count} 次（這段對話的「設定」→ 工具與外掛 → budget）",
    "chat.stopped.budget.seconds":
      "執行時間已達上限 {count} 秒（這段對話的「設定」→ 工具與外掛 → budget）",
    "chat.stopped.budget.money":
      "已達 {count} 的金額上限（這段對話的「設定」→ 工具與外掛 → budget）",
    "chat.stopped.cost_reached_team":
      "已達 ${limit} 的金額上限：花了 ${used}，這隻生物自己 ${own}，它開出來的 ${team}（{who}）",
    "chat.fileNote.limitAbove":
      "{name} 和它開出來的生物共用的 ${limit} 金額上限到了。你讓 {name} 多用一些，這隻生物就會繼續。",
    "chat.stopped.cost_reached": "已達 ${limit} 的金額上限：包含 sub-agent 和 /btw，花了 ${used}",
    "chat.stopped.goOn": "再加 ${more} 繼續",
    "chat.row.moreAllowed": "你提高了上限，生物會接著做下去。",
    "chat.fileNote.notCountedPrice": "KT 不知道 {model} 的價格，所以它花的錢不算進金額上限。",
    "chat.fileNote.notCountedPriceBy":
      "有 sub-agent 或壓縮用了 KT 不知道價格的模型。那些花費不算進金額上限。",
    "chat.fileNote.givePrice": "你可以在 設定 → 模型 的「價格」裡填寫，之後就會算。",
    "chat.fileNote.notCountedSubscription": "{model} 由你的訂閱支付，所以完全不算進金額上限。",
    "chat.fileNote.notCountedSubscriptionBy":
      "有 sub-agent 或壓縮用了由你訂閱支付的模型。那些完全不算進金額上限。",
    "chat.stopped.max_turns": "生物已結束：已達 {count} 輪的上限",
    "chat.stopped.max_tokens": "生物已結束：已達 {limit} 個 token 的上限",
    "chat.stopped.max_duration": "生物已結束：已達工作時間上限 {seconds} 秒",
    "chat.stopped.idle_timeout": "生物已結束：{seconds} 秒內沒有任何事發生",
    "chat.stopped.keyword": "生物已結束：它說了「{keyword}」",
    "chat.stopped.max_iterations": "生物已結束：模型呼叫的額度用完了",
  },
  "zh-CN": {
    "chat.row.folderMoved": "工作目录已从 {from} 改为 {to}",
    "chat.row.folderThere":
      "上面的消息是在 {machine} 的 {from} 里做的，那边改过的文件不在 {to} 里。",
    "chat.row.folderNow": "工作目录现在是 {to}",
    "chat.noModel.title": "还没有模型可用",
    "chat.noModel.text": "添加供应商后，再把消息发一次。聊天记录还在。",
    "chat.noModel.ask": "请让管理这个 KT 的人添加供应商，再把消息发一次。聊天记录还在。",
    "chat.noModel.open": "添加供应商",
    "chat.noModel.package.title": "{machine} 还没有 {package}",
    "chat.noModel.package.text": "这只生物用的模型需要它。装好后再把消息发一次，对话还在。",
    "chat.noModel.package.ask":
      "这只生物用的模型需要它。请让管理这个 KT 的人在那台机器上装好，再把消息发一次。",
    "chat.noModel.package.install": "安装到 {machine}",
    "chat.noModel.package.running": "安装中…",
    "chat.noModel.package.done": "装好了，把消息再发一次吧。",
    "chat.row.inboundFrom": "来自 {name}",
    "chat.row.inboundCount": "{count} 条消息",
    "chat.row.you": "你",
    "chat.row.inboundDirect": "私信",
    "chat.row.sender.nothing": "（做完了，没有写下回答）",
    "chat.row.sender.failed": "（没有做完：{why}）",
    "chat.row.sender.stopped": "（被停下：{why}）",
    "chat.row.sender.interrupted": "（被中断）",
    "chat.row.ping": "· 仅通知（无内容）",
    "chat.row.triggered": "触发器启动了",
    "chat.row.triggeredBy": "由 {name} 触发",
    "trigger.kind.timer": "定时器",
    "trigger.kind.schedule": "定时任务",
    "trigger.kind.happening": "手机事件",
    "trigger.kind.channel": "频道",
    "trigger.kind.context": "上下文变化",
    "chat.row.queued": "排队中",
    "chat.row.editHint": "Ctrl/Cmd+Enter 重新运行 · Esc 取消",
    "chat.row.saveRerun": "保存并重新运行",
    "chat.row.saveRerunLabel": "保存并重新运行",
    "chat.row.starting": "正在开始…",
    "chat.row.prevEdit": "上一个编辑版本",
    "chat.row.nextEdit": "下一个编辑版本",
    "chat.row.prevUserEdit": "上一个编辑版本",
    "chat.row.nextUserEdit": "下一个编辑版本",
    "chat.row.edit": "编辑并重新运行",
    "chat.row.editLabel": "编辑消息并重新运行",
    "chat.row.prevRegen": "上一个回复版本",
    "chat.row.nextRegen": "下一个回复版本",
    "chat.row.regenerate": "重新生成",
    "chat.row.regenerateLabel": "重新生成回复",
    "chat.row.apart": "从这里开个新对话继续",
    "chat.row.apartDone": "这是截到那条回答为止的副本，原来的对话不变。",
    "chat.row.apartFailed": "无法从这里继续：{message}",
    "chat.row.compacting": "正在压缩上下文…",
    "chat.row.compactAway": "机器离线时正在压缩上下文",
    "chat.row.compactSkipped": "已跳过压缩",
    "chat.row.memoryKept": "记忆逐字保留",
    "chat.row.compactIdle": "在你离开时、模型的缓存到期之前",
    "chat.row.compactBy": "由 {model} 撰写",
    "chat.row.compactInstead": "{failed} 失败（{error}），改由 {model} 撰写摘要",
    "chat.row.compactModelFailed": "{failed} 失败（{error}）",
    "chat.compactSkip.nothing": "还没有可以摘要的内容",
    "chat.compactSkip.plugin": "被插件停止",
    "chat.compactSkip.failed": "无法写出摘要，内容没有改动",
    "chat.compactSkip.changed": "期间聊天记录有变动",
    "chat.compactSkip.closing": "KT 正在关闭",
    "chat.compactSkip.cancelled": "已取消",
    "chat.compactSkip.error": "发生错误",
    "chat.row.compacted": "上下文已压缩（第 {round} 次）",
    "chat.row.youWrote": "你说过的话",
    "chat.row.youWroteNote": "逐字保留，最早的在前面。",
    "chat.row.messagesCompacted": ({ count }) => `${count} 条消息已压缩成摘要`,
    "chat.fileNote.goesOnHere":
      "这个对话原来在 {machine} 上，现在在这里继续。{machine} 上如果还有新内容，重新连上后会作为分支加进来。想在 {machine} 上继续，请用应用或网页打开它。",
    "chat.fileNote.answering": "{machine} 正在回答这条消息时离线了。",
    "chat.fileNote.answerWaits": "如果它答完了，重新连上后回答会出现在这里。",
    "chat.fileNote.answerAgain": "在这里重新回答",
    "chat.fileNote.away": ({ machine, time, count }) =>
      `${machine} 离线期间自己继续过（${time}）：${count} 条消息。`,
    "chat.fileNote.show": "显示",
    "chat.fileNote.back": "返回",
    "chat.fileNote.wentOn":
      "旧版 KT 在这个对话的旧记录文件里继续过。那一段现在是单独的对话“{session}”。",
    "chat.fileNote.damaged": "这个对话的记录文件损坏了。能读出来的内容都在这里。",
    "chat.fileNote.damagedWithOld":
      "这个对话的记录文件损坏了。能读出来的内容，加上旧文件里的内容，都在这里。",
    "chat.fileNote.notSavedOn":
      "这个对话没能保存到 {machine} 上：{error}。KT 会自动重试，请到 {machine} 上排除问题。如果还没存成就关掉了那边的 KT，只要 {machine} 还有空间，最近的消息会放到那台机器的另一个文件夹里，下次打开这个对话时会找回来。",
    "chat.fileNote.notSaved":
      "这个对话没能保存：{error}。KT 会自动重试。如果还没存成就关掉了这个对话或 KT，只要还有空间，最近的消息会放到另一个文件夹里，下次打开这个对话时会找回来。",
    "chat.fileNote.newElsewhere":
      "这只生物之前的对话在另一台机器上，所以它在这里开了一段新对话，不知道之前说过什么。",
    "chat.fileNote.newConversation":
      "这只生物接不上之前的聊天记录，所以从头开始了，不知道之前说过什么。",
    "chat.fileNote.newWithText":
      "运行这只生物的程序没能把聊天记录复制到这里，所以另开了新的。之前说过的内容已用纯文本交给它，但不包括当时工具返回的结果。",
    "chat.fileNote.newWithTextCut":
      "运行这只生物的程序没能把聊天记录复制到这里，所以另开了新的。之前说过的内容已用纯文本交给它，但不包括当时工具返回的结果，开头部分也因为太长而略去了。",
    "chat.fileNote.pictureLeftOut":
      "{service} 拒绝了 {count} 张图片，所以生物跳过它们，继续做下去。",
    "chat.fileNote.pictureLeftOutBy":
      "{service} 拒绝了 {count} 张图片，所以子代理 {agent} 跳过它们，继续做下去。",
    "chat.fileNote.pictureLeftOutSide":
      "{service} 拒绝了 {count} 张图片，所以“顺便问一下”跳过它们，继续做下去。",
    "chat.fileNote.recordingLeftOut":
      "{service} 拒绝了 {count} 段录音或视频，所以生物跳过它们，继续做下去。",
    "chat.fileNote.recordingLeftOutBy":
      "{service} 拒绝了 {count} 段录音或视频，所以子代理 {agent} 跳过它们，继续做下去。",
    "chat.fileNote.recordingLeftOutSide":
      "{service} 拒绝了 {count} 段录音或视频，所以“顺便问一下”跳过它们，继续做下去。",
    "chat.fileNote.key.limited": "{service} 对密钥“{key}”限流，所以它先休息一下。",
    "chat.fileNote.key.limitedUntil": "{service} 对密钥“{key}”限流到 {time}。",
    "chat.fileNote.key.spent": "{service} 的密钥“{key}”额度已用完。",
    "chat.fileNote.key.spentUntil": "{service} 的密钥“{key}”额度已用完，{time} 恢复。",
    "chat.fileNote.key.wrong": "{service} 不接受密钥“{key}”。",
    "chat.fileNote.key.gone": "为 {service} 选择的密钥“{key}”已经不在了。",
    "chat.fileNote.key.now": "KT 改用密钥“{key}”继续。",
    "chat.fileNote.key.nowBy": "子代理 {agent} 改用密钥“{key}”继续。",
    "chat.fileNote.littleRoom":
      "{program} 只给 {model} {room} Token 的上下文。放不下的 KT 会省略，所以这只生物一次知道得比较少。这样可以给它更多：{setting}",
    "chat.fileNote.lessRoom":
      "{model} 最多可以有 {most} Token 的上下文，{program} 只给它 {room}。放不下的 KT 会省略，所以这只生物一次知道得比较少。这样可以给它更多：{setting}",
    "chat.fileNote.requestCut":
      "刚才的请求大约有 {size} Token，而 {program} 只给 {model} {room}。多出来的部分它不说一声就省略，所以模型没有读到全部。",
    "chat.fileNote.longMessage":
      "这条消息大约有 {size} Token，对 {model} 的 {room} Token 上下文来说一次太多了。生物会拿到开头、结尾，以及存有全文的文件位置，可以分段读。",
    "chat.fileNote.callsAsText":
      "{model} 在它运行的地方不接受工具调用，所以 KT 让它用文字写出调用。效果比不上能直接调用工具的模型。",
    "chat.fileNote.notInBranchWere":
      "这个分支里没有 {names}。那时它们在团队里，但原来的对话没记下它们是怎么配置的。",
    "chat.fileNote.notInBranchMaybe":
      "这个分支里没有 {names}。它们已经离开团队，原来的对话没记下是什么时候。",
    "chat.fileNote.notInBranchMachines":
      "这个分支里没有团队在 {machines} 上的部分，那些文件已经不在了。",
    "chat.fileNote.modelGone": "这只生物的模型 {model} 现在不能用。{error} 它先改用 {now}。",
    "chat.fileNote.noModelLeft": "这只生物的模型 {model} 现在不能用。{error} 请给它选另一个模型。",
    "chat.fileNote.folderGone":
      "工作目录 {folder} 不见了。恢复它或换一个之前，这只生物的文件操作和命令都会失败。",
    "chat.fileNote.mcpMissing": "这只生物现在没有 MCP 服务器“{server}”可用。",
    "chat.fileNote.keyMissingFile":
      "这只生物现在没有 {key} 可用，因为它运行所在的电脑上没有这个值：把它写进 {file}，再重新打开这个对话。",
    "chat.fileNote.keyMissingCommand":
      "这只生物现在没有 {key} 可用，因为它运行所在的电脑上没有这个值：在那边用“{command}”填入，再重新打开这个对话。",
    "chat.fileNote.keyMissingOptions":
      "这只生物现在没有 {key} 可用，因为它运行所在的电脑上没有这个值：在“{options}”的选项里再填一次。",
    "chat.fileNote.pluginFailed": "插件“{plugin}”在 {hook} 出错，所以没有起作用。",
    "chat.fileNote.guardFailed": "插件“{plugin}”出错，在它恢复正常或被关掉之前，调用都会被拒绝。",
    "chat.fileNote.callUnchecked":
      "插件“{plugin}”出错，所以这次 {tool} 调用没有经过它的检查就继续了。",
    "chat.fileNote.heldUp":
      "“{part}”在一分钟内让 KT 的其他工作等了 {seconds} 秒。它的作者可以改善：耗时的工作要放在 `await` 后面。",
    "chat.fileNote.outputFailed": "输出“{part}”出错，所以那里会少一些内容。",
    "chat.fileNote.factsMissing":
      "这个对话刚合并或拆分过，但 KT 没能把这些信息写进新的记录文件：{missing}。聊天记录一条没少。",
    "chat.fileNote.fact.origin": "来自哪些对话",
    "chat.fileNote.fact.settings": "怎么再次打开",
    "chat.fileNote.fact.owners": "属于谁",
    "chat.fileNote.fact.team": "团队里有谁",
    "chat.fileNote.fact.starter": "由谁开始",
    "chat.fileNote.fact.trust": "你允许过什么，所以 KT 可能会再问一次",
    "chat.fileNote.textRepeated": "插件“{part}”每次请求都再给模型同一段文字，所以一次比一次贵。",
    "chat.row.notCompacted": "没有压缩",
    "chat.fileNote.unreadable": "这个对话有一部分读不出来：",
    "chat.fileNote.entries": "{count} 条历史记录",
    "chat.fileNote.others": "{count} 条其他记录",
    "chat.fileNote.conversation": "保存的聊天记录，已从历史中重新拼回",
    "chat.fileNote.file": "未改动的文件：",
    "chat.row.cleared": "上下文已清除",
    "chat.row.stoppedByYou": "已由你停止",
    "chat.row.stoppedBy": "已由 {name} 停止",
    "chat.row.messagesCleared": "{count} 条消息",
    "chat.row.thinking": "思考",
    "chat.row.generatedImage": "生成的图片",
    "chat.row.subagentResult": "子代理结果 · {label}",
    "chat.row.toolResult": "工具结果 · {label}",
    "chat.row.stopped": "已停止",
    "chat.row.error": "错误",
    "chat.stopped.repeat_refused": "同一个调用被拒绝了 {count} 次（{tool}）",
    "chat.stopped.budget.model_calls":
      "模型调用已达上限 {count} 次（对话的“设置”→ 工具与插件 → budget）",
    "chat.stopped.budget.tool_calls":
      "工具调用已达上限 {count} 次（对话的“设置”→ 工具与插件 → budget）",
    "chat.stopped.budget.seconds":
      "运行时间已达上限 {count} 秒（对话的“设置”→ 工具与插件 → budget）",
    "chat.stopped.budget.money": "花费已达 {count} 的上限（对话的“设置”→ 工具与插件 → budget）",
    "chat.stopped.cost_reached_team":
      "花费已达 ${limit} 的上限：一共用了 ${used}，这只生物自己用了 ${own}，它创建的帮手用了 ${team}（{who}）",
    "chat.fileNote.limitAbove":
      "{name} 和它下面的生物共用的 ${limit} 花费上限已经用完。给 {name} 放宽之后，这只生物会接着做。",
    "chat.stopped.cost_reached": "花费已达 ${limit} 的上限：连子代理和 /btw 在内用了 ${used}",
    "chat.stopped.goOn": "再加 ${more} 继续",
    "chat.row.moreAllowed": "你提高了上限，生物会接着做下去。",
    "chat.fileNote.notCountedPrice": "KT 不知道 {model} 的价格，所以它的花费不计入上限。",
    "chat.fileNote.notCountedPriceBy":
      "有子代理或压缩用了 KT 不知道价格的模型，那部分花费不计入上限。",
    "chat.fileNote.givePrice": "你可以在 设置 → 模型 的“价格”里填写，之后就会算。",
    "chat.fileNote.notCountedSubscription": "{model} 由你的订阅支付，完全不计入花费上限。",
    "chat.fileNote.notCountedSubscriptionBy":
      "有子代理或压缩用了由你订阅支付的模型，那部分完全不计入花费上限。",
    "chat.stopped.max_turns": "生物已结束：已达 {count} 轮的上限",
    "chat.stopped.max_tokens": "生物已结束：已达 {limit} 个 Token 的上限",
    "chat.stopped.max_duration": "生物已结束：已达工作时间上限 {seconds} 秒",
    "chat.stopped.idle_timeout": "生物已结束：{seconds} 秒内没有任何事发生",
    "chat.stopped.keyword": "生物已结束：它说了“{keyword}”",
    "chat.stopped.max_iterations": "生物已结束：模型调用的额度用完了",
  },
  ja: {
    "chat.row.folderMoved": "作業フォルダーを {from} から {to} に変更しました",
    "chat.row.folderThere":
      "上のメッセージは {machine} の {from} で作られました。そこで変更したファイルは {to} にはありません。",
    "chat.row.folderNow": "作業フォルダーは {to} になりました",
    "chat.noModel.title": "使えるモデルがありません",
    "chat.noModel.text":
      "プロバイダーを追加してから、メッセージをもう一度送ってください。会話はそのまま残っています。",
    "chat.noModel.ask":
      "この KT の管理者にプロバイダーの追加を頼み、メッセージをもう一度送ってください。会話はそのまま残っています。",
    "chat.noModel.open": "プロバイダーを追加",
    "chat.noModel.package.title": "{machine} に {package} がありません",
    "chat.noModel.package.text":
      "このクリーチャーのモデルに必要です。インストールしてから、もう一度メッセージを送ってください。会話は残っています。",
    "chat.noModel.package.ask":
      "このクリーチャーのモデルに必要です。この KT の管理者にインストールを頼み、もう一度メッセージを送ってください。",
    "chat.noModel.package.install": "{machine} にインストール",
    "chat.noModel.package.running": "インストール中…",
    "chat.noModel.package.done": "インストールしました。もう一度メッセージを送ってください。",
    "chat.row.inboundFrom": "{name} から受信",
    "chat.row.inboundCount": "メッセージ {count} 件",
    "chat.row.you": "あなた",
    "chat.row.inboundDirect": "直接",
    "chat.row.sender.nothing": "（回答を書かずに終わりました）",
    "chat.row.sender.failed": "（最後まで終わりませんでした：{why}）",
    "chat.row.sender.stopped": "（停止されました：{why}）",
    "chat.row.sender.interrupted": "（中断されました）",
    "chat.row.ping": "· 通知のみ（内容なし）",
    "chat.row.triggered": "トリガーが起動しました",
    "chat.row.triggeredBy": "{name} により起動",
    "trigger.kind.timer": "タイマー",
    "trigger.kind.schedule": "スケジュール",
    "trigger.kind.happening": "スマホでの出来事",
    "trigger.kind.channel": "チャンネル",
    "trigger.kind.context": "コンテキストの変化",
    "chat.row.queued": "順番待ち",
    "chat.row.editHint": "Ctrl/Cmd+Enter で再実行 · Esc でキャンセル",
    "chat.row.saveRerun": "保存して再実行",
    "chat.row.saveRerunLabel": "保存して再実行",
    "chat.row.starting": "開始しています…",
    "chat.row.prevEdit": "前の編集",
    "chat.row.nextEdit": "次の編集",
    "chat.row.prevUserEdit": "前の編集",
    "chat.row.nextUserEdit": "次の編集",
    "chat.row.edit": "編集して再実行",
    "chat.row.editLabel": "メッセージを編集して再実行",
    "chat.row.prevRegen": "前の回答",
    "chat.row.nextRegen": "次の回答",
    "chat.row.regenerate": "再生成",
    "chat.row.regenerateLabel": "回答を再生成",
    "chat.row.apart": "ここから新しいセッションで続ける",
    "chat.row.apartDone": "その回答までのコピーです。元のセッションはそのままです。",
    "chat.row.apartFailed": "ここから続けられませんでした：{message}",
    "chat.row.compacting": "コンテキストを圧縮しています…",
    "chat.row.compactAway": "マシンの接続が切れたとき、コンテキストを圧縮中でした",
    "chat.row.compactSkipped": "圧縮をスキップしました",
    "chat.row.memoryKept": "メモリはそのまま保持",
    "chat.row.compactIdle": "離れている間、モデルのキャッシュが切れる前に",
    "chat.row.compactBy": "作成：{model}",
    "chat.row.compactInstead": "{failed} が失敗したため（{error}）、{model} が要約を作成しました",
    "chat.row.compactModelFailed": "{failed} が失敗しました（{error}）",
    "chat.compactSkip.nothing": "要約する内容がまだありません",
    "chat.compactSkip.plugin": "プラグインが止めました",
    "chat.compactSkip.failed": "要約を作成できず、何も変更されていません",
    "chat.compactSkip.changed": "その間に会話が変わりました",
    "chat.compactSkip.closing": "KT の終了中でした",
    "chat.compactSkip.cancelled": "キャンセルされました",
    "chat.compactSkip.error": "エラーが発生しました",
    "chat.row.compacted": "コンテキストを圧縮しました（{round} 回目）",
    "chat.row.youWrote": "あなたの発言",
    "chat.row.youWroteNote": "原文のまま、古い順です。",
    "chat.row.messagesCompacted": "{count} 件のメッセージを要約",
    "chat.fileNote.goesOnHere":
      "このセッションは {machine} で動いていましたが、これからはここで続きます。{machine} でその後に進んだ分は、再接続されたときに分岐として加わります。{machine} で続けるには、KT のアプリかページで開いてください。",
    "chat.fileNote.answering": "{machine} はこのメッセージに回答している途中で接続が切れました。",
    "chat.fileNote.answerWaits": "最後まで回答できていれば、再接続されたときに届きます。",
    "chat.fileNote.answerAgain": "ここで回答し直す",
    "chat.fileNote.away":
      "{machine} は接続が切れている間も続けていました（{time}）：メッセージ {count} 件。",
    "chat.fileNote.show": "表示する",
    "chat.fileNote.back": "戻る",
    "chat.fileNote.wentOn":
      "古いバージョンの KT が、このセッションの古いファイルで会話を続けました。その部分はセッション「{session}」になっています。",
    "chat.fileNote.damaged":
      "このセッションのファイルは破損していました。読み取れた内容はすべてここにあります。",
    "chat.fileNote.damagedWithOld":
      "このセッションのファイルは破損していました。読み取れた内容と、古いファイルの内容がここにあります。",
    "chat.fileNote.notSavedOn":
      "このセッションを {machine} に保存できませんでした：{error}。KT は自動で再試行します。{machine} 側で原因を取り除いてください。成功する前にそこの KT を終了した場合、{machine} に空きがあれば最新のメッセージは別のフォルダーに保存され、次にこのセッションを開いたときに元に戻ります。",
    "chat.fileNote.notSaved":
      "このセッションを保存できませんでした：{error}。KT は自動で再試行します。成功する前にこのセッションか KT を終了した場合、空き容量があれば最新のメッセージは別のフォルダーに保存され、次に KT でこのセッションを開いたときに元に戻ります。",
    "chat.fileNote.newElsewhere":
      "このクリーチャーのこれまでの会話は別のマシンにあるため、ここで新しい会話を始めました。以前の内容は知りません。",
    "chat.fileNote.newConversation":
      "このクリーチャーはこれまでの会話を続けられなかったため、新しい会話を始めました。以前の内容は知りません。",
    "chat.fileNote.newWithText":
      "このクリーチャーを動かしているプログラムは、ここまでの会話を複製できなかったため、新しい会話を始めました。以前の内容はテキストで渡してありますが、ツールが返した結果は含まれていません。",
    "chat.fileNote.newWithTextCut":
      "このクリーチャーを動かしているプログラムは、ここまでの会話を複製できなかったため、新しい会話を始めました。以前の内容はテキストで渡してありますが、ツールが返した結果と、長すぎた最初の部分は含まれていません。",
    "chat.fileNote.pictureLeftOut":
      "{service} が画像 {count} 枚を拒否したため、クリーチャーはその画像なしで続けます。",
    "chat.fileNote.pictureLeftOutBy":
      "{service} が画像 {count} 枚を拒否したため、サブエージェント {agent} はその画像なしで続けます。",
    "chat.fileNote.pictureLeftOutSide":
      "{service} が画像 {count} 枚を拒否したため、「ちなみに」の質問はそれなしで続けます。",
    "chat.fileNote.recordingLeftOut":
      "{service} が音声・動画 {count} 件を拒否したため、クリーチャーはそれなしで続けます。",
    "chat.fileNote.recordingLeftOutBy":
      "{service} が音声・動画 {count} 件を拒否したため、サブエージェント {agent} はそれなしで続けます。",
    "chat.fileNote.recordingLeftOutSide":
      "{service} が音声・動画 {count} 件を拒否したため、「ちなみに」の質問はそれなしで続けます。",
    "chat.fileNote.key.limited":
      "{service} がキー「{key}」を制限しているため、しばらく休ませます。",
    "chat.fileNote.key.limitedUntil": "{service} はキー「{key}」を {time} まで制限しています。",
    "chat.fileNote.key.spent": "{service} のキー「{key}」は残高がありません。",
    "chat.fileNote.key.spentUntil": "{service} のキー「{key}」は {time} まで残高がありません。",
    "chat.fileNote.key.wrong": "{service} がキー「{key}」を受け付けません。",
    "chat.fileNote.key.gone": "{service} 用に選んだキー「{key}」はもうありません。",
    "chat.fileNote.key.now": "KT はキー「{key}」で続けます。",
    "chat.fileNote.key.nowBy": "サブエージェント {agent} はキー「{key}」で続けます。",
    "chat.fileNote.littleRoom":
      "{program} は {model} に {room} トークンのコンテキストしか与えていません。入りきらないものは KT が省くため、このクリーチャーが一度に把握できることは少なくなります。増やす設定：{setting}",
    "chat.fileNote.lessRoom":
      "{model} は {most} トークンのコンテキストを持てますが、{program} は {room} しか与えていません。入りきらないものは KT が省くため、このクリーチャーが一度に把握できることは少なくなります。増やす設定：{setting}",
    "chat.fileNote.requestCut":
      "今回のリクエストは約 {size} トークンですが、{program} が {model} に与えるのは {room} だけです。残りは何も言わずに省かれるため、モデルはすべてを読んでいません。",
    "chat.fileNote.longMessage":
      "このメッセージは約 {size} トークンあり、{model} の {room} トークンのコンテキストには一度に多すぎます。クリーチャーには冒頭と末尾、そして全文を収めたファイルの場所が渡され、分けて読めます。",
    "chat.fileNote.callsAsText":
      "{model} は今の実行環境ではツール呼び出しを受け付けないため、KT は呼び出しをテキストで書かせます。ツールに対応したモデルほどうまくは動きません。",
    "chat.fileNote.notInBranchWere":
      "この分岐に {names} はいません。その時点ではチームにいましたが、元のセッションに設定が残っていません。",
    "chat.fileNote.notInBranchMaybe":
      "この分岐に {names} はいません。チームを離れていますが、いつ離れたかは元のセッションに残っていません。",
    "chat.fileNote.notInBranchMachines":
      "この分岐には、チームが {machines} に持っていた部分がありません。そのファイルはもうありません。",
    "chat.fileNote.modelGone":
      "このクリーチャーのモデル {model} は使えません。{error} 代わりに {now} で続けます。",
    "chat.fileNote.noModelLeft":
      "このクリーチャーのモデル {model} は使えません。{error} 別のモデルを選んでください。",
    "chat.fileNote.folderGone":
      "作業フォルダー {folder} がありません。フォルダーが元に戻るか、別のフォルダーを選ぶまで、このクリーチャーのファイル操作やコマンドは失敗します。",
    "chat.fileNote.mcpMissing": "このクリーチャーは MCP サーバー「{server}」なしで動いています。",
    "chat.fileNote.keyMissingFile":
      "このクリーチャーは {key} なしで動いています。動いているコンピューターにその値がありません。{file} に書いてから、セッションを開き直してください。",
    "chat.fileNote.keyMissingCommand":
      "このクリーチャーは {key} なしで動いています。動いているコンピューターにその値がありません。そこで「{command}」で入力してから、セッションを開き直してください。",
    "chat.fileNote.keyMissingOptions":
      "このクリーチャーは {key} なしで動いています。動いているコンピューターにその値がありません。「{options}」のオプションでもう一度入力してください。",
    "chat.fileNote.pluginFailed":
      "プラグイン「{plugin}」は {hook} で失敗し、そこでは何もしませんでした。",
    "chat.fileNote.guardFailed":
      "プラグイン「{plugin}」が失敗したため、直るかオフにするまで呼び出しは拒否されます。",
    "chat.fileNote.callUnchecked":
      "プラグイン「{plugin}」が失敗したため、この {tool} の呼び出しはそのチェックを受けずに進みました。",
    "chat.fileNote.heldUp":
      "「{part}」が 1 分間に {seconds} 秒、KT のほかの処理をすべて待たせました。作者が直せます：時間のかかる処理は `await` で待つようにします。",
    "chat.fileNote.outputFailed": "出力「{part}」が失敗したため、そこには一部が届いていません。",
    "chat.fileNote.factsMissing":
      "このセッションは結合または分割されましたが、KT は次の内容を新しいファイルに書き込めませんでした：{missing}。会話はすべて残っています。",
    "chat.fileNote.fact.origin": "元になったセッション",
    "chat.fileNote.fact.settings": "開き直すときの設定",
    "chat.fileNote.fact.owners": "誰のものか",
    "chat.fileNote.fact.team": "チームのメンバー",
    "chat.fileNote.fact.starter": "誰が始めたか",
    "chat.fileNote.fact.trust": "許可した内容（KT がもう一度尋ねることがあります）",
    "chat.fileNote.textRepeated":
      "プラグイン「{part}」はリクエストのたびに同じ文章をモデルにもう一度渡すため、費用が毎回増えます。",
    "chat.row.notCompacted": "圧縮できませんでした",
    "chat.fileNote.unreadable": "このセッションの一部を読み取れませんでした：",
    "chat.fileNote.entries": "履歴 {count} 件",
    "chat.fileNote.others": "その他の記録 {count} 件",
    "chat.fileNote.conversation": "保存された会話（履歴から組み立て直しました）",
    "chat.fileNote.file": "元のままのファイル：",
    "chat.row.cleared": "コンテキストを消去しました",
    "chat.row.stoppedByYou": "あなたが停止しました",
    "chat.row.stoppedBy": "{name} が停止しました",
    "chat.row.messagesCleared": "{count} 件のメッセージ",
    "chat.row.thinking": "思考",
    "chat.row.generatedImage": "生成された画像",
    "chat.row.subagentResult": "サブエージェントの結果 · {label}",
    "chat.row.toolResult": "ツールの結果 · {label}",
    "chat.row.stopped": "停止しました",
    "chat.row.error": "エラー",
    "chat.stopped.repeat_refused": "同じ呼び出しが {count} 回拒否されました（{tool}）",
    "chat.stopped.budget.model_calls":
      "モデル呼び出しが上限の {count} 回に達しました（セッションの「設定」→ ツールとプラグイン → budget）",
    "chat.stopped.budget.tool_calls":
      "ツール呼び出しが上限の {count} 回に達しました（セッションの「設定」→ ツールとプラグイン → budget）",
    "chat.stopped.budget.seconds":
      "実行時間が上限の {count} 秒に達しました（セッションの「設定」→ ツールとプラグイン → budget）",
    "chat.stopped.budget.money":
      "金額の上限 {count} に達しました（セッションの「設定」→ ツールとプラグイン → budget）",
    "chat.stopped.cost_reached_team":
      "金額の上限 ${limit} に達しました：${used} を使いました。このクリーチャーが ${own}、生み出したクリーチャーが ${team}（{who}）",
    "chat.fileNote.limitAbove":
      "{name} とその下のクリーチャーが共有する金額の上限 ${limit} に達しました。{name} にもっと使うことを許すと、このクリーチャーは続けます。",
    "chat.stopped.cost_reached":
      "金額の上限 ${limit} に達しました：サブエージェントと /btw を含めて ${used} を使いました",
    "chat.stopped.goOn": "${more} 増やして続行",
    "chat.row.moreAllowed": "上限を増やしました。クリーチャーは続きから作業します。",
    "chat.fileNote.notCountedPrice":
      "KT は {model} の価格を知らないため、その費用は金額の上限に数えません。",
    "chat.fileNote.notCountedPriceBy":
      "サブエージェントか圧縮が、KT が価格を知らないモデルを使いました。その費用は金額の上限に数えません。",
    "chat.fileNote.givePrice": "設定 → モデル の「価格」で入れられます。それからは数えます。",
    "chat.fileNote.notCountedSubscription":
      "{model} の費用はサブスクリプションに含まれるため、金額の上限にはまったく数えません。",
    "chat.fileNote.notCountedSubscriptionBy":
      "サブエージェントか圧縮が、サブスクリプションに含まれるモデルを使いました。その分は金額の上限に数えません。",
    "chat.stopped.max_turns": "クリーチャーは終了しました：{count} ターンの上限に達しました",
    "chat.stopped.max_tokens": "クリーチャーは終了しました：{limit} トークンの上限に達しました",
    "chat.stopped.max_duration":
      "クリーチャーは終了しました：作業時間の上限 {seconds} 秒に達しました",
    "chat.stopped.idle_timeout": "クリーチャーは終了しました：{seconds} 秒間何も起きませんでした",
    "chat.stopped.keyword": "クリーチャーは終了しました：「{keyword}」と言いました",
    "chat.stopped.max_iterations":
      "クリーチャーは終了しました：モデル呼び出しの予算を使い切りました",
  },
  ko: {
    "chat.row.folderMoved": "작업 폴더를 {from}에서 {to}(으)로 바꿨습니다",
    "chat.row.folderThere":
      "위의 메시지는 {machine}의 {from}에서 만들어졌습니다. 거기서 바꾼 파일은 {to}에 없습니다.",
    "chat.row.folderNow": "이제 작업 폴더는 {to}입니다",
    "chat.noModel.title": "쓸 수 있는 모델이 없습니다",
    "chat.noModel.text": "제공자를 추가한 뒤 메시지를 다시 보내세요. 대화는 그대로 남아 있습니다.",
    "chat.noModel.ask":
      "이 KT를 관리하는 사람에게 제공자 추가를 부탁한 뒤 메시지를 다시 보내세요. 대화는 그대로 남아 있습니다.",
    "chat.noModel.open": "제공자 추가",
    "chat.noModel.package.title": "{machine}에 {package}이(가) 없습니다",
    "chat.noModel.package.text":
      "이 크리처의 모델에 필요합니다. 설치한 뒤 메시지를 다시 보내세요. 대화는 그대로 남아 있습니다.",
    "chat.noModel.package.ask":
      "이 크리처의 모델에 필요합니다. 이 KT의 관리자에게 설치를 부탁한 뒤 메시지를 다시 보내세요.",
    "chat.noModel.package.install": "{machine}에 설치",
    "chat.noModel.package.running": "설치 중…",
    "chat.noModel.package.done": "설치했습니다. 메시지를 다시 보내세요.",
    "chat.row.inboundFrom": "{name}에게서 받음",
    "chat.row.inboundCount": "메시지 {count}개",
    "chat.row.you": "나",
    "chat.row.inboundDirect": "직접",
    "chat.row.sender.nothing": "(답을 쓰지 않고 끝남)",
    "chat.row.sender.failed": "(끝내지 못함: {why})",
    "chat.row.sender.stopped": "(중지됨: {why})",
    "chat.row.sender.interrupted": "(중단됨)",
    "chat.row.ping": "· 알림만(내용 없음)",
    "chat.row.triggered": "트리거가 실행되었습니다",
    "chat.row.triggeredBy": "{name}(으)로 시작됨",
    "trigger.kind.timer": "타이머",
    "trigger.kind.schedule": "예약",
    "trigger.kind.happening": "휴대폰에서 생긴 일",
    "trigger.kind.channel": "채널",
    "trigger.kind.context": "컨텍스트 변경",
    "chat.row.queued": "대기 중",
    "chat.row.editHint": "Ctrl/Cmd+Enter로 다시 실행 · Esc로 취소",
    "chat.row.saveRerun": "저장하고 다시 실행",
    "chat.row.saveRerunLabel": "저장하고 다시 실행",
    "chat.row.starting": "시작하는 중…",
    "chat.row.prevEdit": "이전 편집",
    "chat.row.nextEdit": "다음 편집",
    "chat.row.prevUserEdit": "이전 편집",
    "chat.row.nextUserEdit": "다음 편집",
    "chat.row.edit": "편집하고 다시 실행",
    "chat.row.editLabel": "메시지를 편집하고 다시 실행",
    "chat.row.prevRegen": "이전 답변",
    "chat.row.nextRegen": "다음 답변",
    "chat.row.regenerate": "다시 생성",
    "chat.row.regenerateLabel": "답변 다시 생성",
    "chat.row.apart": "여기서부터 새 세션에서 이어가기",
    "chat.row.apartDone": "그 답변까지의 사본입니다. 원래 세션은 그대로입니다.",
    "chat.row.apartFailed": "여기서부터 이어갈 수 없습니다: {message}",
    "chat.row.compacting": "컨텍스트를 압축하는 중…",
    "chat.row.compactAway": "컴퓨터 연결이 끊겼을 때 컨텍스트를 압축하는 중이었습니다",
    "chat.row.compactSkipped": "압축을 건너뜀",
    "chat.row.memoryKept": "메모리는 그대로 유지",
    "chat.row.compactIdle": "자리를 비운 동안, 모델의 캐시가 만료되기 전에",
    "chat.row.compactBy": "작성: {model}",
    "chat.row.compactInstead": "{failed} 실패({error}), {model}이(가) 요약을 작성함",
    "chat.row.compactModelFailed": "{failed} 실패({error})",
    "chat.compactSkip.nothing": "아직 요약할 내용이 없음",
    "chat.compactSkip.plugin": "플러그인이 중지함",
    "chat.compactSkip.failed": "요약을 작성하지 못했으며 바뀐 내용은 없음",
    "chat.compactSkip.changed": "그사이 대화가 바뀜",
    "chat.compactSkip.closing": "KT가 종료되는 중이었음",
    "chat.compactSkip.cancelled": "취소됨",
    "chat.compactSkip.error": "오류 발생",
    "chat.row.compacted": "컨텍스트 압축됨({round}회차)",
    "chat.row.youWrote": "내가 쓴 말",
    "chat.row.youWroteNote": "쓴 그대로, 오래된 것부터입니다.",
    "chat.row.messagesCompacted": "메시지 {count}개 요약됨",
    "chat.fileNote.goesOnHere":
      "이 세션은 {machine}에 있었고 이제 여기서 이어집니다. {machine}에서 더 진행된 내용은 다시 연결되면 분기로 들어옵니다. {machine}에서 이어 가려면 KT 앱이나 페이지에서 여세요.",
    "chat.fileNote.answering": "{machine}이(가) 이 메시지에 답하는 중에 연결이 끊어졌습니다.",
    "chat.fileNote.answerWaits": "답을 끝까지 마치면, 다시 연결될 때 그 답이 옵니다.",
    "chat.fileNote.answerAgain": "여기서 다시 답하기",
    "chat.fileNote.away":
      "{machine}의 연결이 끊긴 동안 그쪽에서 혼자 이어 갔습니다({time}): 메시지 {count}개.",
    "chat.fileNote.show": "보기",
    "chat.fileNote.back": "돌아가기",
    "chat.fileNote.wentOn":
      "이전 버전의 KT가 이 세션의 이전 파일에서 대화를 이어 갔습니다. 그 부분은 이제 세션 ‘{session}’입니다.",
    "chat.fileNote.damaged":
      "이 세션의 파일이 손상되었습니다. 읽을 수 있는 내용은 모두 여기에 있습니다.",
    "chat.fileNote.damagedWithOld":
      "이 세션의 파일이 손상되었습니다. 읽을 수 있는 내용과 이전 파일의 내용이 여기에 있습니다.",
    "chat.fileNote.notSavedOn":
      "이 세션을 {machine}에 저장할 수 없습니다: {error}. KT가 자동으로 다시 시도합니다. {machine}에서 원인을 해결하세요. 성공하기 전에 그곳의 KT를 닫으면 {machine}에 공간이 있는 한 최근 대화를 그곳의 다른 폴더에 두었다가 이 세션을 다시 열 때 되돌립니다.",
    "chat.fileNote.notSaved":
      "이 세션을 저장할 수 없습니다: {error}. KT가 자동으로 다시 시도합니다. 성공하기 전에 이 세션이나 KT를 닫으면 공간이 있는 한 최근 대화를 다른 폴더에 두었다가 이 세션을 다시 열 때 되돌립니다.",
    "chat.fileNote.newElsewhere":
      "이 크리처의 이전 대화는 다른 컴퓨터에 있어 여기서 새 대화를 시작했습니다. 전에 나눈 이야기는 모릅니다.",
    "chat.fileNote.newConversation":
      "이 크리처는 이전 대화를 이어 갈 수 없어 새 대화를 시작했습니다. 전에 나눈 이야기는 모릅니다.",
    "chat.fileNote.newWithText":
      "이 크리처를 실행하는 프로그램이 여기까지의 대화를 복사하지 못해 새 대화를 시작했습니다. 전에 나눈 이야기는 텍스트로 전달했지만, 도구가 돌려준 결과는 들어 있지 않습니다.",
    "chat.fileNote.newWithTextCut":
      "이 크리처를 실행하는 프로그램이 여기까지의 대화를 복사하지 못해 새 대화를 시작했습니다. 전에 나눈 이야기는 텍스트로 전달했지만, 도구가 돌려준 결과와 너무 길었던 앞부분은 들어 있지 않습니다.",
    "chat.fileNote.pictureLeftOut":
      "{service}에서 이미지 {count}장을 거부해 크리처가 이미지 없이 계속합니다.",
    "chat.fileNote.pictureLeftOutBy":
      "{service}에서 이미지 {count}장을 거부해 하위 에이전트 {agent}이(가) 이미지 없이 계속합니다.",
    "chat.fileNote.pictureLeftOutSide":
      "{service}에서 이미지 {count}장을 거부해 곁가지 질문이 이미지 없이 계속됩니다.",
    "chat.fileNote.recordingLeftOut":
      "{service}에서 음성·동영상 {count}개를 거부해 크리처가 그것 없이 계속합니다.",
    "chat.fileNote.recordingLeftOutBy":
      "{service}에서 음성·동영상 {count}개를 거부해 하위 에이전트 {agent}이(가) 그것 없이 계속합니다.",
    "chat.fileNote.recordingLeftOutSide":
      "{service}에서 음성·동영상 {count}개를 거부해 곁가지 질문이 그것 없이 계속합니다.",
    "chat.fileNote.key.limited": "{service}에서 키 ‘{key}’을(를) 제한하여 잠시 쉽니다.",
    "chat.fileNote.key.limitedUntil": "{service}에서 키 ‘{key}’을(를) {time}까지 제한합니다.",
    "chat.fileNote.key.spent": "{service}의 키 ‘{key}’은(는) 잔액이 없습니다.",
    "chat.fileNote.key.spentUntil": "{service}의 키 ‘{key}’은(는) {time}까지 잔액이 없습니다.",
    "chat.fileNote.key.wrong": "{service}에서 키 ‘{key}’을(를) 받아들이지 않습니다.",
    "chat.fileNote.key.gone": "{service}용으로 고른 키 ‘{key}’이(가) 더 이상 없습니다.",
    "chat.fileNote.key.now": "KT는 키 ‘{key}’(으)로 계속합니다.",
    "chat.fileNote.key.nowBy": "하위 에이전트 {agent}이(가) 키 ‘{key}’(으)로 계속합니다.",
    "chat.fileNote.littleRoom":
      "{program}이(가) {model}에 주는 컨텍스트는 {room} 토큰뿐입니다. 들어가지 않는 내용은 KT가 빼므로 크리처가 한 번에 파악할 수 있는 내용이 줄어듭니다. 늘리는 설정: {setting}",
    "chat.fileNote.lessRoom":
      "{model}은(는) 컨텍스트를 {most} 토큰까지 쓸 수 있지만 {program}이(가) 주는 것은 {room} 토큰뿐입니다. 들어가지 않는 내용은 KT가 빼므로 크리처가 한 번에 파악할 수 있는 내용이 줄어듭니다. 늘리는 설정: {setting}",
    "chat.fileNote.requestCut":
      "방금 보낸 요청은 약 {size} 토큰인데 {program}이(가) {model}에 주는 것은 {room}뿐입니다. 나머지는 아무 말 없이 빠지므로 모델이 전부 읽지는 못했습니다.",
    "chat.fileNote.longMessage":
      "이 메시지는 약 {size} 토큰으로, {model}의 컨텍스트 {room} 토큰에는 한 번에 너무 많습니다. 크리처는 앞부분과 끝부분, 그리고 전체가 담긴 파일의 위치를 받아 나누어 읽을 수 있습니다.",
    "chat.fileNote.callsAsText":
      "{model}은(는) 지금 실행되는 곳에서 도구 호출을 지원하지 않아, KT가 호출을 텍스트로 쓰게 합니다. 도구 호출을 지원하는 모델만큼 잘 작동하지는 않습니다.",
    "chat.fileNote.notInBranchWere":
      "이 분기에 없음: {names}. 그때는 팀에 있었지만 원래 세션에 설정이 남아 있지 않습니다.",
    "chat.fileNote.notInBranchMaybe":
      "이 분기에 없음: {names}. 팀을 떠났지만 언제 떠났는지 원래 세션에 남아 있지 않습니다.",
    "chat.fileNote.notInBranchMachines":
      "이 분기에는 팀이 {machines}에 두었던 부분이 없습니다. 그 파일은 이제 없습니다.",
    "chat.fileNote.modelGone":
      "이 크리처의 모델 {model}을(를) 쓸 수 없습니다. {error} 대신 {now}(으)로 계속합니다.",
    "chat.fileNote.noModelLeft":
      "이 크리처의 모델 {model}을(를) 쓸 수 없습니다. {error} 다른 모델을 골라 주세요.",
    "chat.fileNote.folderGone":
      "작업 폴더 {folder}이(가) 없습니다. 폴더가 다시 생기거나 다른 폴더를 고를 때까지 이 크리처의 파일 작업과 명령은 실패합니다.",
    "chat.fileNote.mcpMissing": "이 크리처는 MCP 서버 ‘{server}’ 없이 작동합니다.",
    "chat.fileNote.keyMissingFile":
      "이 크리처는 {key} 없이 작동합니다. 실행 중인 컴퓨터에 그 값이 없습니다. {file}에 적은 뒤 세션을 다시 여세요.",
    "chat.fileNote.keyMissingCommand":
      "이 크리처는 {key} 없이 작동합니다. 실행 중인 컴퓨터에 그 값이 없습니다. 그 컴퓨터에서 ‘{command}’로 입력한 뒤 세션을 다시 여세요.",
    "chat.fileNote.keyMissingOptions":
      "이 크리처는 {key} 없이 작동합니다. 실행 중인 컴퓨터에 그 값이 없습니다. ‘{options}’의 옵션에서 다시 입력하세요.",
    "chat.fileNote.pluginFailed":
      "플러그인 ‘{plugin}’이(가) {hook}에서 실패해 그곳에서 아무 일도 하지 않았습니다.",
    "chat.fileNote.guardFailed":
      "플러그인 ‘{plugin}’이(가) 실패해 다시 작동하거나 꺼질 때까지 호출이 거부됩니다.",
    "chat.fileNote.callUnchecked":
      "플러그인 ‘{plugin}’이(가) 실패해 이번 {tool} 호출은 그 검사 없이 진행되었습니다.",
    "chat.fileNote.heldUp":
      "‘{part}’이(가) 1분 동안 {seconds}초나 KT의 다른 작업을 모두 기다리게 했습니다. 만든 사람이 고칠 수 있습니다: 오래 걸리는 일은 `await`로 기다려야 합니다.",
    "chat.fileNote.outputFailed": "출력 ‘{part}’이(가) 실패해 그곳에는 일부가 빠져 있습니다.",
    "chat.fileNote.factsMissing":
      "이 세션은 합쳐지거나 나뉘었지만 KT가 새 파일에 다음 내용을 쓰지 못했습니다: {missing}. 대화는 모두 그대로 있습니다.",
    "chat.fileNote.fact.origin": "어느 세션에서 나왔는지",
    "chat.fileNote.fact.settings": "다시 여는 방법",
    "chat.fileNote.fact.owners": "누구의 것인지",
    "chat.fileNote.fact.team": "팀에 누가 있는지",
    "chat.fileNote.fact.starter": "누가 시작했는지",
    "chat.fileNote.fact.trust": "허용한 내용(그래서 KT가 다시 물을 수 있음)",
    "chat.fileNote.textRepeated":
      "플러그인 ‘{part}’이(가) 요청마다 같은 글을 모델에 다시 주어 비용이 매번 늘어납니다.",
    "chat.row.notCompacted": "압축하지 못함",
    "chat.fileNote.unreadable": "이 세션의 일부를 읽을 수 없습니다:",
    "chat.fileNote.entries": "기록 {count}개",
    "chat.fileNote.others": "기타 기록 {count}개",
    "chat.fileNote.conversation": "저장된 대화 (기록에서 다시 구성함)",
    "chat.fileNote.file": "그대로 둔 파일:",
    "chat.row.cleared": "컨텍스트 지워짐",
    "chat.row.stoppedByYou": "직접 중지했습니다",
    "chat.row.stoppedBy": "{name}님이 중지했습니다",
    "chat.row.messagesCleared": "메시지 {count}개",
    "chat.row.thinking": "생각",
    "chat.row.generatedImage": "생성된 이미지",
    "chat.row.subagentResult": "하위 에이전트 결과 · {label}",
    "chat.row.toolResult": "도구 결과 · {label}",
    "chat.row.stopped": "중지됨",
    "chat.row.error": "오류",
    "chat.stopped.repeat_refused": "같은 호출이 {count}번 거부되었습니다({tool})",
    "chat.stopped.budget.model_calls":
      "모델 호출 한도({count}회)에 도달했습니다 (세션의 설정 → 도구 및 플러그인 → budget)",
    "chat.stopped.budget.tool_calls":
      "도구 호출 한도({count}회)에 도달했습니다 (세션의 설정 → 도구 및 플러그인 → budget)",
    "chat.stopped.budget.seconds":
      "실행 시간 한도({count}초)에 도달했습니다 (세션의 설정 → 도구 및 플러그인 → budget)",
    "chat.stopped.budget.money":
      "금액 한도 {count}에 도달했습니다 (세션의 설정 → 도구 및 플러그인 → budget)",
    "chat.stopped.cost_reached_team":
      "금액 한도 ${limit}에 도달했습니다: ${used} 사용, 이 크리처가 ${own}, 생성한 크리처가 ${team}({who})",
    "chat.fileNote.limitAbove":
      "{name}와(과) 그 아래 크리처가 함께 쓰는 금액 한도 ${limit}에 도달했습니다. {name}에게 더 허용하면 이 크리처도 계속합니다.",
    "chat.stopped.cost_reached":
      "금액 한도 ${limit}에 도달했습니다: 하위 에이전트와 /btw를 포함해 ${used}를 사용했습니다",
    "chat.stopped.goOn": "${more} 더 쓰고 계속",
    "chat.row.moreAllowed": "한도를 늘렸습니다. 크리처가 이어서 진행합니다.",
    "chat.fileNote.notCountedPrice":
      "KT는 {model}의 가격을 몰라서, 그 비용은 금액 한도에 포함되지 않습니다.",
    "chat.fileNote.notCountedPriceBy":
      "하위 에이전트나 압축이 KT가 가격을 모르는 모델을 사용했습니다. 그 비용은 금액 한도에 포함되지 않습니다.",
    "chat.fileNote.givePrice": "설정 → 모델의 ‘가격’에서 적을 수 있으며, 그때부터 포함됩니다.",
    "chat.fileNote.notCountedSubscription":
      "{model}은(는) 구독으로 지불되므로 금액 한도에 전혀 포함되지 않습니다.",
    "chat.fileNote.notCountedSubscriptionBy":
      "하위 에이전트나 압축이 구독으로 지불되는 모델을 사용했습니다. 그 사용량은 금액 한도에 포함되지 않습니다.",
    "chat.stopped.max_turns": "크리처가 종료되었습니다: 턴 한도({count})에 도달했습니다",
    "chat.stopped.max_tokens": "크리처가 종료되었습니다: 토큰 한도({limit})에 도달했습니다",
    "chat.stopped.max_duration":
      "크리처가 종료되었습니다: 작업 시간 한도({seconds}초)에 도달했습니다",
    "chat.stopped.idle_timeout": "크리처가 종료되었습니다: {seconds}초 동안 아무 일도 없었습니다",
    "chat.stopped.keyword": "크리처가 종료되었습니다: “{keyword}”라고 말했습니다",
    "chat.stopped.max_iterations": "크리처가 종료되었습니다: 모델 호출 한도를 다 썼습니다",
  },
  de: {
    "chat.row.folderMoved": "Der Arbeitsordner wurde von {from} zu {to} geändert",
    "chat.row.folderThere":
      "Die Nachrichten darüber entstanden auf {machine}, in {from}. Die dort geänderten Dateien liegen nicht in {to}.",
    "chat.row.folderNow": "Der Arbeitsordner ist jetzt {to}",
    "chat.noModel.title": "Noch gibt es kein Modell",
    "chat.noModel.text":
      "Füge einen Anbieter hinzu und schick die Nachricht noch einmal. Das Gespräch bleibt erhalten.",
    "chat.noModel.ask":
      "Bitte die Person, die dieses KT betreibt, einen Anbieter hinzuzufügen, und schick die Nachricht noch einmal. Das Gespräch bleibt erhalten.",
    "chat.noModel.open": "Anbieter hinzufügen",
    "chat.noModel.package.title": "{machine} fehlt {package}",
    "chat.noModel.package.text":
      "Das Modell dieser Kreatur braucht es. Installiere es und sende die Nachricht noch einmal. Das Gespräch bleibt erhalten.",
    "chat.noModel.package.ask":
      "Das Modell dieser Kreatur braucht es. Bitte die Person, die dieses KT betreibt, es dort zu installieren, und sende die Nachricht noch einmal.",
    "chat.noModel.package.install": "Auf {machine} installieren",
    "chat.noModel.package.running": "Wird installiert…",
    "chat.noModel.package.done": "Installiert. Sende die Nachricht noch einmal.",
    "chat.row.inboundFrom": "Eingang von {name}",
    "chat.row.inboundCount": ({ count }) => `${count} ${count === 1 ? "Nachricht" : "Nachrichten"}`,
    "chat.row.you": "Du",
    "chat.row.inboundDirect": "direkt",
    "chat.row.sender.nothing": "(fertig, ohne geschriebene Antwort)",
    "chat.row.sender.failed": "(nicht fertig geworden: {why})",
    "chat.row.sender.stopped": "(angehalten: {why})",
    "chat.row.sender.interrupted": "(unterbrochen)",
    "chat.row.ping": "· nur Signal (ohne Inhalt)",
    "chat.row.triggered": "Ein Trigger wurde ausgelöst",
    "chat.row.triggeredBy": "Ausgelöst von {name}",
    "trigger.kind.timer": "Timer",
    "trigger.kind.schedule": "Zeitplan",
    "trigger.kind.happening": "deinem Handy",
    "trigger.kind.channel": "Kanal",
    "trigger.kind.context": "Kontextänderung",
    "chat.row.queued": "Wartet",
    "chat.row.editHint": "Strg/Cmd+Enter: neu ausführen · Esc: abbrechen",
    "chat.row.saveRerun": "Speichern & neu ausführen",
    "chat.row.saveRerunLabel": "Speichern und neu ausführen",
    "chat.row.starting": "Startet…",
    "chat.row.prevEdit": "Vorherige Bearbeitung",
    "chat.row.nextEdit": "Nächste Bearbeitung",
    "chat.row.prevUserEdit": "Vorherige Bearbeitung",
    "chat.row.nextUserEdit": "Nächste Bearbeitung",
    "chat.row.edit": "Bearbeiten & neu ausführen",
    "chat.row.editLabel": "Nachricht bearbeiten und neu ausführen",
    "chat.row.prevRegen": "Vorherige Antwort",
    "chat.row.nextRegen": "Nächste Antwort",
    "chat.row.regenerate": "Neu erzeugen",
    "chat.row.regenerateLabel": "Antwort neu erzeugen",
    "chat.row.apart": "Ab hier in einer neuen Sitzung weitermachen",
    "chat.row.apartDone":
      "Das ist eine Kopie bis zu dieser Antwort; die erste Sitzung bleibt, wie sie ist.",
    "chat.row.apartFailed": "Weitermachen ab hier fehlgeschlagen: {message}",
    "chat.row.compacting": "Kontext wird verdichtet…",
    "chat.row.compactAway":
      "Der Kontext wurde gerade verdichtet, als die Verbindung zur Maschine abbrach",
    "chat.row.compactSkipped": "Verdichtung übersprungen",
    "chat.row.memoryKept": "Gedächtnis wörtlich erhalten",
    "chat.row.compactIdle": "während du weg warst, bevor der Cache des Modells ablief",
    "chat.row.compactBy": "von {model}",
    "chat.row.compactInstead":
      "{failed} ist fehlgeschlagen ({error}); {model} hat die Zusammenfassung geschrieben",
    "chat.row.compactModelFailed": "{failed} ist fehlgeschlagen ({error})",
    "chat.compactSkip.nothing": "noch nichts zum Zusammenfassen",
    "chat.compactSkip.plugin": "von einem Plugin verhindert",
    "chat.compactSkip.failed":
      "die Zusammenfassung konnte nicht geschrieben werden; nichts wurde geändert",
    "chat.compactSkip.changed": "das Gespräch hat sich inzwischen geändert",
    "chat.compactSkip.closing": "KT wurde gerade beendet",
    "chat.compactSkip.cancelled": "abgebrochen",
    "chat.compactSkip.error": "ein Fehler ist aufgetreten",
    "chat.row.compacted": "Kontext verdichtet (Nr. {round})",
    "chat.row.youWrote": "Was du geschrieben hast",
    "chat.row.youWroteNote": "Wortwörtlich, das Älteste zuerst.",
    "chat.row.messagesCompacted": ({ count }) =>
      `${count} ${count === 1 ? "Nachricht" : "Nachrichten"} zusammengefasst`,
    "chat.fileNote.goesOnHere":
      "Diese Sitzung lief auf {machine} und geht jetzt hier weiter. Was auf {machine} noch geschieht, kommt als Zweig dazu, sobald die Maschine wieder verbunden ist. Um dort weiterzuarbeiten, öffne die Sitzung auf {machine} in der App oder auf der Seite von KT.",
    "chat.fileNote.answering": "{machine} war dabei zu antworten, als die Verbindung abbrach.",
    "chat.fileNote.answerWaits": "Wird sie fertig, kommt die Antwort, sobald sie wieder da ist.",
    "chat.fileNote.answerAgain": "Hier neu antworten",
    "chat.fileNote.away": ({ machine, time, count }) =>
      `${machine} hat allein weitergemacht (${time}): ${count} ${count === 1 ? "Nachricht" : "Nachrichten"}.`,
    "chat.fileNote.show": "Anzeigen",
    "chat.fileNote.back": "Zurück",
    "chat.fileNote.wentOn":
      "Eine ältere Version von KT hat in der alten Datei dieser Sitzung weitergeschrieben. Dieser Teil ist jetzt die Sitzung „{session}“.",
    "chat.fileNote.damaged":
      "Die Datei dieser Sitzung war beschädigt. Alles, was noch lesbar war, ist hier.",
    "chat.fileNote.damagedWithOld":
      "Die Datei dieser Sitzung war beschädigt. Was noch lesbar war und was die ältere Datei enthält, ist hier.",
    "chat.fileNote.notSavedOn":
      "Diese Sitzung konnte auf {machine} nicht gespeichert werden: {error}. KT versucht es von selbst weiter; behebe die Ursache auf {machine}. Wird KT dort vorher beendet, liegen die letzten Nachrichten in einem anderen Ordner von {machine}, sofern dort Platz ist, und sind wieder da, wenn KT die Sitzung öffnet.",
    "chat.fileNote.notSaved":
      "Diese Sitzung konnte nicht gespeichert werden: {error}. KT versucht es von selbst weiter. Wird die Sitzung oder KT vorher beendet, liegen die letzten Nachrichten in einem anderen Ordner, sofern dort Platz ist, und sind wieder da, wenn KT die Sitzung öffnet.",
    "chat.fileNote.newElsewhere":
      "Das bisherige Gespräch dieser Kreatur liegt auf einer anderen Maschine, darum hat sie hier ein neues begonnen. Was vorher gesagt wurde, weiß sie nicht.",
    "chat.fileNote.newConversation":
      "Diese Kreatur konnte ihr bisheriges Gespräch nicht fortsetzen und hat ein neues begonnen. Was vorher gesagt wurde, weiß sie nicht.",
    "chat.fileNote.newWithText":
      "Das Programm, das diese Kreatur ausführt, konnte sein Gespräch bis hierher nicht kopieren und hat ein neues begonnen. Was vorher gesagt wurde, hat sie als Text bekommen, ohne die Ergebnisse ihrer Werkzeuge.",
    "chat.fileNote.newWithTextCut":
      "Das Programm, das diese Kreatur ausführt, konnte sein Gespräch bis hierher nicht kopieren und hat ein neues begonnen. Was vorher gesagt wurde, hat sie als Text bekommen, ohne die Ergebnisse ihrer Werkzeuge und ohne den Anfang, der zu lang war.",
    "chat.fileNote.pictureLeftOut": ({ service, count }) =>
      `${service} hat ${count === 1 ? "ein Bild" : `${count} Bilder`} abgelehnt, darum macht die Kreatur ohne ${count === 1 ? "es" : "sie"} weiter.`,
    "chat.fileNote.pictureLeftOutBy": ({ service, count, agent }) =>
      `${service} hat ${count === 1 ? "ein Bild" : `${count} Bilder`} abgelehnt, darum macht der Sub-Agent ${agent} ohne ${count === 1 ? "es" : "sie"} weiter.`,
    "chat.fileNote.pictureLeftOutSide": ({ service, count }) =>
      `${service} hat ${count === 1 ? "ein Bild" : `${count} Bilder`} abgelehnt, darum geht die Nebenfrage ohne ${count === 1 ? "es" : "sie"} weiter.`,
    "chat.fileNote.recordingLeftOut": ({ service, count }) =>
      `${service} hat ${count === 1 ? "eine Aufnahme" : `${count} Aufnahmen`} abgelehnt, darum macht die Kreatur ohne sie weiter.`,
    "chat.fileNote.recordingLeftOutBy": ({ service, count, agent }) =>
      `${service} hat ${count === 1 ? "eine Aufnahme" : `${count} Aufnahmen`} abgelehnt, darum macht der Sub-Agent ${agent} ohne sie weiter.`,
    "chat.fileNote.recordingLeftOutSide": ({ service, count }) =>
      `${service} hat ${count === 1 ? "eine Aufnahme" : `${count} Aufnahmen`} abgelehnt, darum geht die Nebenfrage ohne sie weiter.`,
    "chat.fileNote.key.limited": "Der Schlüssel „{key}“ ruht kurz, weil {service} ihn begrenzt.",
    "chat.fileNote.key.limitedUntil": "{service} begrenzt den Schlüssel „{key}“ bis {time}.",
    "chat.fileNote.key.spent": "Der Schlüssel „{key}“ von {service} ist aufgebraucht.",
    "chat.fileNote.key.spentUntil":
      "Der Schlüssel „{key}“ von {service} ist bis {time} aufgebraucht.",
    "chat.fileNote.key.wrong": "{service} nimmt den Schlüssel „{key}“ nicht an.",
    "chat.fileNote.key.gone": "Der für {service} gewählte Schlüssel „{key}“ ist nicht mehr da.",
    "chat.fileNote.key.now": "KT macht mit dem Schlüssel „{key}“ weiter.",
    "chat.fileNote.key.nowBy": "Der Sub-Agent {agent} macht mit dem Schlüssel „{key}“ weiter.",
    "chat.fileNote.littleRoom":
      "{program} gibt {model} nur {room} Tokens Kontext. Was nicht hineinpasst, lässt KT weg; die Kreatur weiß also weniger auf einmal. Damit bekommt es mehr: {setting}",
    "chat.fileNote.lessRoom":
      "{program} gibt {model} nur {room} der {most} Tokens Kontext, die es haben kann. Was nicht hineinpasst, lässt KT weg; die Kreatur weiß also weniger auf einmal. Damit bekommt es mehr: {setting}",
    "chat.fileNote.requestCut":
      "Die letzte Anfrage hatte etwa {size} Tokens, und {program} gibt {model} nur {room}. Den Rest lässt es weg, ohne es zu sagen; das Modell hat also nicht alles gelesen.",
    "chat.fileNote.longMessage":
      "Diese Nachricht hat etwa {size} Tokens, zu viel auf einmal für die {room} Tokens Kontext von {model}. Die Kreatur bekommt ihren Anfang, ihr Ende und den Ort einer Datei mit dem ganzen Text, die sie in Teilen lesen kann.",
    "chat.fileNote.callsAsText":
      "{model} nimmt dort, wo es läuft, keine Werkzeugaufrufe an. KT lässt das Modell sie deshalb als Text schreiben. Das klappt schlechter als mit einem Modell, das sie annimmt.",
    "chat.fileNote.notInBranchWere":
      "Nicht in diesem Zweig: {names}. Sie waren damals im Team, aber die erste Sitzung weiß nicht, wie sie eingerichtet waren.",
    "chat.fileNote.notInBranchMaybe":
      "Nicht in diesem Zweig: {names}. Sie haben das Team verlassen, und die erste Sitzung weiß nicht, wann.",
    "chat.fileNote.notInBranchMachines":
      "Nicht in diesem Zweig: was das Team auf {machines} hatte. Die Dateien davon sind weg.",
    "chat.fileNote.modelGone":
      "{model}, das Modell dieser Kreatur, ist nicht nutzbar. {error} Sie macht mit {now} weiter.",
    "chat.fileNote.noModelLeft":
      "{model}, das Modell dieser Kreatur, ist nicht nutzbar. {error} Wähle ein anderes für sie.",
    "chat.fileNote.folderGone":
      "Der Arbeitsordner {folder} ist nicht da. Bis er zurück ist oder ein anderer gewählt wird, schlägt fehl, was diese Kreatur mit Dateien oder Befehlen tut.",
    "chat.fileNote.mcpMissing": "Diese Kreatur arbeitet ohne den MCP-Server „{server}“.",
    "chat.fileNote.keyMissingFile":
      "Diese Kreatur arbeitet ohne {key}, das auf ihrem Computer nicht vorhanden ist: Trag es in {file} ein und öffne die Sitzung dann neu.",
    "chat.fileNote.keyMissingCommand":
      "Diese Kreatur arbeitet ohne {key}, das auf ihrem Computer nicht vorhanden ist: Gib es dort mit „{command}“ ein und öffne die Sitzung dann neu.",
    "chat.fileNote.keyMissingOptions":
      "Diese Kreatur arbeitet ohne {key}, das auf ihrem Computer nicht vorhanden ist: Gib es in den Optionen von „{options}“ noch einmal ein.",
    "chat.fileNote.pluginFailed":
      "Das Plugin „{plugin}“ ist in {hook} gescheitert und hat dort nichts getan.",
    "chat.fileNote.guardFailed":
      "Das Plugin „{plugin}“ ist gescheitert, daher werden Aufrufe abgelehnt, bis es wieder läuft oder ausgeschaltet ist.",
    "chat.fileNote.callUnchecked":
      "Das Plugin „{plugin}“ ist gescheitert, daher lief dieser Aufruf von {tool} ohne seine Prüfung weiter.",
    "chat.fileNote.heldUp":
      "„{part}“ hat alles andere in KT binnen einer Minute {seconds} s lang aufgehalten. Wer es geschrieben hat, kann das ändern: Lange Arbeit gehört hinter `await`.",
    "chat.fileNote.outputFailed": "Die Ausgabe „{part}“ ist gescheitert, daher fehlt dort etwas.",
    "chat.fileNote.factsMissing":
      "Diese Sitzung wurde zusammengelegt oder geteilt, und KT konnte in ihre neue Datei nicht schreiben: {missing}. Das Gespräch ist vollständig da.",
    "chat.fileNote.fact.origin": "aus welchen Sitzungen sie kommt",
    "chat.fileNote.fact.settings": "wie sie wieder geöffnet wird",
    "chat.fileNote.fact.owners": "wem sie gehört",
    "chat.fileNote.fact.team": "wer im Team ist",
    "chat.fileNote.fact.starter": "wer sie begonnen hat",
    "chat.fileNote.fact.trust": "was du darin erlaubt hast, daher fragt KT vielleicht noch einmal",
    "chat.fileNote.textRepeated":
      "Das Plugin „{part}“ gibt dem Modell bei jeder Anfrage noch einmal denselben Text, das kostet jedes Mal mehr.",
    "chat.row.notCompacted": "Nicht verdichtet",
    "chat.fileNote.unreadable": "Ein Teil dieser Sitzung war nicht lesbar:",
    "chat.fileNote.entries": ({ count }) =>
      `${count} ${count === 1 ? "Eintrag des Verlaufs" : "Einträge des Verlaufs"}`,
    "chat.fileNote.others": ({ count }) =>
      `${count} ${count === 1 ? "anderer Eintrag" : "andere Einträge"}`,
    "chat.fileNote.conversation": "das gespeicherte Gespräch, aus dem Verlauf neu zusammengesetzt",
    "chat.fileNote.file": "Unveränderte Datei:",
    "chat.row.cleared": "Kontext geleert",
    "chat.row.stoppedByYou": "Von dir angehalten",
    "chat.row.stoppedBy": "Von {name} angehalten",
    "chat.row.messagesCleared": ({ count }) =>
      `${count} ${count === 1 ? "Nachricht" : "Nachrichten"}`,
    "chat.row.thinking": "Denken",
    "chat.row.generatedImage": "erzeugtes Bild",
    "chat.row.subagentResult": "Ergebnis des Sub-Agenten · {label}",
    "chat.row.toolResult": "Werkzeugergebnis · {label}",
    "chat.row.stopped": "Angehalten",
    "chat.row.error": "Fehler",
    "chat.stopped.repeat_refused": "Derselbe Aufruf wurde {count}-mal abgelehnt ({tool})",
    "chat.stopped.budget.model_calls":
      "Die Grenze von {count} Modellaufrufen ist erreicht (Sitzung → Einstellungen → Werkzeuge & Plugins → budget)",
    "chat.stopped.budget.tool_calls":
      "Die Grenze von {count} Werkzeugaufrufen ist erreicht (Sitzung → Einstellungen → Werkzeuge & Plugins → budget)",
    "chat.stopped.budget.seconds":
      "Die Grenze von {count} Sekunden ist erreicht (Sitzung → Einstellungen → Werkzeuge & Plugins → budget)",
    "chat.stopped.budget.money":
      "Die Geldgrenze von {count} ist erreicht (Sitzung → Einstellungen → Werkzeuge & Plugins → budget)",
    "chat.stopped.cost_reached_team":
      "Die Geldgrenze von ${limit} ist erreicht: ${used} verbraucht, ${own} von dieser Kreatur und ${team} von denen, die sie gestartet hat ({who})",
    "chat.fileNote.limitAbove":
      "Die Geldgrenze von ${limit}, die {name} und die Kreaturen darunter teilen, ist erreicht. Diese Kreatur macht weiter, sobald du {name} mehr erlaubst.",
    "chat.stopped.cost_reached":
      "Die Geldgrenze von ${limit} ist erreicht: ${used} verbraucht, mit Sub-Agenten und /btw",
    "chat.stopped.goOn": "Mit ${more} mehr weiter",
    "chat.row.moreAllowed": "Du hast mehr erlaubt. Die Kreatur macht weiter.",
    "chat.fileNote.notCountedPrice":
      "KT kennt den Preis von {model} nicht. Was es kostet, zählt deshalb nicht für die Geldgrenze.",
    "chat.fileNote.notCountedPriceBy":
      "Ein Sub-Agent oder eine Verdichtung hat ein Modell benutzt, dessen Preis KT nicht kennt. Diese Kosten zählen nicht für die Geldgrenze.",
    "chat.fileNote.givePrice":
      "Du kannst ihn unter Einstellungen → Modelle bei „Preis“ angeben; ab dann zählt es.",
    "chat.fileNote.notCountedSubscription":
      "{model} bezahlt dein Abo, deshalb zählt nichts davon für die Geldgrenze.",
    "chat.fileNote.notCountedSubscriptionBy":
      "Ein Sub-Agent oder eine Verdichtung hat ein Modell benutzt, das dein Abo bezahlt. Nichts davon zählt für die Geldgrenze.",
    "chat.stopped.max_turns": "Die Kreatur ist beendet: Rundengrenze ({count}) erreicht",
    "chat.stopped.max_tokens": "Die Kreatur ist beendet: Grenze von {limit} Tokens erreicht",
    "chat.stopped.max_duration":
      "Die Kreatur ist beendet: Grenze von {seconds} Sekunden Arbeit erreicht",
    "chat.stopped.idle_timeout":
      "Die Kreatur ist beendet: {seconds} Sekunden lang ist nichts geschehen",
    "chat.stopped.keyword": "Die Kreatur ist beendet: Sie sagte „{keyword}“",
    "chat.stopped.max_iterations":
      "Die Kreatur ist beendet: Ihr Budget an Modellaufrufen ist verbraucht",
  },
}
