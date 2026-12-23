---
title: Gem
summary: 照看你整個 KohakuTerrarium 的生物。它自己醒來、開啟並檢查工作階段、記著自己的清單，並把結果告訴你。
tags:
  - guides
  - gems
---

# Gem

Gem 是照看你整個 KohakuTerrarium 的生物，而不是只在一個工作階段裡。它自己醒來，看看發生了
什麼，把較大的工作交給新的工作階段，檢查結果，並告訴你值得知道的事。沒有事做時它什麼也不做：
一整週只有兩三則訊息是正常的。

```bash
kt gem new Ruby --for "整理我的專案"
kt gem list
kt gem open Ruby
```

Gem 看得到你 KT 裡的每個工作階段和每個專案，以後新增的也是，這台電腦上任何地方的檔案牠都能讀，
不需要指定資料夾。想讓牠先看某個地方，可以請牠特別留意：`--folder ~/code/project`，或牠頁面上的
**特別留意**；其他的牠一樣看得到。啟用帳戶時，Gem 看得到的是自己帳戶的工作階段，以及那個帳戶能開的檔案。

Gem 住在 KT server 裡（`kt serve`、`kt web` 或桌面應用程式）。server 停了它就停；再次啟動時
它會繼續，中間錯過的時間合成一次醒來，並告訴它晚了多久。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 設定一隻 Gem | 側邊欄的 **Gem** 那一行 → **設定一隻** | | `kt gem new <name> --for "<what>"` |
| 看牠的日記與清單 | 牠那一行 → **日記**、**清單** | | `kt gem diary <name>`、`kt gem work <name>` |
| 和牠聊天 | 牠那一行 → **聊天** | | `kt gem open <name>` |
| 叫醒牠，或讓牠今天休息 | 牠那一行 → **現在醒來**、**今天休息** | | `kt gem wake <name>`、`kt gem rest <name>` |
| 改模型、節奏、時間或安靜時段 | 牠那一行 → **設定** | | `kt gem set <name> <key>=<value>` |
| 從聊天軟體聯絡牠 | 牠那一行 → **設定** → **聊天軟體** | | `kt gem connect <name>`、`kt gem chat <name>` |
| 移除 | 牠那一行 → **設定** → **移除** | | `kt gem remove <name>` |

## 什麼時候醒來

永遠有下一次，最晚在隔天。節奏決定平常的時間：

| 節奏 | 平常的時間 |
|---|---|
| `day`（預設） | 早上與晚上：計畫一天，收尾一天。 |
| `patrol` | 09:00、13:00、17:00、21:00。 |
| `steady` | 早上與晚上；清單上有未完成項目時大約每小時一次。 |

另外在這些時候也會醒來：

- 它開啟的、或選擇關注的工作階段結束回合、失敗或提問；
- 清單上某一項到時間，或它自己選的時間到了；
- 你在它的清單上加了一件事：大約一分鐘後醒來，連續加好幾件也只醒一次。休息中則等休息結束才看；
- 有生物寫訊息給它。每隻生物都能在 `group_status` 看到 Gem，用 `group_send` 寫給它；
- 你叫醒它。

你自己開的工作階段不會叫醒它。醒來失敗時（例如連不上模型），會在 5、30、120 分鐘後再試，之後
照平常的時間。

`kt gem rest Ruby` 會中斷它與它開啟的工作階段正在做的事，讓它睡到隔天早上。

## 它能做什麼

Gem 有六個針對整個 KT 的工具：`kt_look`（什麼在執行、什麼已保存、誰在等回答、文件與設定、用了多少 token）、`kt_start`
（開啟或繼續工作階段）、`kt_send`（寫給生物、頻道或你）、`kt_change`（中斷、停止、結束、改名、
加入生物、頻道與接線）、`kt_set`（照你說的改設定）、`kt_work`（它的清單與下一次時間）。此外還有它所用的生物本來的工具。

Gem 的任何事都不會等你。它自己的工作階段與它開啟的工作階段都關閉工具批准；你在其中一個開啟
`permgate` 外掛的話，就維持開啟。30 分鐘沒有回答的問題會關閉，由生物自己決定。你自己的
工作階段裡的批准仍由你決定：Gem 看不到，也不會回答。

它自己想到的修改放在分支 `gem/<name>`。這是提示詞裡的指示，不是強制的限制。

