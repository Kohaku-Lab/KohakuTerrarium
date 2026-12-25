---
title: 參考
summary: 每一個欄位、指令、API、hook 和 Python 方法的確切寫法。
tags:
  - reference
  - overview
---

# 參考

知道自己要找什麼、只需要確切寫法時，來這裡查。怎麼做看[使用指南](../guides/README.md)，為什麼看[核心概念](../concepts/README.md)。

<a id="章節"></a>

## 有哪些

- [命令列](cli.md)：每一個 `kt` 指令和選項。
- [設定檔](configuration.md)：生物、生態瓶、模型、MCP 伺服器、壓縮、外掛和輸出接線的所有欄位。
- [內建功能](builtins.md)：內建的工具、sub-agent、觸發器、輸入和輸出，它們的參數和預設值。
- [內建外掛](builtin-plugins.md)：sandbox、budget、repeat_guard、permgate、compact.auto 做什麼、有哪些選項。
- [Python API](python.md)：`Terrarium`、`Creature`、`Studio`、`Agent`、`compose` 和測試用的工具。
- [外掛 hook](plugin-hooks.md)：每個 hook 什麼時候執行、收到什麼。
- [HTTP API](http.md)：`kt serve` 的 REST 和 WebSocket，請求和回應長什麼樣子。
- [HTTP route](http-routes.md)：所有 route，以及各自接受的欄位。
- [3.0 的模組位置](module-layout-3.0.md)：3.0 搬了哪些模組、哪些不變、哪些行為不同。
- [2.2 的模組位置](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/module-layout-2.2.md)（英文）：哪些模組搬到哪裡，外掛、工具和套件的 import 要怎麼改。
- [v1.3.0 發布說明](release-notes-1.3.0.md)：這一版改了什麼、相容性、打包流程和驗證結果。

## 這裡放什麼

參考頁只寫確切的東西：

- 指令的寫法
- API 的位址
- Python 的類別和進入點
- 設定欄位和介面約定

其他的放在別處：教學帶你走一遍，使用指南講怎麼完成一件事，核心概念說明為什麼設計成這樣，開發文件講怎麼改框架本身。
