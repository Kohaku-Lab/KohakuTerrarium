---
title: 各语言的用词
summary: KohakuTerrarium 在中文、日文、韩文和德文里用哪些词，每种语言怎么称呼用户。
tags:
  - dev
  - frontend
---

# 各语言的用词

网页、ktui、斜杠命令和 `kt` 支持英文、繁体中文、简体中文、日文、韩文和德文。同一个概念在每种语言里固定用一个词。请使用下表中的用词；给新概念定了译名，就在表里补一行。

日文、韩文和德文尚未经母语者审校。母语者的修正优先于本页：采纳后一并更新下表。

## 文字在哪里

| 哪里的文字 | 文件 |
| --- | --- |
| 网页 | `src/kohakuterrarium-frontend/src/platform/i18n/locales/` |
| 对话页面 | `src/kohakuterrarium-frontend/src/platform/i18n/locales/session/` |
| ktui | `src/kohakuterrarium/terminal/ktui/words/`，旧的界面在其中的 `older/` |
| 纯文本终端、对话里的说明行 | `src/kohakuterrarium/builtins/plain_words/` |
| 斜杠命令 | `src/kohakuterrarium/builtins/command_words/` |
| 设置里的工具和插件 | `src/kohakuterrarium/builtins/module_words/` |
| 工具调用失败时 KT 说的话（网页和终端） | `src/kohakuterrarium/builtins/tool_words/` |
| 启动器、一行命令的安装程序 | `src/kohakuterrarium/launcher/trouble/words.py` |
| `kt` 和它的帮助 | `src/kohakuterrarium/cli/words/`, `terminal/select/words.py`, `hosting/installs/words.py`, `studio/gems/words/`, `core/config/words/` |
| 各个界面关于对话或扩展包共用的提示 | `src/kohakuterrarium/session/occupancy/open_words.py`, `packages/installed/newer_words.py` |
| VS Code 扩展 | `extensions/vscode/l10n/`, `extensions/vscode/package.nls*.json` |

Python 这边用英文原句当翻译的键：改了英文句子，要把用到它的地方一起改。

## 各语言通用

- `Gems` 不翻译，也没有单数形式。`KT`、`KohakuTerrarium` 和 `Studio` 保持原样。
- 按钮是动词或名词，不加句号；句子要加。
- `{大括号}` 里的名称可能是任何内容；造句时要保证代入任何名称都通顺。
- 手机上一个标签页大约放得下 8 个拉丁字母或 5 个中日韩文字；一个按钮大约放得下 20 个拉丁字母或 10 个中日韩文字。
- 正文里提到按钮时，与按钮上的文字保持一致。

## 繁体中文和简体中文

用“你”，不用“您”。生物称“它”，量词用隻／只。引号繁体用「」，简体用“”。两边各用台湾和大陆的说法，不是把一份文字做简繁转换。

zh-TW 的词以台湾程序员对这个东西的叫法为准；他们说英文的地方就保留英文。

| 英文 | zh-TW | zh-CN |
| --- | --- | --- |
| creature, team | 生物、團隊 | 生物、团队 |
| session | 對話；存下來的：紀錄、紀錄檔 | 对话（硬盘上的：记录、对话记录） |
| Pearl | 珍珠 | 珍珠 |
| Drive | Drive | Drive |
| Symbiont, outside agent | 共生者、外面的 agent | 共生者、外部 Agent |
| channel | 頻道 | 频道 |
| 界面里的 output wiring，它做的事 | 交接線、交給 | 交接线、交给（文档里写输出转发） |
| graph | 關係圖 | 关系图 |
| to spawn | 開（幫手） | 创建帮手 |
| to become two, bud, to give back | 分化、芽體、收回 | 分化、芽体、收回 |
| branch of a conversation | 分支 | 分支 |
| turn | 輪 | 轮 |
| to resume a session | 接著做（按鈕：繼續） | 继续 |
| to come back by itself, to recover | 恢復 | 恢复 |
| to pin, to hide | 釘選、隱藏 | 置顶、隐藏 |
| decision (in a channel) | 決定 | 决定 |
| notification | 通知 | 通知 |
| sticker | 貼圖 | 贴纸 |
| provider | 供應商 | 供应商 |
| machine, worker | 電腦、worker | 机器、worker |
| away | 離線 | 离线 |
| library, marketplace | 資源庫、市集 | 资源库、市场 |
| package | 套件 | 扩展包 |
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

句子用です・ます体；按钮、菜单和标题用名词或辞书形。只在必须把用户和生物区分开时才用あなた。生物的量词用体，事情用件或個。标点用全角（：？！（）），挨着代码时用半角。长音要写出来（フォルダー、サーバー、ブラウザー），メモリ、ライブラリ和ディレクトリ除外。

| 英文 | 用词 |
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

## 韩文

句子用합니다체，请求用하세요；按钮和标题用名词（저장、열기）。不用해요체。只在必须把用户和生物区分开时才用당신。生物的量词用마리。占位符后面的助词两种形式都写：이(가)、을(를)、은(는)。

| 英文 | 用词 |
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

称呼用户用小写的 du，不用 Sie。按钮用不定式（Speichern），请求用命令式（Wähle …）。引号用„…“，破折号用两侧带空格的 –，百分号前面空一格。

| 英文 | 用词 |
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
