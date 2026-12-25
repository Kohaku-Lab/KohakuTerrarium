---
title: 貼圖
summary: 在每個聊天和頻道裡傳送貼圖、讓 Gems 用貼圖回答，以及製作自己的貼圖包。
tags:
  - guides
  - frontend
  - gems
---

# 貼圖

KT 有 71 張手繪貼圖，畫的是琥珀、KT、蜜蠟和寶石們。安裝 KT 時不會附帶：第一次打開輸入框裡的笑臉時，會問你要不要下載（3 MB）。之後它會列出全部貼圖，最近用過的在最前面。可以用 KT 六種語言裡的任何文字搜尋，也可以選圖上是誰。

貼圖自成一則訊息，選了就送出；你正在寫的內容會留在輸入框裡。在終端介面裡，`/sticker` 用文字列出貼圖，`/sticker 晚安` 會送出最符合的一張。

## 模型讀到什麼

只有一小段文字，例如 `[sticker: 琥珀說嗨]`。圖片是給人看的，所以一張貼圖只花幾個 Token。歷史、搜尋和複製出來的內容裡也是同一段文字。

## Gems 的貼圖

[Gems](gems.md) 偶爾會在回答最後加一張貼圖。它只寫一種心情，由 KT 選圖，有符合的就優先用它自己那個角色的。沒有符合的，就什麼都不顯示。它的設定裡有「貼圖」開關可以關掉；它回報給你的結果裡不會有貼圖。其他生物不會知道貼圖這回事。

在 Discord 這類聊天軟體裡，貼圖會以圖片送達，你在 KT 裡傳的也一樣。不能收檔案的軟體會收到你那張貼圖的文字；Gems 的貼圖則直接省略。

## 自己的貼圖包

貼圖包是一個資料夾，裡面有圖片（`.webp`、`.png`、`.gif` 或 `.jpg`，最好是方形、背景透明）和一個檔案 `stickers.json`：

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

把資料夾放進 `~/.kohakuterrarium/stickers/`。[套件](packages.md)則這樣附帶：

```yaml
stickers:
  - name: office-cat
    path: stickers/office-cat
```

缺圖片或寫得不完整的貼圖會被略過，日誌裡會寫是哪一張。

## 沒有網路時

把貼圖檔解壓縮到 `~/.kohakuterrarium/stickers/kohaku/`。環境變數 `KT_STICKERS_URL` 可以指定別的下載位置；那裡放的是另一個貼圖包時，在結尾加上 `#sha256=...` 寫明校驗值。

## 授權

KT 的貼圖採用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。

## 另見

- [Gems](gems.md)
- [套件](packages.md)
