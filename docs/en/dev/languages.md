---
title: Languages
summary: The words KohakuTerrarium uses in Chinese, Japanese, Korean and German, and the form of address of each.
tags:
  - dev
  - frontend
---

# Languages

The page, ktui, the slash commands and `kt` speak English, Traditional and Simplified Chinese, Japanese, Korean
and German. One thing has one name in each. Use the words below; add a line when a new thing gets a name.

No native speaker has read the Japanese, Korean and German texts. Corrections from one are worth more than this
page: change the table with them.

## Where the texts are

| Texts of | Files |
| --- | --- |
| the page | `src/kohakuterrarium-frontend/src/platform/i18n/locales/` |
| the page of a session | `src/kohakuterrarium-frontend/src/platform/i18n/locales/session/` |
| ktui | `src/kohakuterrarium/terminal/ktui/words/`, the older front ends in its `older/` |
| the plain terminal, the notes of a session | `src/kohakuterrarium/builtins/plain_words/` |
| slash commands | `src/kohakuterrarium/builtins/command_words/` |
| tools and plugins in Settings | `src/kohakuterrarium/builtins/module_words/` |
| what KT says of a failed tool call, page and terminals | `src/kohakuterrarium/builtins/tool_words/` |
| the launcher, the one-line installers | `src/kohakuterrarium/launcher/trouble/words.py` |
| `kt` and its help | `src/kohakuterrarium/cli/words/`, `terminal/select/words.py`, `hosting/installs/words.py`, `studio/gems/words/`, `core/config/words/` |
| what every surface says of a session or a package | `src/kohakuterrarium/session/occupancy/open_words.py`, `packages/installed/newer_words.py` |
| the VS Code extension | `extensions/vscode/l10n/`, `extensions/vscode/package.nls*.json` |

On the Python side the English sentence is the key of its translations: who changes it changes it where it is said too.

## For all of them

- `Gems` is never translated and has no singular. `KT`, `KohakuTerrarium` and `Studio` stay as they are.
- A button is a verb or a noun without a full stop; a sentence has one.
- A name in `{braces}` can be anything. Build the sentence so that it is right with every name.
- A tab of the phone has room for about 8 Latin letters or 5 Chinese, Japanese or Korean ones; a button for 20 or 10.
- A button that a text names is written as it stands on the button.

## Traditional and Simplified Chinese

你, never 您. Creatures are 它 and counted with 隻 / 只. Quotes are 「」 in Traditional, “” in Simplified. The words are
those of Taiwan and of the mainland, not one text converted.

A zh-TW word is what a programmer in Taiwan says for the thing; where they say the English word, it stays English.

| English | zh-TW | zh-CN |
| --- | --- | --- |
| creature, team | 生物、團隊 | 生物、团队 |
| session | 對話; what is stored: 紀錄, 紀錄檔 | 对话（硬盘上的：记录） |
| Pearl | 珍珠 | 珍珠 |
| Drive | Drive | Drive |
| Symbiont, outside agent | 共生者、外面的 agent | 共生者、外部 Agent |
| channel | 頻道 | 频道 |
| output wiring in the interface, what it does | 交接線, 交給 | 交接线, 交给 (in these docs: 输出转发) |
| graph | 關係圖 | 关系图 |
| to spawn | 開（幫手） | 创建帮手 |
| to become two, bud, to give back | 分化、芽體、收回 | 分化、芽体、收回 |
| branch of a conversation | 分支 | 分支 |
| turn | 輪 | 轮 |
| to resume a session | 接著做 (the button: 繼續) | 继续 |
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

## Japanese

Sentences in です・ます; buttons, menus and titles as nouns or in the dictionary form. あなた only where the user must be told
apart from a creature. Creatures are counted with 体, things with 件 or 個. Marks are full width (：？！（）), half width
beside code. Long vowels are written (フォルダー, サーバー, ブラウザー), except in メモリ, ライブラリ and ディレクトリ.

| English | Word |
| --- | --- |
| creature, team | クリーチャー、チーム |
| session, turn | セッション、ターン |
| Pearl, Drive, Symbiont | パール、ドライブ、共生体 |
| channel, wire, graph, node | チャンネル、回答の引き渡し、グラフ、ノード |
| to spawn, spawned by | 生成、生成元 |
| to connect | 接続 |
| branch, fork | 分岐 (a Git branch: ブランチ) |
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

## Korean

Sentences in 합니다체, requests with 하세요; buttons and titles as nouns (저장, 열기). No 해요체. 당신 only where the user must
be told apart from a creature. Creatures are counted with 마리. After a placeholder the particle has both forms: 이(가), 을(를),
은(는).

| English | Word |
| --- | --- |
| creature, team | 크리처, 팀 |
| session, turn | 세션, 턴 |
| Pearl, Drive, Symbiont | 진주, 드라이브, 공생체 |
| channel, wire, graph, node | 채널, 답 넘기기, 그래프, 노드 |
| to spawn | 생성 |
| branch, fork | 분기 (a Git branch: 브랜치) |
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

## German

The user is du, in small letters, never Sie. Buttons are infinitives (Speichern), requests imperatives (Wähle …). Quotes are
„…“, a dash is – with spaces, a percent sign has a space before it.

| English | Word |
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
