# KohakuTerrarium 3.0.3

[English](en.md) · [简体中文](zh-CN.md)

這一版是 [3.0.2](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.2) 之後的小修正。下載下面的檔案，或用[網站](https://terrarium.kohaku-lab.org)上的那一行指令安裝。

## 新功能

- **設定** → **供應商**現在看得到你的 Claude Code 訂閱用了多少，跟 Codex 一樣。需要 kt-claude-code 0.4.17；其他套件也能做到同樣的事。
- 供應商的模型清單上方，會寫著這份清單是哪個程式列的，例如 Claude Code 2.1.358。

## 修正

### 網頁和桌面版 app

- 連接供應商之後，設定頁下面不會再把它列成還沒安裝的東西。
- 更新或重新啟動後，開著的頁面會自己換上新的模型清單，不用重新整理。
- Android App 的 Studio 裡，接著試用、接著跟飼育員聊、重新開始，不會再因為「Session is open in this process」而失敗。
- 對話因為別的地方正在用而打不開時，頁面會用你的語言說明，不附 PID 和檔案路徑。

### 對話和團隊

- macOS 上打開對話，不會再偶爾卡住不動。
- Windows 上，團隊還在啟動時就停掉，不會再留下它的 Drive 檔案。
