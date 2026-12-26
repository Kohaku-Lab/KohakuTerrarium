---
title: 相依圖
summary: 模組匯入方向的不變條件，以及用來強制驗證它們的測試。
tags:
  - dev
  - internals
  - architecture
---

# 相依規則

這個套件有嚴格的單向匯入規範。此規範由慣例維持，並由 `scripts/dep_graph.py` 驗證。執行期相依循環目前是零；請繼續維持。

## 規則

每個套件都屬於一層。它可以匯入自己這一層與下面各層，絕不匯入上面的層。順序是資料，寫在 `scripts/dep_graph_layers.json`；`scripts/dep_graph.py --fail` 與 CI 會依它檢查每一個匯入，函式內的匯入與用 `deferred` 寫的匯入也包括在內。

## 分層

由上到下：

| 層 | 套件 | 是什麼 |
|---|---|---|
| top | `__main__`, `__briefcase__`, `doors` | 進入點。 |
| cli | `cli` | 指令 kt。 |
| programs | `serving` | 實際執行的伺服器與視窗。 |
| faces | `terminal`, `api` | 人或瀏覽器看到的部分。 |
| machines | `machines`, `mcp_server` | 在另一台電腦上、以及為外部程式回答的部分。 |
| studio | `studio`, `package_check`, `compose`, `validate`, `testing` | 管理整個 KT，以及 engine 之上的 Python 介面。 |
| terrarium | `terrarium` | graph 中的生物。 |
| hosting | `hosting`, `packaging` | 作為 KT 住處的這台電腦：process、安裝、通道。 |
| assembly | `bootstrap`, `external`, `core/agent`, `session/resume`, `plugins_context` | 由各部分組成的生物。 |
| builtins | `builtins`, `stickers`, `mcp` | 隨 KT 附帶的工具、sub-agent、外掛與指令。 |
| runtime | `modules`, `prompt`, `skills`, `commands`, `core`, `session` | 生物執行所依賴的部分；這些套件可以互相匯入。 |
| wire | `laboratory` | 電腦之間的連線。 |
| llm | `llm` | 模型和它們的供應商。 |
| pieces | `looks`, `skill_docs`, `parsing`, `screen`, `builtin_skills`, `packages`, `browser`, `computer` | 各是一種能力，可單獨使用。 |
| utils | `utils` | 沒有自己主題的工具。 |
| ground | `errors`, `link`, `launcher` | 獨立；其他程式與安裝器不需要其餘部分就能使用。 |

較長的路徑優先於較短的：`core/agent` 是組裝好的 agent，在 `builtins` 之上，`core` 的其餘部分則在下面。`session/resume` 也一樣。

`browser`、`computer`、`screen`、`launcher`、`link` 與 `errors` 各自獨立：檔案中的 `only` 列出它們可以匯入的全部套件，型別註記用的匯入也算在內。

一個資料夾最多 20 個模組。超過的要在 `large_folders` 寫明數量與理由，且不得再增加。

## 為什麼要有這些規則

這些規則服務三個目標：

1. **沒有循環。** 循環會導致初始化順序脆弱、部分匯入錯誤，以及在啟動時容易出問題的匯入期副作用。
2. **可測試性。** 如果 `core/` 永遠不匯入 `terrarium/`，你就能在不啟動多 agent 執行期的情況下單元測試控制器。如果 `modules/` 只放協定，你就能很容易替換實作。
3. **清楚的變更影響面。** 修改 `utils/` 時，所有東西都會重建。修改 `cli/` 時，其他部分都不會。分層讓你知道一次修改會影響到哪裡。

`core/__init__.py` 使用模組層級的 `__getattr__` 做延遲的公開匯出。函式內匯入要在 dep-graph allowlist 說明理由，而不是用來繞過循環。若模組只在某條路徑上需要較重的功能，請在檔案頂端用 `deferred("package.module:name")`（`utils/deferred.py`）寫出該函式：它在第一次呼叫時才匯入，而依賴圖與循環檢查仍會看到這條邊。

好幾個 thread 同時需要這樣的模組時，一次只由一個 thread 來 import。模組名稱要到 KT 執行時才組得出來的情況，以及套件裡按需載入各部分的 `__getattr__`，請用同一個檔案的 `import_module`，不要用 `importlib` 的：兩個 thread 在同一刻分別 import 套件和它裡面的模組，最後會出現 `_DeadlockError`。

## 工具：`scripts/dep_graph.py`

靜態 AST 分析器。會以 UTF-8 讀取並走訪 `src/kohakuterrarium/` 下每個 `.py`，解析 `import` / `from ... import`，並把每條邊分類為：

- **執行期**：在模組載入時於頂層執行的匯入。
- **TYPE_CHECKING**：受 `if TYPE_CHECKING:` 保護，不會進入執行期圖。
- **in-function**：函式內匯入。預設/循環視圖會包含這些邊，以便找出隱藏循環；`--module-only` 只看頂層匯入。

