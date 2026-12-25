---
title: 在外面使用
summary: 用手機或平板使用電腦上的 KT，或讓 ChatGPT 這類 agent 使用電腦。開關會打開一個有檢查的入口，掃描 QR code 配對裝置，核對數字後允許它。
tags:
  - guides
  - deployment
  - mobile
  - phone
  - remote
---

# 在外面使用

這一頁說明怎麼在手機、平板或另一台電腦上使用你的 KT，以及怎麼[讓 ChatGPT 這類 agent 使用這台電腦](#讓-agent-使用這台電腦)。生物仍在這台電腦上執行；要讓生物也在第二台電腦上執行，請看 [使用多台機器](laboratory.md)。

在家裡走自己的網路，出門在外走 Cloudflare 或 ngrok，見[連線方式](#連線方式)。

電腦上的開關會為其他裝置打開一個網址。用手機掃描 QR code、核對數字，再允許手機。整個過程不需要密碼。

這個開關預設是關閉的。KT 重新啟動後，只有原本開著的[固定網址](#連線方式)會自動再開啟。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 開啟或關閉 | 設定 → **手機與遠端** | | `kt serve tunnel`、`kt serve tunnel close` |
| 選擇另一種連線方式 | 設定 → **手機與遠端** | | `kt serve tunnel --way <way>` |
| 允許新的裝置 | 電腦上或配對過的裝置上的詢問 | | `kt serve tunnel` 的詢問 |
| 查看與移除裝置 | 設定 → **手機與遠端** → **已配對的裝置** | | `kt serve tunnel status`、`kt serve tunnel remove <id>` |
| 讓 ChatGPT 這類 agent 進來、看它做了什麼、移除它 | 設定 → **手機與遠端** → **agent** | | [`kt mcp-serve`](mcp-server.md) |

## 開啟

1. 在電腦上打開 **設定 → 手機與遠端**，按 **家中網路** 旁的 **開啟**。KT 會先確認沒有配對就進不來，再顯示 QR code。
2. 用手機的相機掃描 QR code，手機會顯示一組數字。
3. 電腦會詢問是否允許這支手機。核對數字後按允許。配對過的裝置和登入的管理員的網頁也會詢問，所以人在外面也能加入新裝置。
   如果關掉這個問題，手機最多再等五分鐘；可以到設定的同一處回答。

在終端機中（例如透過 SSH）：

```bash
kt serve tunnel                  # 開啟、印出 QR code、詢問是否允許手機
kt serve tunnel status           # 網址與已配對的裝置
kt serve tunnel remove <id>      # 移除裝置
kt serve tunnel close            # 關閉
kt serve tunnel --way ngrok      # 用家中網路以外的方式開啟
kt serve tunnel allow-public     # KT 沒有登入時，放行你自己的通道
kt serve tunnel refuse-public    # 改回拒絕
kt serve tunnel page             # 讓另一個 KT 的網頁使用這個 KT
```

KT 必須正在執行（`kt serve start` 或桌面應用程式）。KT 需要登入時這些指令也能用：它們使用設定資料夾中只有你能讀取的金鑰檔。

QR code 的有效時間是 5 分鐘，只能用於一台裝置。輸入錯誤五次後就會失效。

### 放到主畫面

把 KT 加到手機或平板的主畫面，打開時就沒有瀏覽器的網址列：

- **iPhone、iPad**：在 Safari 按 **分享**，再按 **加入主畫面**。主畫面上的 KT 算是另一台裝置，
  第一次打開時會問代碼：在電腦上按 **顯示 QR code**，輸入那八個字。要收 KT 的通知也要用這個方式。
- **Android**：在 Chrome 的選單按 **加到主畫面**。它沿用 Chrome 已經完成的配對。

請用[固定網址](#連線方式)或在家中網路這樣做。臨時網址每次開啟都不一樣，圖示之後就打不開了。

### KT 關著時的通知

生物在等你回答、你交代的一輪做完、[Gems](gems.md) 有結果，或有人[送你副本](give-a-copy.md)時，就算網頁關著、手機鎖著，手機也能通知你。在那支手機上打開
設定 → **通知**，開啟 **KT 關著時也通知**；按 **試試看** 會馬上發一則。**回覆完成時**、**Gems 有結果時**，以及伺服器上有其他帳號時的**有人送你副本時**，都可以各自關掉。點通知會打開那個問題，回答是在 KT 裡，不在通知上。

- 網頁必須用 `https` 網址：你在 Cloudflare 上自己的網域、ngrok，或你自己的代理伺服器。在執行 KT 的那台電腦上，
  瀏覽器不需要。家中網路沒有 `https`，從那裡進來的手機收不到通知，頁面上會說明。臨時網址在重新開啟前都能用，之後點通知就打不開了。
- iPhone 和 iPad（iOS 16.4 以上）只有[主畫面上](#放到主畫面)的 KT 能用：請在那裡打開。
- 在一台裝置上回答後，其他裝置上的通知會消失。KT 正開在你眼前的那台裝置不會收到通知。有人正在別的裝置上看著的問題，要等他沒回答就離開才會發出。
- 瀏覽器在推送服務的網址變了，會自己告訴 KT，沒有開著網頁也一樣。
- 如果有好幾個伺服器用同一個 KT 資料夾，例如桌面版和 `kt serve`，每件事裝置只會收到一次通知，不管發生在哪一個。點下去打開的是你開啟通知時用的那個伺服器：新的內容在那裡就能讀，問題則要等那個工作階段不再開在別的伺服器上才能回答。
- 關掉、移除（任何一台裝置的同一頁都能移除）、在那裡登出，或移除配對之後，那台裝置就不會再收到任何東西。

**別人看得到什麼。** 在你打開之前，KT 不會傳任何東西給推送服務。打開之後，每則通知都會經過瀏覽器廠商的推送服務：
Chrome 是 Google，Firefox 是 Mozilla，Safari 是 Apple，Edge 是 Microsoft。它看得到你電腦的網路位址、訊息是給哪個訂閱的、
何時送出，以及大概多長。它讀不到內容：內容是為你的瀏覽器加密的（Web Push，RFC 8291）。KT 以專案的網址作為寄件者，
不含任何關於你的資料。金鑰和裝置清單放在[設定資料夾](settings.md)的 `push` 裡。

## 連線方式

| 方式 | 網址 | 加密 |
|---|---|---|
| 家中網路 | `http://<電腦的位址>:8031` | 否 |
| Cloudflare 臨時網址（實驗功能） | `https://<隨機的字>.trycloudflare.com` | 是，到 Cloudflare 為止 |
| Cloudflare 上你自己的網域 | `https://<你取的名稱>` | 是，到 Cloudflare 為止 |
| ngrok | 你的 ngrok 帳號的固定網址 | 是，到 ngrok 為止 |

**家中網路** 給同一個 Wi-Fi 或有線網路上的裝置使用。連線沒有加密：同一個網路上的其他人可能看到內容，並複製配對資訊。請只在信任的網路上使用。如果手機連不到電腦，請確認電腦的防火牆允許 Python 在私人網路上接受連線。

**Cloudflare 臨時網址**在任何地方都能用，不需要帳號。在終端機中：
`kt serve tunnel --way cloudflare-quick`。

- 需要 Cloudflare 的程式 `cloudflared`。KT 會從 Cloudflare 在 GitHub 上的發行頁下載
  （20 到 56 MB），指紋和公布的相同才會啟動。你自己安裝的 `cloudflared` 會直接使用。
- 每次都是新的網址。關閉、KT 重新啟動或 `cloudflared` 結束時網址就失效，裝置要重新配對。
  沒有人使用時不會自動關閉。
- 所有內容都會經過 Cloudflare，它看得到。
- Cloudflare 提供這種網址是為了測試，不保證一直能用，同時最多 200 個請求，並適用
  [它的條款](https://www.cloudflare.com/website-terms/)。

**Cloudflare 上你自己的網域**網址不會變，配對過的裝置不用重新配對。需要 Cloudflare 帳號（免費的就可以），你的網域由它管理，也需要上面說的 `cloudflared`。在終端機中：`kt serve tunnel --way cloudflare-fixed`。

1. 按 **設定**，再按 **登入**。電腦的瀏覽器會打開 Cloudflare 的頁面，在那裡選擇你的網域。`cloudflared` 會把登入資料存在你使用者的 `.cloudflared` 資料夾。已經有的登入資料會直接使用。
2. 輸入還沒用過的名稱，例如 `kt.example.com`。KT 會在你的帳號裡建立通道和 DNS 記錄，不會取代已經存在的記錄。

**ngrok** 的網址也不會變。請自己[安裝 ngrok](https://ngrok.com/download)，KT 不會下載它。在終端機中：`kt serve tunnel --way ngrok`。

1. 按 **設定**，貼上[你帳號的金鑰](https://dashboard.ngrok.com/get-started/your-authtoken)。KT 把它存在設定資料夾，不會再顯示。
2. 網址留空就使用帳號的免費網址，也可以輸入付費方案的網址。

ngrok 的免費方案每月有上限（20,000 個請求和 1 GB），第一次開啟前會先顯示提醒頁。

兩種固定網址都一樣：

- 原本開著的網址，在 KT 啟動時和連線中斷後會自動再開啟，按 **關閉** 就不會。
- 如果 `kt mcp-serve` 也開著同一個網址，兩邊都會說明，見[兩個程式用同一個網址](mcp-server.md#兩個程式用同一個網址)。
- 兩個 KT 伺服器共用同一個設定資料夾時，只有一個會開啟這個網址；它停止後由另一個接手。
- 所有內容都會經過該公司，它看得到。
- **重新設定**（`kt serve tunnel forget <way>`）會關閉網址，並從 KT 移除它的設定和裝置。通道和 DNS 記錄會留在你的 Cloudflare 帳號，登入資料會留在 `.cloudflared`。KT 下次會再使用同一個通道，不再需要的東西請在那裡刪除。

## 配對過的裝置能做什麼

你在電腦上能做的所有事：終端機、API key、帳號、MCP 伺服器、更新，這個開關本身，以及允許新裝置。所以請只允許你願意把鍵盤交給它的裝置。

裝置如果關閉自己正在用的網址，或改用其他方式，就會斷線，直到有人再開啟。網址關閉時，還開著的頁面會說明；只是連線中斷時，會自動再連上。

如果 KT 有[使用者帳號](authentication.md)，會先配對，再登入。

每個有帳號的人都能帶自己的手機進來：管理員開著網址時，**設定 → 手機與遠端**會顯示代碼和網址，自己核對數字後允許，也在那裡移除。手機能做的，就是登入的那個帳號能做的；開啟、關閉和設定網址仍然只有管理員可以。沒有開著的網址時，會顯示頁面自己的網址，在同一個網路裡可以使用。

## 已配對的裝置

清單會顯示每台裝置，以及它上次使用的時間。**移除** 會讓它立刻斷線。裝置會一直保持配對，直到你移除它；90 天沒有使用的會標示出來。在裝置上使用 **設定 → 手機與遠端 → 解除配對** 也有相同效果。

## 讓 agent 使用這台電腦

ChatGPT、Claude、Claude Code，和其他支援 MCP 的 agent，都能在這台電腦的資料夾裡工作：讀寫檔案、執行指令。全部都在 **設定 → 手機與遠端 → agent**，不需要終端機。

1. 選一個或多個資料夾。agent 執行的指令也碰得到電腦的其他地方；資料夾是它工作的位置，不是圍牆。
2. 選 agent 怎麼連到這台電腦，也就是[連線方式](#連線方式)裡能從網際網路連進來的那幾種。這裡沒有家中網路，因為登入需要加密的網址。
3. 按 **開啟**。頁面會顯示網址，和 ChatGPT、Claude 等 agent 的步驟。
4. agent 會打開一個有數字的頁面，電腦也會顯示同一個數字並詢問，按 **允許**。每個 agent 只要一次。

按下 **開啟** 或 **顯示步驟** 後的 15 分鐘內，詢問會自動跳出來；之後則列在同一個頁面上。一個請求最多等十分鐘。

| agent | 怎麼進來 |
|---|---|
| ChatGPT、claude.ai | 照頁面上的步驟貼上網址，再按允許 |
| Claude Code | `claude mcp add --transport http kt <網址>`，再用 `/mcp` 登入 |
| 不會登入的 agent | **其他 → 產生網址**：專用、含鑰匙的網址。拿到這個網址的人就進得來 |

你的帳號要能加入自己的伺服器：

- ChatGPT：[商務、企業和教育方案](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta)確定能用；商務方案要由管理員或擁有者加入。其他方案 OpenAI 沒有說明：在 `chatgpt.com/plugins` 按 **+**，沒有 **Add custom MCP server** 就是你的帳號還不能用。不用到設定裡找開發者模式，用不到它。
- Claude：[每個方案都可以，免費方案一個](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)。Team 和 Enterprise 要由擁有者先加入。

**臨時網址**每次都不同。KT 結束或連線中斷後，要在 ChatGPT 或 Claude 裡移除 KT、用新網址重新加入，再允許一次。用你自己的網域或 ngrok 時，重新啟動後會自動再開啟，不會再問。

**OpenAI 的通道**只給 ChatGPT 用，沒有公開網址。這是實驗功能：用 OpenAI 的程式和替身服務試過，還沒有用真的帳號試過。

1. 在 OpenAI 平台建立一條[通道](https://platform.openai.com/settings/organization/tunnels)，和一把有通道 **Read**、**Use** 權限的[金鑰](https://platform.openai.com/settings/organization/api-keys)。
2. 下載 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 並解壓縮。KT 不會代為下載。在 Mac 上請先在終端機執行一次：macOS 可能要你先允許它執行。
3. 選 **OpenAI 的通道**，填通道的代號、金鑰，和程式的位置。KT 把金鑰存在設定資料夾，不會再顯示。然後按 **開啟**。
4. 在 ChatGPT 的 **Connection** 選 **Tunnel**，不用貼網址。

這裡沒有登入，所以也不會詢問：在 OpenAI 能使用這條通道的人就進得來。ChatGPT 和其他 agent 一樣有自己的一列；**移除** 也會關閉通道。請讓頁面和 `kt mcp-serve` 各用一條通道：共用一條時，OpenAI 可能把請求送到[其中任何一邊](mcp-server.md#兩個程式用同一個網址)，兩邊都會說明。

每個允許過的 agent 自己一列，看得到上次使用的時間。**詳情** 列出 KT 啟動後最近的 50 次呼叫，還有兩個開關：

| 開關 | agent 得到什麼 |
|---|---|
| **使用螢幕** | 在[電腦操作](computer-use.md)選的地方有自己的桌面 |
| **管理 KT** | 整個 KT，和管理 KT 的[共生者](symbionts.md)一樣：工作階段、生物，和它們的問題 |

改了之後，要在 ChatGPT 或 Claude 裡重新整理 KT 的工具，它們不會自己看。**移除** 會立刻把一個 agent 擋在外面，結束它啟動的指令，並刪除那些指令的結果，要再允許才能回來。**關閉** 會對所有 agent 這樣做。

每個 agent 只看得到自己那些指令的結果。別的 agent 的指令，它只看得到現在正在執行的，看不到輸出；擋到它時，它可以停掉。使用同一把金鑰的腳本算作同一個 agent。

手機和 agent 是分開的：兩邊各自開啟和關閉。它們可以用同一種連線方式、共用網址，也可以各用一種。agent 碰不到 KT 自己的頁面；只開給 agent 的網址，配對過的手機也進不來。

[`kt mcp-serve`](mcp-server.md) 在終端機裡做同樣的事，不需要 KT 伺服器。兩者用同一份資料夾清單，也可以同時開著，各有自己的網址；同一個固定網址則由先開啟的那一個使用。

## 其他 KohakuTerrarium 的網頁

一個 KT 的網頁可以使用另一個 KT：在它的伺服器清單中按 **新增伺服器**。如果網頁來自網際網路，例如 `https://kt.example.com`，而你要新增的 KT 沒有登入，那個 KT 會等你允許這個網頁後才回應。否則你開啟的任何網站都能使用你的電腦。自己網路上的網頁不需要任何步驟。

1. 在你要使用的 KT 的電腦上打開 **設定 → 手機與遠端**，在 **允許另一個網頁** 按 **顯示代碼**（終端機中是 `kt serve tunnel page`）。
2. 在另一個網頁上，把這個 KT 新增為伺服器，並輸入代碼。
3. 電腦會詢問是否允許這個網站。核對數字後按允許。

如果輸入另一個網頁的網址（`kt serve tunnel page https://kt.example.com`），還會得到一個已填好代碼的連結；其他裝置連得到這個 KT 時，也會有 QR code。

代碼的有效時間是 5 分鐘，只能用於一個網頁。網站無法自己讓電腦跳出詢問，它必須有代碼。允許的範圍只有那個瀏覽器中的那個網站，它會列在 **已配對的裝置** 中，按 **移除** 會立刻斷線。它能做的事和配對過的裝置一樣。

桌面應用程式沒有這種代碼：它只回應自己的視窗。

設定了[主機權杖或必須登入的帳號](authentication.md)，或按過 **我已自行保護** 之後，網頁都不需要代碼。

## 如何保護

- 網址通往一個獨立的連接埠，每個請求都會先檢查。KT 自己的連接埠不會對外開放。
- 沒有配對的裝置不管要求哪個路徑，都只會得到配對頁面。
- 顯示 QR code 前，KT 會像陌生人一樣連到自己的網址，之後每 30 分鐘再試一次。如果進得去，就會關閉網址。
- KT 只儲存裝置密鑰的雜湊值。

## 前面再加一道 Cloudflare 的登入

用自己的網域時，可以讓 Cloudflare 先要求登入，才看得到 KT（Cloudflare Access，屬於 Zero Trust）。這不是必要的：KT 自己會檢查每個請求。

1. 先在 KT 開啟這個網址。
2. 到 [dash.cloudflare.com](https://dash.cloudflare.com) 打開 **Zero Trust**。第一次要取團隊名稱並選方案；免費方案也會要你填付款資料，但不收費。
3. **Access controls → Applications → Create new application → Self-hosted and private → Add public hostname**，選 KT 的網址。
4. 新增一條規則，動作選 **Allow**，對象選 **Emails**，填你自己的信箱。
5. 也給 agent 用的話，再打開這個應用程式：**Edit → Destinations → Manage public paths**，加入 `/agents/*` 和 `/.well-known/*`。這些路徑只由 KT 檢查；有數字的那個頁面仍在登入後面。

KT 檢查自己的網址時認得 Cloudflare 的登入，會讓網址繼續開著。

## 自己架設的通道

沒有設定登入時，KT 會拒絕從網際網路來的請求，例如經由你自己執行的 `cloudflared` 或 `ngrok`。否則任何知道網址的人都能使用你的電腦。請見[來自網際網路的請求](authentication.md#來自網際網路的請求)。

如果你的通道或代理已經會檢查誰能進來，請在這種請求被拒絕後，到電腦上的 **設定 → 手機與遠端** 按 **我已自行保護**。沒有螢幕的伺服器請執行 `kt serve tunnel allow-public`。按 **改回拒絕** 就會復原。