## 問它 KT 怎麼用

「怎麼加一個模型？」「為什麼每件事都先問我？」「想用手機操作」：Gem 會查你這個版本的文件，看目前是怎麼設定的，
再一起回答你。需要你設定的地方，它會給一個連結，點了就打開那個設定；在 ktui 和聊天軟體裡則說出位置。金鑰、權杖與密碼，
它只知道有沒有設定。

叫它改設定，它就會改：主題、語言、縮放、通知、預設模型、壓縮用的模型、誰寫摘要、記錄檔保留多久、工具與外掛的選項、改東西前先詢問、
一個團隊可以有幾隻生物、套件，以及 MCP 伺服器。打開著的頁面和 ktui 幾秒內就跟著變。它會告訴你原本是什麼、現在是什麼、
怎麼改回來，日記裡也留著前後兩個值。開了帳號時，它能改的就是你自己在頁面上能改的。金鑰、登入、從外面使用、帳號，
以及 KT 裡的機器由你自己設定，這些它會給你連結。

管理整個 KT 的[外部代理](symbionts.md#整個-kt)也一樣。

## 它怎麼告訴你

Gem 得到的結果一定寫在日記裡。KT 開著或留在系統匣時，允許通知的每台裝置也會跳出通知，
點一下就打開這隻 Gem。安靜時間內的結果等時間過了才通知。這兩項在設定的最後一步和 Gem 的
設定裡，聊天軟體也在同一處。

在安裝版的桌面應用程式裡，只要住著 Gem，關閉視窗後 KT 就會留在系統匣。設定 Gem 時也可以選擇電腦開機時一起啟動 KT；之後在[設定 → 桌面應用程式](desktop-app.md)的**登入時啟動**更改。

用 `kt app` 時，關閉視窗後 KT 會繼續執行，但沒有系統匣圖示。再執行一次 `kt app` 就能打開它；要結束它，按 Gem 設定裡的**結束 KT**，或執行 `kt app --quit`。

## 在 Discord 裡

可以在 Discord 裡和 Gem 說話，用的是你自己的機器人。Discord 支援由 `kt-biome`
提供（`kt install @kt-biome`）。

```
kt gem connect Ruby
```

1. 開啟 [Discord 的機器人頁面](https://discord.com/developers/applications)，登入後按
   **New Application**。這裡取的名字就是大家看到的名字。
2. 在左側選 **Bot**，按 **Reset Token**，再按 **Copy**。
3. 把 token 貼進 KT。它存在 KT 的金鑰庫裡；KT 會替機器人打開「Message Content Intent」，
   這樣它才讀得到你寫的內容。
4. 開啟 KT 顯示的邀請連結，把機器人加進你的伺服器。只有你一個人的伺服器也可以。
5. 在 Discord 裡寫給機器人：私訊，或在頻道裡寫 `@Ruby 你好`。

你在哪個頻道或私訊裡做了第 5 步，那裡就成為一個**地點**。地點有兩種，KT 會先選比較可能的
那一種，你可以改：

- `mine`：只給你。整段對話都會出現在那裡，你在 KT 裡寫給 Gem 的話也會以你的名字出現。
  Gem 自己醒來時做的事留在日記裡；它的結果在該響鈴的時間送到。
- `group`：別人也看得到。你們的對話絕不會出現在那裡。Gem 會讀那裡的訊息，想說話時才說。

你在每個地點都會被聽到；別人只有在你加入之後才會，在群組裡也可以讓所有人都被聽到。沒有被
聽到的人不會得到回答。

```
kt gem chat Ruby                                 # 有哪些地點，誰會被聽到
kt gem chat Ruby --place work --hear Eve         # Eve 在那裡寫過，讓它聽 Eve 的
kt gem chat Ruby --place work --everybody on
kt gem chat Ruby --place ruby --kind mine
kt gem chat Ruby --place work --collect 30       # 等 30 秒，看還有沒有話
kt gem chat Ruby --place work --typing off
kt gem chat Ruby --disconnect Rubybot            # 移除機器人與它的 token
```

接連寫來的幾則訊息會一起回答。在 `mine` 的地點，Gem 等到 2 秒內沒有新訊息為止，你還在輸入時會等
久一點；群組則收集 10 秒。Gem 一開始處理，應用裡就會顯示它正在輸入；在群組裡只有有人對它說話時
才顯示。

KT 關著時你寫的話，啟動後會讀到。模型連不上時，機器人只說一次，恢復後馬上回答。Gem 做的圖片
會跟著回答一起送出，檔案最大 10 MB。其他聊天應用可以由擴充套件加入，見
[自訂模組](custom-modules.md#聊天應用)。

## 在 Telegram 裡

Telegram 支援也由 `kt-biome` 提供。連線由你的電腦向外建立，不需要公開的位址。

```
kt gem connect Ruby --app telegram
```

1. 在 Telegram 開啟 [@BotFather](https://t.me/BotFather)，傳送 `/newbot`，回答它的兩個
   問題：名字，以及以 `bot` 結尾的使用者名稱。
2. 複製它給你的 token，貼進 KT。KT 會替機器人關閉「Group Privacy」，這樣它才讀得到你把它
   加進去的群組。
3. 開啟 KT 顯示的連結，按 **Start**。KT 由此知道機器人是你的，並連上你的私訊。
4. 要用在群組裡，就開啟第二個連結並選擇群組。群組裡的每個主題是一個單獨的地點。

地點、誰會被聽到、`kt gem chat` 都和 Discord 一樣。不同的是：

- 你在 KT 裡寫給 Gem 的話，由機器人以引用的形式送出，上面是你的名字。
- Telegram 不告訴機器人有人正在輸入，也不讓它回頭查看：送出回答時如果斷線，同一則可能會
  出現兩次。
- KT 關著時你寫的話，Telegram 會保留 24 小時。
- Gem 可以送出最大 50 MB 的檔案，讀取最大 20 MB 的檔案。
- 一個機器人只能有一個讀取者。請用沒有被其他程式使用的機器人。

## 設定

`kt gem set Ruby rhythm=patrol quiet_from=23:00`。除了 `name`、`purpose`、`looks_after`（特別留意的資料夾）、
`creature`、`model` 之外：

| 設定 | 預設 | 意義 |
|---|---|---|
| `rhythm` | `day` | 見上。 |
| `slots` | 節奏的時間 | 平常的時間，例如 `09:00,21:00`。 |
| `timezone` | 這台電腦的 | IANA 名稱。 |
| `steady_minutes` | 60 | `steady` 兩次醒來的間隔。 |
| `own_ideas` | `branch` | `in_place`：自己想到的修改可以直接進專案。 |
| `worker` | 通用生物 | 開啟工作階段而沒有指定生物時使用。 |
| `app_notices` | `on` | `off`：不跳出應用程式的通知，只用聊天軟體。 |
| `quiet_from`、`quiet_to` | `22:00`、`08:00` | 這段時間結果不響鈴。兩個時間相同就沒有安靜時間。 |
| `unanswered_minutes` | 30 | 未回答的問題多久後關閉；0 表示一直開著。 |
| `collect_seconds` | 10 | 收集一個工作階段的消息多久才醒來。 |
| `calm_wakes_per_hour` | 6 | 同一個工作階段一小時內叫醒它達到這個次數後，間隔每次加倍， |
| `longest_collect_seconds` | 300 | 最多到這裡。 |
| `merge_minutes` | 15 | 相隔這麼近的時間合成一次醒來。 |
| `retry_minutes` | `5,30,120` | 醒來失敗後的間隔。 |
| `longest_turn_hours` | 12 | 更久的回合會被停止並重試。 |
| `unopened_results` | 3 | 未讀結果達到這個數量後，新的等到晚上。 |
| `keep_done_days` | 14 | 完成的項目在清單上保留多久。 |
| `quote_chars` | 600 | 醒來時讀到工作階段回答的多少字。 |

## 存在哪裡

一個 Gem 是工作階段旁邊的資料夾 `gems/<id>/`：`gem.json`（描述、設定、狀態）、清單、結果與
日記。它的對話是普通的工作階段，在歷史裡帶有 Gem 的標記。`kt gem remove` 刪除資料夾，所有工作階段都留著。

開啟帳號時，每個帳號有自己的 Gem。在 [laboratory](laboratory.md) 的 host 上，它們住在 host，
照看那裡的工作階段，不照看 worker 的工作階段。

## 另見

- [`kt gem`](../reference/cli.md#gemkt-gem)
- [HTTP API](../reference/http.md#gem)
