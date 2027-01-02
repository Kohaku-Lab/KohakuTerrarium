# KohakuTerrarium 3.0.10

[English](en.md) · [简体中文](zh-CN.md)

這是一個小版本，在 [3.0.9](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.9) 之後修正了八個問題。下載下面的檔案，或用[網站](https://terrarium.kohaku-lab.org)上的那一行指令安裝。

感謝 @wfjsw 把桌面 app 的問題回報得很清楚（#911）。

## 修正

- 朝目標工作的生物（`/goal` 或 Drive），以前每次執行只會拿到目標的前 240 個字元、最多六項完成條件，設下的限制則一項也拿不到。現在每次都會拿到完整的目標。
- 在桌面 app 裡按滑鼠側鍵，或在 Windows 上按 `Alt+←`，會退回「正在啟動 KohakuTerrarium…」那一頁，視窗就停在那裡。現在會留在 KT 裡（#911）。
- 在 Windows 上，用到 KT 的 Python 程式如果從另一個程式接收輸入，第一輪可能會卡住。現在能正常跑完。
- 桌面和手機 app 內附的 kt-biome 更新到 4.2.3。團隊 `adaptive_team` 會照帶頭那隻的需要增加成員，以前到五隻就停了。
- 模型放在回答下面的按鈕，按下去會送出模型寫好的一段話，內容可能比按鈕上的字還多。現在滑鼠移到按鈕上，就能先看到整段。
- 用 Grok 帳號登入時，xAI 提供的模型清單少了思考強度，還會列出 xAI 隱藏的模型，有些寫法甚至整份讀不了。現在會完整讀取，Grok 出了新模型會自己出現，也能選思考強度。KT 內建的 Grok 模型也可以選思考強度了。
- Google 的 Antigravity CLI 換了新的登入方式 `agy login`。用它登入之後，再打 KT 原本叫你打的指令，會被 agy 拒絕。現在 KT 寫的是新指令，手機 app 也改用它。搭配套件 kt-agy 0.1.9，在沒有系統鑰匙圈（keyring）的地方，例如 Android、WSL、容器裡或透過 SSH 連線時，生物也找得到這個登入。
- 套件剛出新版的一小時內，`kt update` 和頁面上的更新都會說「已是最新」。現在按更新或安裝時，會直接向市集問當下最新的版本。
