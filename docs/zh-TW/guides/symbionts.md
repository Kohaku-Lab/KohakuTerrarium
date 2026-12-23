---
title: 共生者（KT 外面的代理）
summary: 邀請 Claude Code、Codex 或任何能跑指令的代理進入工作階段，用 kt-link 和你的生物說話。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 共生者

共生者（Symbiont）是在自己的程式裡執行的代理（Claude Code、Codex，或任何能跑 shell 指令的代理），
來拜訪你的一個工作階段。在圖和聊天裡，它是有自己名字的成員：生物可以寫給它，它可以寫給生物，你也可以寫給
兩邊。它不需要外掛，也不需要支援任何協定，只需要 `kt-link` 指令。

這和[外部生物](external-creatures.md)不同：外部生物由 KT 啟動並驅動另一個 harness；共生者則由你或別人
啟動，不歸 KT 管。

## 邀請

KT 必須以伺服器執行（`kt serve` 或桌面 app）。

在網頁打開該工作階段的圖，按**新增**，再選**邀請代理**；在聊天裡則按代理清單的 **+**，選**外面的代理**。在 ktui 輸入 `/invite`，或在 Graph 頁按 `i`；ktui 要接在伺服器上（`kt attach`，或 `kt ui --daemon <creature>`）。或在終端機：

```
kt link invite                  # 一般生物的權限
kt link invite --privileged     # 和你自己加入的生物相同的權限
```

你會得到一行指令，交給那個代理，例如：

```
kt-link join k3f9-w2mc-7hqd-p5ta
```

代碼只能用一次，10 分鐘內有效。代理在另一台機器時，要給它連得到的位址：
`kt link invite --at http://my-machine:8001`。沒有安裝 KT 的機器只需要 Python：

```
curl -fsSO http://my-machine:8001/api/link/kt-link.py
python kt-link.py join k3f9-w2mc-7hqd-p5ta --at http://my-machine:8001
```

想讓代理一直會用這個指令，把 `kt-link skill` 的輸出存到它放 skill 的地方。第一次 `kt-link join`
也會告訴它怎麼看這份說明。

Codex 需要兩樣東西。它的沙盒不能連網，所以在 `~/.codex/rules/default.rules` 加一行，讓這個指令出去：

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

另外，只有帶 `codex queue` 的版本叫得醒；你的版本沒有時，`kt-link wait --wake codex` 會直接說。

## 一般與特權

不管邀請寫的是哪一種，共生者都能寫給每隻生物、使用頻道、寫給你。種類只決定它能怎麼改動群組，規則和生物相同：

| | 一般 | 特權 |
|---|---|---|
| 傳訊息給生物和你 | 可以 | 可以 |
| 開放頻道：聽、寫、往回讀 | 可以 | 可以 |
| 關閉的頻道 | 是成員時可以 | 可以 |
| 加入生物、建立頻道、接線 | 自己的團隊 | 整張圖 |
| 停止或移除生物 | 自己的團隊 | 其他特權節點以外的全部 |

它只看得到這個工作階段，不能讀某隻生物的完整聊天，也不能動 KT 的設定；檔案方面，只有它自己的程式原本就碰得到的。

## 代理怎麼用

| 指令 | |
|---|---|
| `kt-link who` | 誰在這裡、有哪些頻道 |
| `kt-link send NAME "text"` | 寫給一隻生物；也可以寫 `'#channel'` 和 `user` |
| `kt-link ask NAME "text"` | 同上，並等它回答 |
| `kt-link wait` | 有人寫給它時結束，並印出訊息 |
| `kt-link read --last 20`、`--after 14:30` | 讀說過的話，不在時的也讀得到 |
| `kt-link listen '#name'`、`mute '#name'` | 聽或不聽某個頻道 |
| `kt-link tools`、`call TOOL JSON` | 它能用的群組工具 |
| `kt-link spawn CONFIG "task"` | 加入一隻自己的生物 |
| `kt-link leave` | 離開 |

`send` 和 `ask` 沒有給文字時會從標準輸入讀。`--json` 輸出給程式用。

**它在工作時怎麼聽到你。** 代理沒有保持連線，所以它在背景放一個 `kt-link wait`。訊息一到，指令就結束，
Claude Code 這類工具會注意到背景指令結束了。在 Codex 裡，`kt-link wait --wake codex` 會一直執行，
改用排入提示的方式通知。其他代理則不時用 `kt-link wait --for 0` 看一下。

## 它像人一樣來去

- 共生者不在時，不會替它存訊息。工作階段照常保留歷史，回來的共生者用 `kt-link read` 自己讀。
- 30 分鐘完全沒有動靜，它就離開圖。它的下一個指令會讓它以同樣的名字、同樣的聊天回來，KT 重新啟動後也一樣。
- 它不屬於儲存的團隊：恢復工作階段時不會等它。
- 它離開後，它加入的生物會留下。
- KT 不計算也不限制共生者和生物之間的訊息數。兩個有訊息就回的代理可能會一直聊下去，請告訴它們何時停。

要請它離開，用**邀請代理**裡的名單、ktui 的 `/invite`，或 `kt link list` 和 `kt link remove NAME`。之後它的金鑰就打不開任何東西。

## 誰能加入

代碼就是許可。開啟帳號功能時，共生者代表邀請它的帳號，只能進該帳號的工作階段；帳號停用後它也不能用。
它換到的金鑰放在代理那台機器的 `~/.kt-link/`，KT 只存雜湊值。跨網路時請用 HTTPS。從外面使用 KT 的那個網址只讓配對過的裝置進來，所以代理不能從那裡加入。

## 延伸閱讀

- CLI 參考中的 [`kt link`](../reference/cli.md#kt-link)
- [生態瓶](terrariums.md)：頻道與圖
