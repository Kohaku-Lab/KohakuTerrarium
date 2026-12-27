---
title: 各語言的用詞
summary: KohakuTerrarium 在中文、日文、韓文和德文裡用哪些詞，以及各自怎麼稱呼使用者。
tags:
  - dev
  - frontend
---

# 各語言的用詞

網頁、ktui、斜線指令和 `kt` 會講英文、繁體中文、簡體中文、日文、韓文和德文。一樣東西在每種語言裡只有一個名稱。請用下面的詞；新東西取了名字就加一行。

日文、韓文和德文的文字還沒有母語者看過。母語者的訂正比這一頁更有價值：改了文字就連表一起改。

## 文字放在哪裡

| 哪裡的文字 | 檔案 |
| --- | --- |
| 網頁 | `src/kohakuterrarium-frontend/src/platform/i18n/locales/` |
| 對話的頁面 | `src/kohakuterrarium-frontend/src/platform/i18n/locales/session/` |
| ktui | `src/kohakuterrarium/terminal/ktui/words/`，較早的介面在它的 `older/` |
| 純文字終端機、對話裡的說明 | `src/kohakuterrarium/builtins/plain_words/` |
| 斜線指令 | `src/kohakuterrarium/builtins/command_words/` |
| 設定裡的工具和外掛 | `src/kohakuterrarium/builtins/module_words/` |
| 工具呼叫失敗時 KT 在網頁和終端機說的話 | `src/kohakuterrarium/builtins/tool_words/` |
| launcher、一行指令的安裝程式 | `src/kohakuterrarium/launcher/trouble/words.py` |
| `kt` 和它的說明 | `src/kohakuterrarium/cli/words/`、`terminal/select/words.py`、`hosting/installs/words.py`、`studio/gems/words/`、`core/config/words/` |
| 每個介面對一段對話或一個套件說的話 | `src/kohakuterrarium/session/occupancy/open_words.py`、`packages/installed/newer_words.py` |
| VS Code 擴充功能 | `extensions/vscode/l10n/`、`extensions/vscode/package.nls*.json` |

Python 這邊用英文句子當翻譯的索引：改了英文句子，說那句話的地方也要一起改。

## 每種語言都一樣的規則

- `Gems` 不翻譯，也沒有單數。`KT`、`KohakuTerrarium`、`Studio` 照原樣。
- 按鈕是動詞或名詞，不加句號；句子才有句號。
- `{大括號}` 裡的名稱可能是任何字。句子要寫得不管代入什麼名稱都通順。
- 手機的分頁大約放得下 8 個拉丁字母，或 5 個中文、日文、韓文字；按鈕是 20 個或 10 個。
- 文字裡提到按鈕時，照按鈕上寫的字寫。

## 繁體中文和簡體中文

用「你」，不用「您」。生物用「它」，量詞是「隻」（簡體「只」）。引號繁體用「」，簡體用 “”。用詞分別是台灣和中國大陸的說法，不是同一篇轉換字體。

繁體中文的詞是台灣寫程式的人講那樣東西時用的詞；他們講英文的，就保留英文。

| English | zh-TW | zh-CN |
| --- | --- | --- |
| creature, team | 生物、團隊 | 生物、团队 |
| session | 對話；存下來的那份：紀錄、紀錄檔 | 对话（硬盘上的：记录） |
| Pearl | 珍珠 | 珍珠 |
| Drive | Drive | Drive |
| Symbiont, outside agent | 共生者、外面的 agent | 共生者、外部 Agent |
| channel | 頻道 | 频道 |
| 介面裡的 output wiring，它做的事 | 交接線、交給 | 交接线、交给（文件裡寫输出转发） |
| graph | 關係圖 | 关系图 |
| to spawn | 開（幫手） | 创建帮手 |
| to become two, bud, to give back | 分化、芽體、收回 | 分化、芽体、收回 |
| branch of a conversation | 分支 | 分支 |
| turn | 輪 | 轮 |
| to resume a session | 接著做（按鈕寫「繼續」） | 继续 |
| to come back by itself, to recover | 恢復 | 恢复 |
| to pin, to hide | 釘選、隱藏 | 置顶、隐藏 |
| decision (in a channel) | 決定 | 决定 |
| notification | 通知 | 通知 |
| sticker | 貼圖 | 贴纸 |
| provider | 供應商 | 供应商 |
| machine, worker | 電腦、worker | 机器、worker |
| away | 離線 | 离线 |
| library, marketplace | 資源庫、市集 | 资源库、市场 |
| tunnel | tunnel | 隧道 |
| token (access) | token | Token |
| key (of a provider) | 金鑰 | 密钥 |
| sub-agent, trigger, recipe | sub-agent、觸發器、配方 | 子代理、触发器、配方 |
| to compact | 壓縮 | 压缩 |
| embeddings | 向量索引 | 向量索引 |
| default | 預設 | 默认 |
| privileged node | 特權生物 | 特权生物 |
| context, job, side question (/btw) | context、工作、順便問 | 上下文、任务、顺便问 |
| process, log, proxy, skill, commit | process、log、proxy、skill、commit | 进程、日志、网络代理、技能、提交 |

## 日文

