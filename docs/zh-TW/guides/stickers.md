---
title: 貼圖
summary: 在每個聊天和頻道傳貼圖、讓 Gems 用貼圖回你，以及自己做貼圖包。
tags:
  - guides
  - frontend
  - gems
---

# 貼圖

KT 有 71 張手繪貼圖，畫的是琥珀、KT、蜜蠟和寶石們。裝 KT 時不會附：第一次打開輸入框的笑臉時問你要不要下載（3 MB）。之後列出全部貼圖，最近用的排最前。可以用 KT 六種語言的任何文字搜尋，也可以選圖上是誰。

貼圖自己就是一則訊息，點了就送；你打到一半的字留在輸入框。ktui 裡 `/sticker` 用打字找貼圖，`/sticker 晚安` 直接送最合的一張。

## 模型讀到什麼

只有一小段文字，例如 `[sticker: 琥珀說嗨]`。圖是給人看的，一張貼圖只花幾個 token。歷史、搜尋和複製出去的內容也是這段文字。

## Gems 的貼圖

[Gems](gems.md) 偶爾在回答後面附一張。它只寫一種心情，KT 挑圖，有合的就先用它自己那個角色的；沒有合的就什麼都不放。它的設定裡有「貼圖」開關；它回報給你的結果不附貼圖。其他生物不知道有貼圖這回事。

在 Discord 這類聊天軟體裡，貼圖以圖片送到，你在 KT 傳的也一樣。收不了檔案的軟體收到你那張貼圖的文字；Gems 的貼圖直接不送。

## 自己的貼圖包

貼圖包就是一個資料夾，裡面放圖片（`.webp`、`.png`、`.gif` 或 `.jpg`，最好方形、透明背景）和一個 `stickers.json`：

```json
{
  "title": "辦公室的貓",
  "by": "Ann",
  "license": "CC BY 4.0",
  "link": "https://creativecommons.org/licenses/by/4.0/",
  "words": { "tired": ["累", "想睡", "晚安"] },
  "stickers": [
    {
      "file": "sleeps.webp",
      "who": ["cat"],
      "says": { "zh-TW": "貓在睡覺", "en": "The cat sleeps" },
      "find": ["tired", "鍵盤"]
    }
  ]
}
```

| 欄位 | 意思 |
|---|---|
| `file` | 圖片，放在這個資料夾或它下面。去掉副檔名就是貼圖的名字。 |
| `who` | 圖上是誰：KT 角色的 id，例如 `kohaku`、`onyx`，或任何名字。 |
| `says` | 訊息裡代表它的文字：一段文字，或每種語言各一段（`en`、`zh-TW`、`zh-CN`、`ja`、`ko`、`de`）。每張貼圖的文字不要相同。 |
| `find` | 用來找到它的詞，最貼切的放前面。如果是 `words` 裡的鍵，就代表那裡的所有詞。 |
| `names` | `who` 裡的 id 叫什麼名字，寫法和 `says` 一樣：`{"cat": {"zh-TW": "辦公室的貓"}}`。KT 自己的角色已經有名字。 |
| `title`、`by`、`license`、`link` | 顯示在貼圖下方。 |
| `licenses` | 某個角色的貼圖授權不同時才要寫：`{"cat": {"license": "CC0", "link": "https://..."}}`，用 `who` 裡的 id。 |

把資料夾放進 `~/.kohakuterrarium/stickers/`。[套件](packages.md)則這樣附帶：

```yaml
stickers:
  - name: office-cat
    path: stickers/office-cat
```

缺圖或寫不完整的貼圖會略過，log 會寫是哪張。

## 沒有網路時

把貼圖壓縮檔解到 `~/.kohakuterrarium/stickers/kohaku/`。環境變數 `KT_STICKERS_URL` 可以換下載位置；那裡放的是別的貼圖包時，網址尾端加 `#sha256=...` 寫校驗值。

## 授權

KT 的貼圖 © Kohaku-Lab，採用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。有琥珀的 21 張採用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)：不能商用，改作後要用同樣的授權分享。上面的限制只適用於把這些貼圖單獨拿出來用；作為 KT 的一部分，誰都可以使用，公司也可以。

## 延伸閱讀

- [Gems](gems.md)
- [套件](packages.md)
