---
title: 安裝和設定的各種方法
summary: 安裝 KohakuTerrarium 的每一種方法、第一次設定會找什麼和問什麼、幾堂短課，以及 KT 打不開時怎麼辦。
tags:
  - guides
  - install
  - setup
---

# 安裝和設定的各種方法

最快的做法在[快速開始](getting-started.md)。這一頁是其他方法，以及出問題時怎麼辦。

## 該選哪一種

| 你想要 | 用這個 |
|---|---|
| 有視窗、有圖示、自動更新 | [下載頁](https://terrarium.kohaku-lab.org/download)上的桌面應用程式。[桌面應用程式](desktop-app.md) |
| 終端機，加上瀏覽器裡的網頁 | [一行指令](terminal-commands.md#用一行指令安裝) |
| 跟系統一起更新 | apt、dnf、Homebrew、winget。[套件管理工具](package-managers.md) |
| 在自己的 Python 程式裡用 KT | [pip](#用-pip-安裝) |
| 把 KT 放在伺服器上 | [用伺服器提供 KT](serving.md)、[Docker](deployment-docker.md) |
| 直接在手機上跑 KT | [Android App](use-from-outside.md#android-app) |

一行指令安裝不需要系統管理員權限，也不需要 Python。下載約 150 MB，占硬碟約 600 MB。有 Linux x64 和 arm64（glibc 2.28 以上：Debian 10、Ubuntu 20.04、RHEL 8 或更新）、
Apple 晶片的 macOS、Windows x64 的版本。其他平台（包括 Alpine）請用 pip。

在 proxy 後面或公司網路裡：見[公司與學校網路](company-networks.md)。下載很慢或連不上（例如在中國大陸）：見[下載不動時](downloads.md)。

## 用 pip 安裝

想把 KohakuTerrarium 當 Python 函式庫用，或本來就自己管理環境，就用 pip 裝進虛擬環境。只測試過 Python 3.12 以上；用 3.15 的話，請裝 3.15.2 以上，更早的版本可能讓 KT 啟動時出錯。現在的 Linux 發行版不允許在虛擬環境外 `pip install`。

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# 選用附加：pip install "kohakuterrarium[full]"；kt 打開的終端機介面："kohakuterrarium[ktui]"
```

裝完就有 `kt` 指令，確認一下：

```bash
kt --version
```

## 從原始碼安裝

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

想用 `kt web` 或 `kt app` 提供網頁，要先 build 一次：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

沒 build 的話，這兩個都打不開。

## `kt setup` 會找什麼、問什麼

它先列出在你電腦上找到的東西：

- Codex CLI 的 ChatGPT 登入、Grok 的登入、已經登入的 Claude Code 或 Google Antigravity，
- 環境變數裡的金鑰，
- 正在跑的模型伺服器，例如 Ollama、LM Studio、vLLM、llama.cpp 或 Rapid-MLX。

接著是你可以用的訂閱（ChatGPT、Claude Code、Google Antigravity、Grok）、OpenRouter、貼上金鑰，以及填自己的模型伺服器或其他供應商的網址。

它會送一個很短的請求，看模型是不是真的回話，有回話才把設定全部存起來。然後問你生物改東西前要不要先問你、要用現成的生物還是自己做一隻，第一段對話就開始了。

其他程式的登入，要你選了它或它的模型，KT 才會去讀；`kt setup --forget` 可以收回。選了 Codex CLI 的登入，它仍然放在 CLI 自己的檔案裡，KT 會在那裡幫兩邊維持有效。

KT 推薦的套件也列在旁邊：`kt-biome` 是現成的生物和團隊（應用程式裡已經附了）；電腦上有 Claude Code 或 Google Antigravity 時，還有 `kt-claude-code` 或 `kt-agy`。
之後實驗室頁和終端機介面的一行字會提醒你還缺哪些，直到你裝好或按**不用了**。要自己裝：`kt install @kt-biome`，再打 `kt list`。

## 第一次打開網頁

網頁、桌面應用程式和終端機介面會先問你想要什麼：一隻跟你一起做事的生物，或一隻自己幫你顧東西的 [Gems](gems.md)。那一種需要的東西，走到那一步才問：沒有模型時才問模型，做生物時才問它改東西前要不要先問你。
路上要裝的東西，離開頁面後還是會繼續裝。接上模型之後就是平常的開始頁，上面列著幾種開始的方式，可以關掉。

按**一步一步帶我做**，KT 會帶你走完其中一種方式：ChatGPT 訂閱、Claude Code 或 Google Antigravity（從安裝開始）、OpenRouter 金鑰，或其他供應商。有帳號功能的伺服器只有管理員能做設定，其他人會看到主機還沒準備好。

在自己跑 KT 的手機上，Claude Code 和 Antigravity 可以[裝在手機上](connect-agents.md#在-android-app-裡不用電腦)。Grok 要在電腦上跑：按**連接電腦上的 KT**，就會打開連過去的方式。

之後想改答案：

| 答案 | 在哪裡改 |
|---|---|
| 供應商 | 「設定」→ **供應商** |
| 預設模型 | 「設定」→ **模型** |
| 生物要不要先問你 | 「設定」→ **行為** |

## 短課和示範

沒有帳號的話，選清單最後面的示範：在練習資料夾裡上五堂短課，回答是事先寫好的。想用自己的模型上同樣的課：「設定」→ **認識 KT**，或打 `kt setup --tutorial`。上完課後，只要你開一段自己的對話，練習那段就會自己結束，紀錄留在歷史裡。

每個頁面在你第一次需要時會自己說明。Studio 會先問你要不要帶你養出第一隻生物，還是自己逛逛。你第一次打開有關係圖的對話、有第二隻生物後的頻道、畫布、資源庫，
以及設定裡的「電腦」、「手機與遠端」和「電腦和瀏覽器」時，頁面會框出該按哪裡，三到五步，做的都是真的操作。按**略過**、按 `Esc`，或直接去做別的事，它就結束了，
之後不會自己再跳出來，換裝置也一樣。按頁面上的燈泡可以再看一次，全部都在「設定」→ **認識 KT**。本來就有對話的人只會看到燈泡。

## 出問題的時候

電腦上有 Claude Code、Codex 或 Antigravity 的話，可以讓它來找原因：[`kt triage`](../reference/cli.md#kt-triage) 會啟動它，並告訴它你這個 KT 的狀況。KT 本身啟動不了時也能用。

- **KT 說安裝的檔案缺了一部分，或彼此不相容。** 更新中途被打斷，或其他套件改了 KT 用的函式庫。照它印出的指令執行，對話紀錄和設定都會保留。`kt doctor` 會列出所有問題。
- **搬過資料夾，或更新中途被打斷後，找不到 `kt`，或它說找不到自己的 Python。** 這時 KT 完全跑不起來，照原本的方式重新安裝，例如 `<資料夾>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 是 `<資料夾>\Scripts\python.exe`）。
- **更新後沒變化：`kt --version` 還是舊版。** `PATH` 上有另一個 KT 排在前面，例如應用程式裝的排在 pip 裝的前面。`kt --version` 會列出全部，以及各自怎麼移除。
- **用一行指令裝好了，`kt` 啟動的卻還是舊的。** 舊的那一個排在 `PATH` 前面，常見的是 conda 裡用 pip 裝的。`~/.local/bin/kt shims check` 會說出它在哪裡、用什麼指令移除（Windows 是 `& "$env:LOCALAPPDATA\KohakuTerrarium\bin\kt.cmd" shims check`）。
- **`kt login codex` 沒有打開瀏覽器。** 在同一台電腦的瀏覽器打開 CLI 印出的網址，或改用 `kt login codex --device-auth`，在任何裝置上輸入代碼。瀏覽器會跳回這台電腦的 1455 或 1457 埠；兩個都被占用時，KT 會自動改用代碼。
- **`kt web` 說找不到 `web_dist`。** 網頁還沒 build。執行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。從 PyPI 用 pip 裝的已經附好了。
- **寫入 `~/.kohakuterrarium/` 時出現 `Permission denied`。** KT 第一次執行時會建立這個資料夾。如果它已經存在、但屬於別的使用者（常見於用過 `sudo pip install` 之後），改回你自己的：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 說 "no model set"。** 還沒接上模型。執行 `kt setup` 或 `kt model default <name>`，或傳入 `--llm <name>`。
- **生物說沒有可用的模型，或你沒有登入 Codex。** 設好金鑰或執行 `kt login codex`，再送一次訊息：已經開著的對話會直接用上，內容也還在。
- **Claude Code 或 Antigravity 要你登入。** KT 沒辦法替你登入。在生物工作的那台電腦開終端機，打訊息裡寫的指令（`claude auth login`、`agy login`），再回聊天裡繼續。1.5.28 之前的 agy 要改打 `agy acp --login`。手機 App 裡：「設定」→ **Claude Code、Codex、agy…** → **在團隊裡工作**，打開那一列按**登入**。
- **方案的用量用完了。** 6 小時內會恢復的話，生物會等，之後自己接著做。要更久的話，訊息裡會寫什麼時候恢復；在那之前可以換模型。
- **不確定模型能不能用。** `kt doctor` 檢查有沒有登入或金鑰；`kt doctor --ping` 會用它們實際問模型一次。
- **`kt app` 說需要 pywebview。** 照它印出的指令裝。Linux 上的視窗還需要[系統的 webview](desktop-app.md#linux-上的-kt-app)，沒有的話 `kt app` 改用瀏覽器打開。`kt web` 兩個都不需要。

## 延伸閱讀

- [模型與金鑰](models-and-keys.md)
- [應用程式更新](app-update.md)
- [命令列參考](../reference/cli.md)：所有指令與選項。