import hygiene lint 會根據 stdlib、必要依賴、可選依賴、平台限定模組與 `scripts/dep_graph_allowlist.json` 來分類函式內匯入。每個 allowlist 條目都要寫明 reason。

### 別人的模組

原始碼裡匯入、用 `deferred` 延後或用 `import_module` 載入的每個第三方模組，在 `pip install kohakuterrarium` 之後都必須存在，否則 KT 必須知道它可能不在。由 `pyproject.toml` 決定：

- **一定在**：列在 `dependencies`，適用於所有系統，Android 應用也保留。
- **可能不在**：在某個 extra 裡、`dependencies` 中只給部分系統、被 `packaging/android/postcreate.py` 去掉，或來自別處（腳本裡的 `FROM_ELSEWHERE` 寫明來源）。它要在 `try`/`except ImportError` 或函式裡匯入。任何模組的頂層匯入都不能一路走到它，只有 `PARTS_FOR` 裡的部分例外，例如 `terminal/ktui`。
- **不允許**：哪裡都沒列，或只在 `dev` 裡；使用者沒有 `dev`。

### 指令

```bash
# 摘要統計 + 跨群組的邊數（預設）
python scripts/dep_graph.py

# 執行期 SCC 循環檢查（預設含函式內匯入）
python scripts/dep_graph.py --cycles

# 函式內匯入的政策報告
python scripts/dep_graph.py --lint-imports

# JSON 輸出（圖 + lint 結果）
python scripts/dep_graph.py --json

# 有剖析錯誤、循環或 lint 違規時以非零結束
python scripts/dep_graph.py --fail

# Graphviz DOT 輸出（接到 `dot -Tsvg`）
python scripts/dep_graph.py --dot > deps.dot

# 以 matplotlib 畫出群組與模組圖到 ./dep-graph.png
python scripts/dep_graph.py --plot

# 統計 + 循環 + 匯入 lint
python scripts/dep_graph.py --all
```

主要輸出：

- **Top fan-out**：匯入最多的模組，通常是組裝用的程式碼（`bootstrap/`、`core/agent/`）。
- **Top fan-in**：被匯入最多的模組。應以 `utils/`、`modules/` 與 `core/events.py` 為主。
- **Cross-group edges**：以長條列出跨套件邊界的邊數。出現從 `core/` 到 `terrarium/` 的新邊時，請查明原因。
- **SCCs**：應該永遠是空的。找到非平凡的 SCC 就表示執行期圖有循環；報告附上一條範例路徑與形成它的匯入敘述。
- **Import hygiene**：`--lint-imports` 回報不允許的函式內匯入。選用與平台限定的匯入自動允許；刻意的例外列在 `scripts/dep_graph_allowlist.json`。

`--plot` 把 `dep-graph.png` 寫到目前的工作資料夾（群組層級，環狀排列），重構移動了許多邊時方便審查。

### 什麼時候執行

- 加入新的子套件之前。
- 懷疑有循環匯入時（症狀：啟動時出現 `ImportError`，提到只初始化了一部分的模組）。
- 大規模重構之後的確認。

執行 `python scripts/dep_graph.py --fail`，確認輸出包含：

```
None found. The runtime import graph is acyclic.
```

以非零結束時，合併之前先修正剖析錯誤、循環或 lint 違規。CI 的 `guards` 工作在 `tests/unit/test_dep_graph_lint.py` 執行同一個檢查。

## 加入新的套件

在 `scripts/dep_graph_layers.json` 給它一個位置：在它匯入的一切之上的最低一層。沒有位置的套件會被檢查指出來。

- **是執行期行為，還是只有基底類別與協定？** 協定放 `modules/`；執行期行為放 `core/` 或自己的套件。
- **它是關於 graph、管理 KT、這台電腦，還是畫面？** 那它屬於 `terrarium/`、`studio/`、`hosting/` 或 `terminal/`，而不是放在第一個用到它的工具或指令旁邊。
- **內建還是擴充？** 內建放在 `builtins/`；擴充是獨立的套件，經由套件 manifest 接入。

檢查拒絕一個匯入時：

- 這個模組其實是關於上層套件的：搬到那裡。
- 它需要的只是一個型別或名稱：把那個往下搬。
- 它只是要回呼：由上層套件把函式傳進來。

寫成函式內匯入沒有用，它一樣會被檢查。例外寫進同一個檔案的 `exceptions` 並附上理由；沒有匯入再用到它時就必須刪除。

## 延伸閱讀

- [CLAUDE.md 的 Import Rules](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：這套規範所執行的慣例。
- [`src/kohakuterrarium/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/README.md)：標準的 ASCII 流程圖。
- [內部結構](internals.md)：逐條流程說明每個子套件的用途。
