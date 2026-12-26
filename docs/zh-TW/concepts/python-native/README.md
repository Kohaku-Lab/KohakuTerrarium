---
title: Python 原生
summary: agent 就是一般的 Python 物件，可以放進你的程式，也可以用運算子串起來。
tags:
  - concepts
  - python
  - overview
---

# Python 原生

生物的每個部分都是 Python 類別：agent 是一個 async 的 Python 物件，生態瓶是 Python 的執行期，外掛、工具也都是類別，組合運算子是一套 Python API。這是故意的：因為全部都是 Python，agent 和它的零件可以當成值放進*別的*零件裡。外掛、觸發器、工具裡面都能放一隻 agent，像會判斷的守衛、會調整的監看器、不著痕跡的記憶這類做法，寫幾十行就組得出來，不用另外做一套框架。

想在自己的 Python 程式裡執行 agent，而不是用命令列或 HTTP，看這兩篇：

- [agent 作為 Python 物件](agent-as-python-object.md)：agent 在程式裡是什麼，能做到哪些命令列做不到的事。
- [組合代數](composition-algebra.md)：用四個運算子（`>>`、`&`、`|`、`*`）把 agent 和 async 函式串起來。

先看第一篇，弄懂原理。要在 Python 裡把幾隻 agent 串成流程時才需要第二篇；只寫生物設定檔的話可以跳過。
