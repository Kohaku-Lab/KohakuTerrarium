---
title: 模型與金鑰
summary: 連接模型供應商、存放金鑰或登入、選擇預設模型，以及更換單一工作階段的模型。
tags:
  - guides
  - models
  - keys
---

# 模型與金鑰

生物需要模型，而多數模型需要金鑰或登入。這一頁說明怎麼連接供應商、選擇新生物使用的模型，以及更換現有生物的模型。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 連接第一個模型 | 設定 → **供應商** → **連接模型** | `/setup` | `kt setup` |
| 輸入金鑰 | 設定 → **供應商** | `ctrl+k` → **供應商** | `kt config key set <provider>` |
| 用訂閱登入 | 設定 → **供應商** | `/login <provider>` | `kt login codex` |
| 加入供應商，或自己的模型伺服器 | 設定 → **供應商** | `ctrl+k` → **供應商** | `kt config provider add` |
| 刪除供應商；每個地方都會問要不要連它的模型一起刪 | 設定 → **供應商** | `ctrl+k` → **供應商** | `kt config provider delete <name>` |
| 選擇[服務沒有回應時](#模型沒有回答時)怎麼做 | 設定 → **供應商** | `ctrl+k` → **供應商** → 那個供應商 | `kt config provider outage` |
| 新增模型 | 設定 → **模型** → **新增模型** | `ctrl+k` → **模型** | `kt config llm add` |
| 選擇預設模型 | 設定 → **模型** → **預設模型** | `ctrl+k` → **預設模型** | `kt model default <name>` |
| 更換執行中生物的模型 | 聊天裡的模型名稱 | `/model` | |
| 只這一次用別的模型啟動 | | | `kt-ui`、`kt run` 或 `kt resume` 加上 `--llm <name>` |
| 檢查能不能用 | | | `kt doctor`；`kt doctor --ping` 會送出一次真正的請求 |

啟用[帳號](authentication.md)時，只有管理員看得到「供應商」與「模型」。KT 有[多台機器](laboratory.md)時，「供應商」裡的 **管理位置** 決定你改的是哪一台的金鑰。

## 你手上有的是哪一種

### 訂閱

ChatGPT、Grok、Kimi Code、GLM Coding 與 OpenCode Go 都不用填位址。ChatGPT：`kt login codex`，或在「設定 → **供應商**」按**登入**。Grok：KT 使用 Grok CLI 的登入。其他幾家在自己的頁面給你金鑰，填在它的名字旁邊。Claude 與 Antigravity 透過套件 `kt-claude-code` 與 `kt-agy` 使用。訂閱還剩多少，在「設定 → **供應商**」。

### OpenRouter

一把金鑰就能用許多公司的模型。在**連接模型**裡到 OpenRouter 的頁面登入，KT 會自己拿到金鑰；也可以在 **OpenRouter** 那一列輸入金鑰。然後在「設定 → **模型** → **新增模型**」選模型。

### 有位址和金鑰的其他供應商

DeepSeek 與 Qwen 已經在供應商清單裡，直接輸入金鑰。其他的在「設定 → **供應商**」按**新增供應商**：

1. 取一個名字，填入供應商頁面上的 *base URL*。Kimi：`https://api.moonshot.ai/v1`；GLM：`https://api.z.ai/api/paas/v4`；Mistral：`https://api.mistral.ai/v1`；SiliconFlow：`https://api.siliconflow.com/v1`。類型保持 `openai`，除非供應商說這個位址是給 Anthropic 用戶端的。
2. 設定金鑰。KT 接著讀取模型清單，在供應商下面說明位址與金鑰對不對；按**測試**會再檢查一次。過程不會詢問模型，所以不花錢。位址只少了結尾（例如 `/v1`）時會自動補上。
3. 在「設定 → **模型**」新增模型。供應商沒有這個名稱的模型時，KT 會說出來，並列出最接近的幾個。

每家服務接受的內容不太一樣。KT 從第一次被拒絕學會，然後自己接著做。

### 自己電腦上的模型

先啟動伺服器；**連接模型**會自己找到這台電腦上的 Ollama、LM Studio、vLLM 與 llama.cpp。在別台電腦上的，請在那裡輸入位址，例如 `http://192.168.1.5:8000/v1`。

- **空間。** KT 建議 32,000 個 Token 以上的上下文。Ollama：`OLLAMA_CONTEXT_LENGTH=32768`；llama.cpp：`-c 32768`；LM Studio：載入模型時的上下文長度；vLLM：`--max-model-len`。KT 會向伺服器詢問實際有多少（Ollama 給的常常遠少於模型能用的），聊天裡也會說明。少於 100,000 個 Token 時，工具結果和說明會變短；空間很小時只帶最需要的工具，其餘的生物知道名字，用 `info` 就能取來。不需要設定。請求太長時，Ollama 不報錯就省略一部分，這時聊天裡會說明；長的文字放進檔案比較好。
- **工具。** 伺服器不讓某個模型使用工具時，KT 讓它用文字寫出呼叫，效果會差一些，聊天裡也會說明。llama.cpp：`--jinja`；vLLM：`--enable-auto-tool-choice`，加上模型的 `--tool-call-parser`；Ollama：選標有 *工具* 的模型。
- **載入。** 伺服器還在載入模型時，生物會等待，聊天裡也會說明。回答的第一個字最多等一小時。

## 生物使用哪個模型

依序採用第一個有設定的：

1. 以 `--llm` 指定，或在工作階段裡選的模型；
2. 生物[設定](configuration.md#怎麼換-model)裡的 `controller.llm`（或 `controller.model`）；
3. 預設模型。

在工作階段裡選模型只改那一隻生物；工作階段裡的其他生物與新的工作階段都不變。

模型寫成 `provider/name`，例如 `codex/gpt-6.2-sol`。`kt model list` 列出你有金鑰的供應商裡 KT 推薦的幾個，`kt model list --all` 列出全部。介面和 ktui 的清單也一樣：其他的在「更多」後面，搜尋能找到全部。已有後繼的模型仍可使用，旁邊寫著較新的。推理強度這類變體接在 `@` 後面：`anthropic/claude-opus-5.6@reasoning=xhigh`。

## 金鑰放在哪裡

| 內容 | 位置 |
|---|---|
| 金鑰 | `~/.kohakuterrarium/api_keys.yaml`，或[系統鑰匙圈](desktop-app.md#系統鑰匙圈中的-api-金鑰) |
| Codex 登入 | `~/.kohakuterrarium/codex-auth.json` |
| 模型、供應商、預設模型 | `~/.kohakuterrarium/llm_profiles.yaml` |

你存下的金鑰優先於環境變數裡的（例如 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`）。`kt config key list` 顯示哪些供應商已有金鑰。執行中的生物會在下一輪採用改過的金鑰。

## 模型沒有回答時

- **沒有設定模型。** 選一個預設模型，或以 `--llm` 啟動。
- **供應商拒絕了。** 聊天裡會說它拒絕什麼、怎麼處理，以及供應商的原話，旁邊有帶你過去的按鈕：設定裡的金鑰、登入或網址；額度用完時是帳號頁面；換一個模型；對話太長時則是壓縮。你的訊息會留著。處理好之後按**繼續**就會接著做（在終端機裡隨便寫一句），生物會立刻使用新的金鑰或網址。
- **別的服務拒絕了。** 網頁搜尋、MCP 伺服器、圖片工具，或寫壓縮摘要的模型，各有自己的金鑰與上限。那次呼叫的那一行會說哪裡不對；打開就看得到怎麼處理，也有按鈕帶你到設定裡對的地方。生物會略過它繼續做：聊天裡有一行說明哪個 MCP 伺服器用不了，或供應商拒絕了生物或子代理的哪張圖片。工具沒有金鑰也不會擋住啟動，`kt run --task` 也一樣：KT 會說是哪個工具，然後繼續。
- **服務停擺、過載或連不上。** 生物會等待，然後自己接著做：30 秒後，再來是 1、2、5 分鐘，之後每 10 分鐘，最多 20 次。聊天最後有一行說明何時再試，旁邊有**現在就試**、**更換模型**與**不再嘗試**（ktui 裡是 `alt+t`、`/model` 與 `alt+x`）。你送出的訊息會立刻處理，換了模型也會立刻問新的模型。子代理也一樣會等。放棄之後，按**繼續**就從那裡接著做。要不要等、等幾次、多快開始，在「設定 → **供應商**」的**服務沒有回應時**裡按供應商設定，或用 `kt config provider outage`；只針對一隻生物時寫在[它的設定](../reference/configuration.md#服務沒有回應時)裡。`kt run --task` 與從管線讀輸入時會立刻以錯誤結束，除非設了其中一項。
- **額度或配額用完。** 不會重試，除非供應商說 6 小時內會恢復。更晚的時間，例如每週額度的，會寫在錯誤裡。
- **不確定哪裡有問題。** `kt doctor` 檢查金鑰與登入；`kt doctor --ping` 送出一次真正的請求，供應商會計費。

## 延伸閱讀

- [設定](configuration.md)：瀏覽供應商的模型、透過 Codex 使用 GPT-6。
- [費用](cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [設定參考](../reference/configuration.md)：供應商與模型的每個欄位。
