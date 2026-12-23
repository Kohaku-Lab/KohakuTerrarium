---
title: 在外面使用
summary: 用手機或平板使用電腦上的 KT。開關會打開一個有檢查的入口，掃描 QR code 配對裝置，並在電腦上允許它。
tags:
  - guides
  - deployment
  - mobile
---

# 在外面使用

電腦上的開關會為其他裝置打開一個網址。用手機掃描 QR code、核對數字，再允許手機。整個過程不需要密碼。

這個開關預設是關閉的。KT 重新啟動後，只有原本開著的[固定網址](#連線方式)會自動再開啟。

## 開啟

1. 在電腦上打開 **設定 → 在外面使用**，按 **家中網路** 旁的 **開啟**。KT 會先確認沒有配對就進不來，再顯示 QR code。
2. 用手機的相機掃描 QR code，手機會顯示一組數字。
3. 電腦會詢問是否允許這支手機。核對數字後按允許。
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
```

KT 必須正在執行（`kt serve start` 或桌面應用程式）。KT 需要登入時這些指令也能用：它們使用設定資料夾中只有你能讀取的金鑰檔。

QR code 的有效時間是 5 分鐘，只能用於一台裝置。輸入錯誤五次後就會失效。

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

- 需要 Cloudflare 的程式 `cloudflared`。KT 會先詢問，才從 Cloudflare 在 GitHub 上的發行頁下載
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

ngrok 的免費方案每月有上限（20,000 個請求和 1 GB），第一次開啟前會先顯示提醒頁。如果 `kt mcp-serve` 已經在用同一個 ngrok 網址，兩者只能開一個。

兩種固定網址都一樣：

- 原本開著的網址，在 KT 啟動時和連線中斷後會自動再開啟，按 **關閉** 就不會。
- 兩個 KT 伺服器共用同一個設定資料夾時，只有一個會開啟這個網址；它停止後由另一個接手。
- 所有內容都會經過該公司，它看得到。
- **重新設定**（`kt serve tunnel forget <way>`）會關閉網址，並從 KT 移除它的設定和裝置。通道和 DNS 記錄會留在你的 Cloudflare 帳號，登入資料會留在 `.cloudflared`。KT 下次會再使用同一個通道，不再需要的東西請在那裡刪除。

## 配對過的裝置能做什麼

你在電腦上能做的所有事：終端機、API key、帳號、MCP 伺服器、更新，以及這個開關本身。只有一件事要在電腦上做：允許新裝置。所以請只允許你願意把鍵盤交給它的裝置。

裝置如果關閉自己正在用的網址，或改用其他方式，就會斷線，直到有人再開啟。

如果 KT 有[使用者帳戶](authentication.md)，會先配對，再登入。

## 已配對的裝置

清單會顯示每台裝置，以及它上次使用的時間。**移除** 會讓它立刻斷線。裝置會一直保持配對，直到你移除它；90 天沒有使用的會標示出來。在裝置上使用 **設定 → 在外面使用 → 解除配對** 也有相同效果。

## 如何保護

- 網址通往一個獨立的連接埠，每個請求都會先檢查。KT 自己的連接埠不會對外開放。
- 沒有配對的裝置不管要求哪個路徑，都只會得到配對頁面。
- 顯示 QR code 前，KT 會像陌生人一樣連到自己的網址，之後每 30 分鐘再試一次。如果進得去，就會關閉網址。
- KT 只儲存裝置密鑰的雜湊值。

## 自己架設的通道

沒有設定登入時，KT 會拒絕從網際網路來的請求，例如經由你自己執行的 `cloudflared` 或 `ngrok`。否則任何知道網址的人都能使用你的電腦。請見[來自網際網路的請求](authentication.md#來自網際網路的請求)。

如果你的通道或代理已經會檢查誰能進來，請在這種請求被拒絕後，到電腦上的 **設定 → 在外面使用** 按 **我自己有擋**。沒有螢幕的伺服器請執行 `kt serve tunnel allow-public`。按 **改回拒絕** 就會復原。
