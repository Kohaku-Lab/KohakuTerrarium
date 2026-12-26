---
title: 在外面使用
summary: 用手機或平板使用電腦上的 KT，或讓 ChatGPT 這類 agent 使用電腦。開關打開一個有檢查的入口，掃 QR code 配對裝置，核對數字後允許它。
tags:
  - guides
  - deployment
  - mobile
  - phone
  - remote
---

# 在外面使用

這一頁講怎麼在手機、平板或另一台電腦上用你的 KT，以及怎麼[讓 ChatGPT 這類 agent 使用這台電腦](#讓-agent-使用這台電腦)。生物還是在這台電腦上跑；想讓生物也在第二台電腦上跑，看[使用多台電腦](laboratory.md)。

在家裡走自己的網路，出門在外走 Cloudflare 或 ngrok，見[連線方式](#連線方式)。

電腦上的開關替其他裝置開一個網址。用手機掃 QR code、核對數字、允許手機就好，整個過程不用密碼。

這個開關預設是關的。KT 重新啟動後，只有原本開著的[固定網址](#連線方式)會自己再打開。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 開或關 | 設定 → **手機與遠端** | | `kt serve tunnel`、`kt serve tunnel close` |
| 換一種連線方式 | 設定 → **手機與遠端** | | `kt serve tunnel --way <way>` |
| 允許新裝置 | 電腦上或已配對裝置上跳出的詢問 | | `kt serve tunnel` 的詢問 |
| 查看、移除裝置 | 設定 → **手機與遠端** → **已配對的裝置** | | `kt serve tunnel status`、`kt serve tunnel remove <id>` |
| 讓 ChatGPT 這類 agent 進來、看它做了什麼、移除它 | 設定 → **手機與遠端** → **agent** | | [`kt mcp-serve`](mcp-server.md) |

## 開啟

1. 在電腦上打開「設定」→ **手機與遠端**，按**家中網路**旁的**開啟**。KT 先確認沒配對就進不來，才顯示 QR code。
2. 用手機相機掃 QR code，手機會顯示一組數字。
3. 電腦問要不要允許這支手機。核對數字後按允許。已配對的裝置和登入的管理員網頁也會問，所以人在外面也能加新裝置。問題被關掉的話，手機最多再等五分鐘；可以到設定的同一個地方回答。

在終端機裡做（例如透過 SSH）：

```bash
kt serve tunnel                  # 開啟、印出 QR code、詢問是否允許手機
kt serve tunnel status           # 網址與已配對的裝置
kt serve tunnel remove <id>      # 移除裝置
kt serve tunnel close            # 關閉
kt serve tunnel --way ngrok      # 用家中網路以外的方式開啟
kt serve tunnel allow-public     # KT 沒有登入時，放行你自己的 tunnel
kt serve tunnel refuse-public    # 改回拒絕
kt serve tunnel page             # 讓另一個 KT 的網頁使用這個 KT
```

KT 要在跑（`kt serve start` 或桌面應用程式）。KT 需要登入時這些指令一樣能用：它們用設定資料夾裡只有你讀得到的金鑰檔。

QR code 有效 5 分鐘，只能給一台裝置用。輸錯五次就失效。

### Android App

這個 App 一次顯示一個 KT，第一次打開會問它跑在哪裡：

- **連到我的電腦**：KT 跑在電腦上，用電腦的檔案和程式（包括 Claude Code 和 Antigravity），手機是它的畫面。App 直接打開相機：照上面在電腦上打開家中網路，把 QR code 對進框裡，或按**改為輸入網址**輸入網址和八個字的代碼。電腦還沒裝 KT 的話，可以在 App 裡把一行安裝指令傳給自己。核對數字，在電腦上允許這支手機。
- **在這支手機上執行**：KT 和生物都在 App 裡跑，檔案放在手機上。App 自帶 bash 和 Git，Claude Code 和 Antigravity 也能[裝在這裡](connect-agents.md#在-android-app-裡不用電腦)。這裡沒有電腦上的其他程式，生物也沒有瀏覽器可用。

第一頁最上面一行寫 KT 跑在哪裡，點它就能換；「設定」→ **手機與遠端** → **KT 在哪裡執行**也行。兩邊都照原樣保留，App 打開上次用的那一個。用電腦的時候，手機上不會跑 KT。

在 App 裡存下的檔案、圖片或對話，都放在手機的「下載」資料夾。訊息框旁的 **+** 可以加手機裡的檔案、照片，或直接拍。

電腦沒回應時，App 會告訴你，讓你先用手機；電腦一有回應它就自己回去。用手機的相機 App 掃 QR code 會在瀏覽器打開，不是在這個 App 裡：兩邊的配對是分開的。

不管 KT 跑在電腦還是手機上，App 還有這些：

- **可以直接回答的通知**：到「設定」→ **通知**打開。通知會寫是誰在問、有哪些選項，按一個或自己打字都行。App 沒在跑也送得出去；電腦連不上時，回答會等到連上再送。需要你允許的事和交件要進 KT 決定。生物在做你交代的事、你又不在 App 裡時，會有一則靜音通知寫誰在做、做了多久。
- **分享**：在任何 App 按分享選 KT，或直接選第一排的生物；選取文字後，選單裡有**交給 KohakuTerrarium**。東西會放進訊息框，由你按傳送。
- **桌面和快速設定**：「設定」→ **手機與遠端**可以加上小工具（顯示誰在等你）、把一隻生物放到桌面（點一下就打開對話），還有一個寫給 KT 的方塊。長按 KT 的圖示會列出最近用過的生物。
- **用說的**：訊息框的麥克風會打開手機自己的語音輸入，聽到的字放進訊息框。KT 本身聽不到聲音。

對話裡的角色會跟著手機傾斜；在 Android 設定打開**移除動畫**就不會動。

**讓手機替電腦工作。** 電腦要先[讓別台電腦加入](laboratory.md)。在 App 裡打開那台電腦的頁面，到「設定」→ **手機與遠端**，打開**讓這支手機替電腦工作**，手機就成為它的一台機器：開新對話時選它，生物就能用手機裡的檔案、程式和網路。App 關著、手機重開機之後都會繼續，通知列上會有一則通知，按**停止**就關掉。沒插電時 Android 會讓手機休眠，那段時間電腦上顯示離線，醒來後接著做。這時用的是電腦的金鑰，手機自己的 KT 還是用它自己的。一次只能替一台電腦工作。

**用手機叫醒生物。** 開始充電、拔掉充電線、碰一下 NFC 貼紙，App 都會告訴它打開過的每一個 KT，叫醒在等這件事的[生物](creatures.md)和 [Gems](gems.md)。

- **NFC 貼紙（實驗功能）**：「設定」→ **手機與遠端** → **寫入 NFC 貼紙**，把名稱寫到可寫入的貼紙上，例如 NTAG213。手機解鎖後碰一下就行，也可以順便打開一段對話。貼紙上只有名稱，所以另一支裝了 App 的手機也能用同一張。
- **充電**：手機上有 KT 在跑，或手機正在替電腦工作時，馬上就會通知；其他時候要等 Android 啟動 App，會晚幾分鐘。在那幾分鐘內拔掉，就不會知道。
- 一小時內送不到的就不送了。

### 放到主畫面

把 KT 加到手機或平板的主畫面，打開就沒有瀏覽器的網址列：

- **iPhone、iPad**：在 Safari 按**分享**，再按**加入主畫面**。主畫面上的 KT 算另一台裝置，第一次打開會問代碼：在電腦上按**顯示 QR code**，輸入那八個字。要收 KT 的通知也得用這個方式。
- **Android**：在 Chrome 的選單按**加到主畫面**。它沿用 Chrome 已經配好的對。

請用[固定網址](#連線方式)或在家中網路做。臨時網址每次開都不一樣，圖示之後就打不開了。

### KT 關著時的通知

生物在等你回答、你交代的一輪做完、[Gems](gems.md) 有結果，或有人[送你副本](give-a-copy.md)時，就算網頁關著、手機鎖著，手機也能通知你。在那支手機上打開「設定」→ **通知**，打開 **KT 關著時也通知**；按**試試看**馬上發一則。**回覆完成時**、**Gems 有結果時**，以及伺服器上有其他帳號時的**有人送你副本時**，可以各自關掉。點通知會打開那個問題。用瀏覽器時要進 KT 回答；用 [Android App](#android-app) 可以直接在通知上回答。

- Android App 不需要 `https`，家中網路也行。用瀏覽器的話，網頁必須用 `https` 網址：你在 Cloudflare 上的網域、ngrok，或你自己的 proxy。在跑 KT 的那台電腦上，瀏覽器不需要。家中網路沒有 `https`，從那裡進來的手機收不到通知，頁面上會說。臨時網址在下次重開前能用，之後點通知就打不開了。
- iPhone 和 iPad（iOS 16.4 以上）只有[主畫面上](#放到主畫面)的 KT 能用：請從那裡打開。
- 在一台裝置上回答後，其他裝置上的通知會消失。KT 正開在你眼前的那台不會收到。有人正在別台裝置上看著的問題，要等他沒回答就離開才發。
- 瀏覽器在推送服務上的網址變了，會自己告訴 KT，沒開網頁也一樣。
- 好幾個伺服器用同一個 KT 資料夾（例如桌面版和 `kt serve`）時，每件事裝置只收一次通知，不管發生在哪一個。點下去打開的是你開通知時用的那個伺服器：新內容在那裡就看得到，問題則要等那段對話沒開在別的伺服器上才能回答。
- 關掉、移除（任何一台裝置的同一頁都能移除）、在那裡登出，或解除配對之後，那台裝置就什麼都收不到了。

**別人看得到什麼。** 你打開之前，KT 不會傳任何東西給推送服務。打開之後，每則通知都經過瀏覽器廠商的推送服務：Chrome 是 Google，Firefox 是 Mozilla，Safari 是 Apple，Edge 是 Microsoft。Android App 走的也是 Google；手機沒有 Google 服務的話，裝了 [ntfy](https://ntfy.sh) 這類支援 UnifiedPush 的 App 就由它送。KT 跑在手機上時，通知不會離開手機。推送服務看得到你電腦的網路位址、訊息給哪個訂閱、什麼時候送、大概多長。內容它讀不到：內容是替你的瀏覽器加密的（Web Push，RFC 8291）。KT 用專案的網址當寄件者，裡面沒有任何你的資料。金鑰和裝置清單放在[設定資料夾](settings.md)的 `push` 裡。

## 連線方式

| 方式 | 網址 | 加密 |
|---|---|---|
| 家中網路 | `http://<電腦的位址>:8031` | 沒有 |
| Cloudflare 臨時網址（實驗功能） | `https://<隨機的字>.trycloudflare.com` | 有，到 Cloudflare 為止 |
| Cloudflare 上你自己的網域 | `https://<你取的名稱>` | 有，到 Cloudflare 為止 |
| ngrok | 你的 ngrok 帳號的固定網址 | 有，到 ngrok 為止 |

**家中網路**給同一個 Wi-Fi 或有線網路上的裝置用。連線沒加密：同一個網路上的其他人可能看到內容、複製配對資訊。只在你信任的網路用。手機連不到電腦的話，確認電腦的防火牆允許 Python 在私人網路上接受連線。

**Cloudflare 臨時網址**在哪都能用，不用帳號。終端機裡是 `kt serve tunnel --way cloudflare-quick`。

- 需要 Cloudflare 的程式 `cloudflared`。KT 會從 Cloudflare 在 GitHub 的發行頁下載（20 到 56 MB），指紋和公布的一樣才啟動。你自己裝的 `cloudflared` 會直接用。
- 每次都是新網址。關掉、KT 重新啟動或 `cloudflared` 結束時網址就失效，裝置要重新配對。沒人用的時候不會自己關。
- 所有內容都經過 Cloudflare，它看得到。
- Cloudflare 提供這種網址是給測試用的，不保證一直能用，同時最多 200 個請求，並適用[它的條款](https://www.cloudflare.com/website-terms/)。

**Cloudflare 上你自己的網域**網址不會變，配對過的裝置不用重配。需要 Cloudflare 帳號（免費的就行），你的網域由它管理，也需要上面說的 `cloudflared`。終端機裡是 `kt serve tunnel --way cloudflare-fixed`。

1. 按**設定**，再按**登入**。電腦的瀏覽器打開 Cloudflare 的頁面，在那裡選你的網域。`cloudflared` 把登入資料存在你使用者資料夾的 `.cloudflared`；本來就有的登入資料直接用。
2. 輸入一個還沒用過的名稱，例如 `kt.example.com`。KT 在你帳號裡建 tunnel 和 DNS 記錄，不會蓋掉已經有的記錄。

**ngrok** 的網址也不會變。請自己[裝 ngrok](https://ngrok.com/download)，KT 不會下載它。終端機裡是 `kt serve tunnel --way ngrok`。

1. 按**設定**，貼上[你帳號的金鑰](https://dashboard.ngrok.com/get-started/your-authtoken)。KT 存在設定資料夾，不會再顯示。
2. 網址留空就用帳號的免費網址，也可以填付費方案的網址。

ngrok 免費方案每月有上限（20,000 個請求和 1 GB），第一次打開前會先顯示提醒頁。

兩種固定網址都一樣：

- 原本開著的網址，KT 啟動時和連線斷掉後會自己再打開；按**關閉**就不會。
- `kt mcp-serve` 也開著同一個網址時，兩邊都會說明，見[兩個程式用同一個網址](mcp-server.md#兩個程式用同一個網址)。
- 兩個 KT 伺服器共用一個設定資料夾時，只有一個打開這個網址；它停了由另一個接手。
- 所有內容都經過那家公司，它看得到。
- **重新設定**（`kt serve tunnel forget <way>`）關掉網址，把它的設定和裝置從 KT 移除。tunnel 和 DNS 記錄留在你的 Cloudflare 帳號，登入資料留在 `.cloudflared`。KT 下次會再用同一個 tunnel，不需要的東西請到那裡刪。

## 配對過的裝置能做什麼

你在電腦上能做的全部：終端機、API key、帳號、MCP 伺服器、更新、這個開關本身，以及允許新裝置。所以只允許你願意把鍵盤交給它的裝置。

裝置如果關掉自己正在用的網址，或改用別的方式，就會斷線，直到有人再開。網址關著時，還開著的頁面會說；只是連線斷了的話會自己接回去。

KT 有[使用者帳號](authentication.md)時，先配對，再登入。

每個有帳號的人都能帶自己的手機進來：管理員開著網址時，「設定」→ **手機與遠端**顯示代碼和網址，自己核對數字後允許，移除也在那裡。手機能做的就是登入的那個帳號能做的；開、關和設定網址仍然只有管理員能做。沒有開著的網址時，顯示頁面自己的網址，同一個網路裡能用。

## 已配對的裝置

清單列出每台裝置和它上次使用的時間。**移除**讓它立刻斷線。裝置會一直保持配對到你移除為止；90 天沒用的會標出來。在裝置上按「設定」→ **手機與遠端** → **解除配對**效果一樣。

## 讓 agent 使用這台電腦

ChatGPT、Claude、Claude Code 和其他支援 MCP 的 agent，都能在這台電腦的資料夾裡工作：讀寫檔案、跑指令。全部在「設定」→ **手機與遠端** → **agent** 做，不用終端機。

1. 選一個或幾個資料夾。agent 跑的指令也碰得到電腦其他地方；資料夾是它工作的位置，不是圍牆。
2. 選 agent 怎麼連到這台電腦，也就是[連線方式](#連線方式)裡能從網際網路連進來的幾種。這裡沒有家中網路，因為登入需要加密的網址。
3. 按**開啟**。頁面顯示網址，以及 ChatGPT、Claude 等 agent 要做的步驟。
4. agent 打開一個有數字的頁面，電腦也顯示同一個數字問你，按**數字相同，允許**。每個 agent 只要一次。

按**開啟**或**顯示步驟**後 15 分鐘內，詢問會自己跳出來；之後列在同一頁。一個請求最多等十分鐘。

| agent | 怎麼進來 |
|---|---|
| ChatGPT、claude.ai | 照頁面上的步驟貼網址，再按允許 |
| Claude Code | `claude mcp add --transport http kt <網址>`，再用 `/mcp` 登入 |
| 不會登入的 agent | **其他 → 產生網址**：專用、帶鑰匙的網址。拿到這個網址的人就進得來 |

你的帳號要能加自訂伺服器：

- ChatGPT：[商務、企業和教育方案](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta)確定能用；商務方案要由管理員或擁有者加。其他方案 OpenAI 沒寫：到 `chatgpt.com/plugins` 按 **+**，沒有 **Add custom MCP server** 就代表你的帳號還不能用。不用去設定裡找開發者模式，這裡用不到。
- Claude：[每個方案都行，免費方案限一個](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)。Team 和 Enterprise 要擁有者先加。

**臨時網址**每次都不同。KT 結束或連線斷掉後，要到 ChatGPT 或 Claude 裡移除 KT、用新網址重新加，再允許一次。用自己的網域或 ngrok 的話，重啟後自己再打開，不會再問。

**OpenAI 的 tunnel**只給 ChatGPT 用，沒有公開網址。這是實驗功能：用 OpenAI 的程式和替身服務試過，還沒用真的帳號試。

1. 在 OpenAI 平台建一條 [tunnel](https://platform.openai.com/settings/organization/tunnels)，和一把有 tunnel **Read**、**Use** 權限的[金鑰](https://platform.openai.com/settings/organization/api-keys)。
2. 下載 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 解壓縮。KT 不會替你下載。Mac 上先在終端機跑一次：macOS 可能要你先允許它。
3. 選 **OpenAI 的 tunnel**，填 tunnel ID、金鑰和程式位置。KT 把金鑰存在設定資料夾，不會再顯示。接著按**開啟**。
4. 在 ChatGPT 的 **Connection** 選 **Tunnel**，不用貼網址。

這裡沒有登入，所以也不會問：在 OpenAI 能用這條 tunnel 的人就進得來。ChatGPT 和其他 agent 一樣有自己的一列；**移除**也會關掉 tunnel。頁面和 `kt mcp-serve` 請各用一條 tunnel：共用一條時，OpenAI 可能把請求送到[任何一邊](mcp-server.md#兩個程式用同一個網址)，兩邊都會說。

每個允許過的 agent 各一列，看得到上次使用時間。**詳情**列出 KT 啟動以來最近 50 次呼叫，還有兩個開關：

| 開關 | agent 拿到什麼 |
|---|---|
| **使用螢幕** | 在[電腦操作](computer-use.md)選的位置有自己的桌面 |
| **管理 KT** | 整個 KT，跟管理 KT 的[共生者](symbionts.md)一樣：對話、生物和它們的問題 |

改了之後，要在 ChatGPT 或 Claude 裡重新整理 KT 的工具，它們不會自己看。**移除**立刻把一個 agent 擋在外面、結束它啟動的指令、刪掉那些指令的結果，要再允許才回得來。**關閉**對所有 agent 這樣做。

每個 agent 只看得到自己指令的結果。別的 agent 的指令，只看得到現在正在跑的，看不到輸出；被擋到時可以停掉它。用同一把金鑰的腳本算同一個 agent。

手機和 agent 分開：兩邊各自開關。可以用同一種連線方式、共用網址，也可以各用各的。agent 碰不到 KT 自己的頁面；只開給 agent 的網址，配對過的手機也進不來。

[`kt mcp-serve`](mcp-server.md) 在終端機裡做同樣的事，不用 KT 伺服器。兩邊用同一份資料夾清單，也可以同時開，各有自己的網址；同一個固定網址由先開的那個用。

## 其他 KohakuTerrarium 的網頁

一個 KT 的網頁可以用另一個 KT：在它的伺服器清單按**新增伺服器**。如果網頁來自網際網路（例如 `https://kt.example.com`），而你要加的 KT 沒設登入，那個 KT 要你允許這個網頁後才回應。不然你打開的任何網站都能用你的電腦。自己網路上的網頁什麼都不用做。

1. 在要被使用的那台 KT 的電腦上打開「設定」→ **手機與遠端**，在**允許另一個網頁**按**顯示代碼**（終端機裡是 `kt serve tunnel page`）。
2. 在另一個網頁上把這個 KT 加成伺服器，輸入代碼。
3. 電腦會問要不要允許這個網站。核對數字後按允許。

輸入另一個網頁的網址（`kt serve tunnel page https://kt.example.com`）的話，還會拿到一個已經填好代碼的連結；其他裝置連得到這個 KT 時，也有 QR code。

代碼有效 5 分鐘，只能給一個網頁用。網站沒辦法自己讓電腦跳出詢問，一定要有代碼。允許的範圍只有那個瀏覽器裡的那個網站，它列在**已配對的裝置**裡，按**移除**立刻斷線。它能做的事和配對過的裝置一樣。

桌面應用程式沒有這種代碼：它只回應自己的視窗。

設了[host token 或必須登入的帳號](authentication.md)，或按過**我已自行保護**之後，網頁都不用代碼。

## 怎麼保護

- 網址通到一個獨立的連接埠，每個請求都先檢查。KT 自己的連接埠不對外開放。
- 沒配對的裝置不管要哪個路徑，都只拿到配對頁面。
- 顯示 QR code 前，KT 像陌生人一樣連自己的網址，之後每 30 分鐘再試一次。進得去的話就把網址關掉。
- KT 只存裝置密鑰的雜湊值。

## 前面再加一道 Cloudflare 登入

用自己網域時，可以讓 Cloudflare 先要求登入才看得到 KT（Cloudflare Access，屬於 Zero Trust）。這不是必要的：KT 自己就會檢查每個請求。

1. 先在 KT 打開這個網址。
2. 到 [dash.cloudflare.com](https://dash.cloudflare.com) 打開 **Zero Trust**。第一次要取團隊名稱並選方案；免費方案也會要你填付款資料，但不收費。
3. **Access controls → Applications → Create new application → Self-hosted and private → Add public hostname**，選 KT 的網址。
4. 加一條規則，動作選 **Allow**，對象選 **Emails**，填你自己的信箱。
5. 也要給 agent 用的話，再打開這個應用程式：**Edit → Destinations → Manage public paths**，加入 `/agents/*` 和 `/.well-known/*`。這些路徑只由 KT 檢查；有數字的那個頁面仍在登入後面。

KT 檢查自己的網址時認得 Cloudflare 的登入，會讓網址繼續開著。

## 自己架的 tunnel

沒設登入時，KT 拒絕經由 tunnel（例如你自己跑的 `cloudflared` 或 `ngrok`）或公開網域名稱來的請求。這不能代替登入：要讓別人連得到，請先設登入，不然知道網址的人就能用你的電腦。見[來自網際網路的請求](authentication.md#來自網際網路的請求)。

如果你的 tunnel 或 proxy 本來就會檢查誰能進來，請在這種請求被拒絕後，到電腦上的「設定」→ **手機與遠端**按**我已自行保護**。沒有螢幕的伺服器用 `kt serve tunnel allow-public`。按**改回拒絕**復原。
