# KohakuTerrarium 3.0.0rc1

[English](en.md) · [简体中文](zh-CN.md)

3.0 的候選版，給想在正式發布前先用，或想替它做點東西的人。到目前為止，它只在少數幾台電腦上跑過。
如果你的工作離不開 KT，又沒有時間處理突發狀況，請先留在
[2.2.7](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v2.2.7)，等 3.0 發布。

- [3.0 有什麼新東西](../v3.0.0/zh-TW.md)，以及從 2.2 更新前要知道的事
- [還沒有在真實環境試過的](../v3.0.0/zh-TW.md#還沒有在真實環境試過的)

## 安裝

**先備份：** 關掉 KT，複製 `~/.kohakuterrarium` 資料夾。[備份](../../../docs/zh-TW/guides/back-up-and-move.md)

- **桌面應用程式和一行指令的安裝：** 下載下面的檔案，或用[下載頁](https://terrarium.kohaku-lab.org/zh-TW/download)的一行指令，直接裝在 2.2.7 上面。對話、設定和套件都會留著。KT 會通知你下一個候選版，再來是 3.0.0；換到 3.0.0 之後，就只收到正式版。
- **pip：** 在虛擬環境裡執行 `pip install "kohakuterrarium[ktui]==3.0.0rc1"`。
- **Docker：** 標籤是 `3.0.0rc1`。`latest` 還是 2.2.7。
- **VS Code：** 下面的 `.vsix` 檔，用 `Extensions: Install from VSIX...` 安裝。
- **Android：** 下面的 `.apk` 檔。還沒有人在真的手機上試過。

apt、dnf、Homebrew、winget 和 VS Code 商店，要等 3.0.0 或更晚。桌面應用程式的安裝檔寫的是 3.0.0，因為 Windows 和 macOS 沒有候選版這種編號；「設定 → 版本與更新」會寫你裝的是哪一個。

在 2.2.7 裡選了 `beta` 頻道的話，那裡也會通知你更新到 rc1；不過你會一直留在 `beta`，3.0 之後的候選版也會收到。

## 退回 2.2.7

- **桌面應用程式和一行指令的安裝：** 「設定 → 版本與更新 → **回復到 …**」，或執行 `kt self-update --rollback`。如果 `beta` 是你自己選的，先執行 `kt self-update --channel stable`，不然 2.2.7 又會通知你更新到 rc1。
- **之前沒有裝過 2.2.7：** `kt self-update --pin 2.2.7`。KT 會一直停在這一版，直到你執行 `kt self-update --pin=`。
- **pip：** `pip install "kohakuterrarium[ktui]==2.2.7"`。

2.2.7 打開的舊對話，是你更新前的樣子：你在 3.0 接著做的每一段，都寫在旁邊的新檔案裡。在 3.0 做的內容，2.2.7 打不開；再更新之後就會回來。

## 想請你幫忙的事

1. **拿一段 2.2.7 的真實對話接著做**，最好是很長的，或有團隊的。東西都還在嗎？
2. **照平常的方式用幾天**，有下一個候選版時，從 KT 裡面更新。
3. **從還沒有人試過的清單裡挑一項試試**，如果你剛好有需要的東西。
4. **如果你在中國大陸：** 告訴我們安裝、更新和下載套件順不順利、快不快。GitHub 或 PyPI 連不上時，KT 會自己換一個地方下載，但還沒有人在中國大陸試過。桌面應用程式的安裝檔仍然從 GitHub 下載，所以請用一行指令安裝。`kt doctor` 會測量各個來源有多快。
5. **做點東西：** 生物、工具、外掛或套件都好。[分享套件](../../../docs/zh-TW/tutorials/sharing-a-package.md)。替 2.2 寫過套件的話，請看[從 2.2 到 3.0](../../../docs/zh-TW/guides/from-2-to-3.md)。

**哪裡壞了，或看不懂？** 到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 告訴我們，或填[問題回報](https://github.com/Kohaku-Lab/KohakuTerrarium/issues/new?template=bug_report.yml)：你做了什麼、看到什麼，再附上 `kt doctor` 的第一行和打叉的那幾行。不要整份貼出來，裡面有你的使用者名稱和套件清單。送出截圖或對話檔案之前，先看看裡面有沒有金鑰或私人的內容。
