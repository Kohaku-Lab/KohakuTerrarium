---
title: 在 Studio 做第一個套件
summary: 在網頁上做一隻有自己工具的生物，試用，再帶到另一台電腦。
tags:
  - tutorials
  - package
  - studio
---

# 在 Studio 做第一個套件

**問題：** 你想要一隻有自己工具的生物，平常用的是網頁，之後還想讓它在另一台電腦上執行。

**完成狀態：** 一隻會呼叫你的工具 `reserve` 的生物 `clerk`，和一個把兩者都帶走的套件 `plant-shop`。

**先決條件：** 已經連接模型（`kt setup`，或 KT 的第一個畫面）。

## 步驟 1：生物

1. 在左欄上方選 **Studio**。它會開啟你的**本機專案**，那是 KT 裡放你自己作品的資料夾。
2. 在**建立**底下選**只聊天**。
3. 名稱寫 `clerk`，在**它是做什麼的？**寫 *You are the clerk of a plant shop.* 右邊會顯示要寫出的檔案。
4. 按**建立生物**。

## 步驟 2：自己的工具

1. 在這隻生物左邊的清單裡，**這個工作區**底下選**自己做一個…**，再選**它能呼叫的工具**。
2. 從**回傳一個值**開始，名稱寫 `reserve`，**它是做什麼的？**寫 *Reserve plants for a customer.*：模型決定要不要呼叫它時讀的就是這一句。`clerk` 旁邊已經打勾：工具會接到它身上。
3. 按**建立工具**。這時工具已經能用：它會把收到的文字原樣交回。
4. 在**表單**裡可以改描述、參數和程式碼。程式碼的最後一行改成：

   <!-- kt-docs: not run: one line of a function -->
   ```python
   return ToolResult(output=f"Reserved: {args['text']}", exit_code=0)
   ```

5. 在右邊的**試一下**，`text` 填 *three ferns*，按**執行**。KT 會先儲存，再呼叫這個工具一次：那裡會寫出它的回答，或是哪一行出了什麼錯。

## 步驟 3：試用

回到左邊的 `clerk`，按**執行**，再按**啟動**。輸入 *Please reserve three ferns.* KT 會先問「允許工具 reserve？」，按**允許一次**。對話裡會出現 `reserve` 的呼叫，以及工具交回的內容。

在 Studio 改過之後，再按**執行**會用新的內容開始另一個工作階段。已經在執行的工作階段維持開始時的樣子。

## 步驟 4：檔案在哪裡

Studio 的總覽上方寫著資料夾，點一下就會複製。裡面有：

```text
creatures/clerk/config.yaml
creatures/clerk/prompts/system.md
modules/tools/reserve.py
```

用任何編輯器都能改。設定檔裡把這個資料夾叫做 `@`，所以你的生物是 `@/creatures/clerk`，在終端機也一樣：`kt ui @/creatures/clerk`。

## 步驟 5：做成套件

`@` 在每台電腦上都是不同的資料夾，所以直接把這些檔案複製到別處不能用。套件則有自己的名稱：

1. 在總覽最下面選**做成套件…**。
2. 名稱寫 `plant-shop`，選好資料夾要放在哪裡。`clerk` 已經勾選，`reserve` 會一起放進去。
3. 按**建立**。KT 寫出資料夾，把 `@/…` 改成 `@plant-shop/…`，並直接從那裡安裝這個套件。

套件是一份複本：之後在本機專案改東西，不會改到它。要繼續改套件，選**在 Studio 打開**；它也列在工作區清單的**套件**底下。

## 步驟 6：在另一台電腦上

把 `plant-shop` 用資料夾或 zip 檔帶過去，或推到一個 git 位址。然後在那個 KT 的網頁上用**資源庫** → **從來源安裝**，填入資料夾、zip 檔或位址，或在終端機執行：

```bash
kt install ./plant-shop
kt ui @plant-shop/creatures/clerk
```

生物用到別的套件（例如 `kt-biome`）嗎？KT 會寫進 `kohaku.yaml`，安裝時就一起裝好。只存在你電腦上的套件沒辦法一起帶走：做成套件時網頁會告訴你，`README.md` 裡也有寫。工具會匯入的 Python 函式庫，寫進 `kohaku.yaml`：

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## 接下來

- [第一個套件](first-package.md)：自己動手寫同樣的東西，還有一個有設定的外掛和一個測試。
- [分享套件](sharing-a-package.md)：版本、更新和市集。
- [套件](../guides/packages.md)：套件還能放什麼，以及怎麼發布。
- [生物](../guides/creatures.md)：生物的設定檔能寫的一切。