句子用「です・ます」；按鈕、選單和標題用名詞或動詞原形。「あなた」只在需要把使用者和生物分清楚時用。生物的量詞是「体」，事物用「件」或「個」。標點用全形（：？！（）），程式碼旁邊用半形。長音要寫出來（フォルダー、サーバー、ブラウザー），メモリ、ライブラリ、ディレクトリ除外。

| English | 詞 |
| --- | --- |
| creature, team | クリーチャー、チーム |
| session, turn | セッション、ターン |
| Pearl, Drive, Symbiont | パール、ドライブ、共生体 |
| channel, wire, graph, node | チャンネル、回答の引き渡し、グラフ、ノード |
| to spawn, spawned by | 生成、生成元 |
| to connect | 接続 |
| branch, fork | 分岐（Git 分支：ブランチ） |
| provider, key | プロバイダー、キー |
| machine, this computer, device | マシン、このコンピューター、デバイス |
| to sign in, to sign out | ログイン、ログアウト |
| allow, deny | 許可、拒否 |
| answer of a creature, reply to a message | 回答、返信 |
| idle, queued, waits for you | 待機中、順番待ち、回答待ち |
| stop, pause, resume | 停止、一時停止、再開 |
| delete, remove | 削除 |
| cancel (a dialog), take back (a Drive, an invitation) | キャンセル、取り消す |
| working folder, workspace | 作業フォルダー、ワークスペース |
| memory, note, history | メモリ、ノート、履歴 |
| remark (on finished work) | 指摘 |
| to compact, context | 圧縮、コンテキスト |
| sub-agent, trigger, tool, plugin | サブエージェント、トリガー、ツール、プラグイン |
| sticker, look | スタンプ、見た目 |
| notification, decision (in a channel) | 通知、決定事項 |
| default | 既定 |

## 韓文

句子用「합니다체」，請求用「하세요」；按鈕和標題用名詞（저장、열기）。不用「해요체」。「당신」只在需要把使用者和生物分清楚時用。生物的量詞是「마리」。佔位字後面的助詞兩種形式都寫：이(가)、을(를)、은(는)。

| English | 詞 |
| --- | --- |
| creature, team | 크리처, 팀 |
| session, turn | 세션, 턴 |
| Pearl, Drive, Symbiont | 진주, 드라이브, 공생체 |
| channel, wire, graph, node | 채널, 답 넘기기, 그래프, 노드 |
| to spawn | 생성 |
| branch, fork | 분기（Git 分支：브랜치） |
| provider, key | 제공자, 키 |
| machine, this computer | 컴퓨터, 이 컴퓨터 |
| device, phone | 기기, 휴대폰 |
| to pair | 페어링 |
| to sign in, to sign out | 로그인, 로그아웃 |
| allow, deny, revoke | 허용, 거부, 무효화 |
| idle | 대기 중 |
| stop, pause, resume | 중지, 일시 중지, 재개 |
| delete, remove, cancel | 삭제, 제거, 취소 |
| working folder, workspace | 작업 폴더, 작업 공간 |
| memory, note, history | 메모리, 노트, 기록 |
| to compact, context | 압축, 컨텍스트 |
| sub-agent, trigger, tool, plugin | 하위 에이전트, 트리거, 도구, 플러그인 |
| limit | 한도 |
| sticker, look | 스티커, 모습 |
| notification, decision (in a channel) | 알림, 결정 |
| to refresh | 새로고침 |

## 德文

稱呼使用者用小寫的 du，不用 Sie。按鈕用原形動詞（Speichern），請求用命令式（Wähle …）。引號是 „…“，破折號是前後加空格的 –，百分號前面空一格。

| English | 詞 |
| --- | --- |
| creature, team | die Kreatur, das Team |
| session, turn | die Sitzung, die Runde |
| Pearl, Drive, Symbiont | die Perle, der Drive (die Drives), der Symbiont |
| Gems | das Gems, die Gems |
| channel, wire, graph, node | der Kanal, die Übergabe, der Graph, der Knoten |
| to spawn | erzeugen |
| branch, fork | der Zweig, die Abzweigung |
| provider, key | der Anbieter, der Schlüssel |
| machine, this computer, device | die Maschine, dieser Computer, das Gerät |
| to pair | koppeln |
| away | getrennt |
| to sign in, to sign out | anmelden, abmelden |
| allow, deny, approval | erlauben, ablehnen, die Freigabe |
| idle, running, stopped | bereit, läuft, angehalten |
| stop, end for good | anhalten, beenden |
| pause, resume | pausieren, fortsetzen |
| delete, remove, cancel | löschen, entfernen, abbrechen |
| folder, working folder, workspace | der Ordner, der Arbeitsordner, der Arbeitsbereich |
| memory of a creature, storage | das Gedächtnis, der Speicher |
| history, log | der Verlauf, das Protokoll |
| to compact, context | verdichten, der Kontext |
| sub-agent, trigger, tool, plugin | der Sub-Agent, der Trigger, das Werkzeug, das Plugin |
| token | das Token, die Tokens |
| job, user, user name | die Aufgabe, der Nutzer, der Nutzername |
| notification | die Benachrichtigung |
| reasoning effort | der Denkaufwand |
| to refresh | neu laden |
