# KohakuTerrarium 3.0.2

[English](en.md) · [简体中文](zh-CN.md)

這一版是 [3.0.1](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.1) 之後的小修正。下載下面的檔案，或用[網站](https://terrarium.kohaku-lab.org)上的那一行指令安裝。

## 新功能

- 自己加的 `codex` 類型供應商，現在也能接其他畫圖模型，例如 `gemini-nano-banana-3`：到**設定** → **模型** → **畫圖用的模型**加一個，再選呼叫方式（OpenAI 圖片、Gemini 或 Codex）。同一個網址和金鑰，對話和畫圖都能用（#861）。[指南](../../../docs/zh-TW/guides/models-and-keys.md#畫圖用的模型)
- 生物用 `edit` 和 `multi_edit` 改檔案的一部分時，不用先讀一遍，省下一步。用 `write` 整個蓋掉檔案時，還是要先讀過。
- KT 出問題時，`kt triage` 會啟動你電腦上的 Claude Code、Codex 或 Antigravity，並告訴它你這個 KT 的狀況。它會和你一起找原因，要動手修或回報 issue 之前都會先問你。KT 本身啟動不了時也能用（#873）。[說明](../../../docs/zh-TW/reference/cli.md#kt-triage)

## 修正

### 網頁和桌面版 app

- 聊天裡的工具呼叫和思考，從第一個開始就收成一行。這一行會寫出正在跑什麼、哪裡出錯，點開看得到全部。
- KT 一跑起來，系統匣選單就會顯示執行中，文字跟著 app 的語言；太長的對話標題會截短。
- 在觸控螢幕上，按過的按鈕不會再一直灰著。
- KT 的簡體中文請母語讀者讀過、潤飾過了（#874）。

### 團隊、套件和生物

- 重新啟動後，團隊的頻道順序不變；改了名的頻道也留在原本的位置。
- 移除用 `-e` 安裝的套件時，資源庫和 `kt uninstall` 會告訴你它的資料夾會留著，以及在哪裡。
- Windows 上移除這類套件時，如果別的程式正佔著它的連結，KT 會等一下。
- kt-agy 0.1.7 預設改用 `gemini-helium`，謝謝 @hulyhulyhuly（[kt-agy#6](https://github.com/Kohaku-Lab/kt-agy/pull/6)）。

### Gems

- **記得以前的事**只在有新的事傳到 Gems 時才用 token；KT 知道同一個服務有小模型時就用它，設定裡也會寫用的是哪個模型。

### 終端機

- 連線斷一下再接回來後，ktui 顯示的生物、頻道、名稱和回答都是最新的；中斷的回覆接著寫時，也不會多出一個空格。

## 感謝

謝謝 @172908710 回報 #861，還幫忙潤飾了簡體中文（#874）。謝謝 @felix920506 提出 #864，並做出 `kt triage`（#873）。
