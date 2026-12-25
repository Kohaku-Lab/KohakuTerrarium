---
title: 贴纸
summary: 在每个聊天和频道里发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
tags:
  - guides
  - frontend
  - gems
---

# 贴纸

KT 有 71 张手绘贴纸，画的是琥珀、KT、蜜蜡和宝石们。安装 KT 时不会附带：第一次打开输入框里的笑脸时，会问你要不要下载（3 MB）。之后它会列出全部贴纸，最近用过的在最前面。可以用 KT 六种语言里的任何文字搜索，也可以选图上是谁。

贴纸自成一条消息，选了就发出；你正在写的内容会留在输入框里。在终端界面里，`/sticker` 用文字列出贴纸，`/sticker 晚安` 会发出最匹配的一张。

## 模型读到什么

只有一小段文字，例如 `[sticker: 琥珀说嗨]`。图片是给人看的，所以一张贴纸只花几个 Token。历史、搜索和复制出来的内容里也是同一段文字。

## Gems 的贴纸

[Gems](gems.md) 偶尔会在回答最后加一张贴纸。它只写一种心情，由 KT 选图，有匹配的就优先用它自己那个角色的。没有匹配的，就什么都不显示。它的设置里有“贴纸”开关可以关掉；它汇报给你的结果里不会有贴纸。其他生物不会知道贴纸这回事。

在 Discord 这类聊天软件里，贴纸会以图片送达，你在 KT 里发的也一样。不能收文件的软件会收到你那张贴纸的文字；Gems 的贴纸则直接省略。

## 自己的贴纸包

贴纸包是一个文件夹，里面有图片（`.webp`、`.png`、`.gif` 或 `.jpg`，最好是方形、背景透明）和一个文件 `stickers.json`：

```json
{
  "title": "办公室的猫",
  "by": "Ann",
  "license": "CC BY 4.0",
  "link": "https://creativecommons.org/licenses/by/4.0/",
  "words": { "tired": ["累", "想睡", "晚安"] },
  "stickers": [
    {
      "file": "sleeps.webp",
      "who": ["cat"],
      "says": { "zh-CN": "猫在睡觉", "en": "The cat sleeps" },
      "find": ["tired", "键盘"]
    }
  ]
}
```

| 字段 | 意思 |
|---|---|
| `file` | 图片，放在这个文件夹或它下面。去掉扩展名就是贴纸的名字。 |
| `who` | 图上是谁：KT 角色的 id，例如 `kohaku`、`onyx`，或任何名字。 |
| `says` | 消息里代表它的文字：一段文字，或每种语言各一段（`en`、`zh-TW`、`zh-CN`、`ja`、`ko`、`de`）。每张贴纸的文字不要相同。 |
| `find` | 用来找到它的词，最贴切的放前面。如果是 `words` 里的键，就代表那里的所有词。 |
| `names` | `who` 里的 id 叫什么名字，写法和 `says` 一样：`{"cat": {"zh-CN": "办公室的猫"}}`。KT 自己的角色已经有名字。 |
| `title`、`by`、`license`、`link` | 显示在贴纸下方。 |

把文件夹放进 `~/.kohakuterrarium/stickers/`。[包](packages.md)则这样附带：

```yaml
stickers:
  - name: office-cat
    path: stickers/office-cat
```

缺图片或写得不完整的贴纸会被略过，日志里会写是哪一张。

## 没有网络时

把贴纸文件解压到 `~/.kohakuterrarium/stickers/kohaku/`。环境变量 `KT_STICKERS_URL` 可以指定别的下载位置；那里放的是另一个贴纸包时，在结尾加上 `#sha256=...` 写明校验值。

## 授权

KT 的贴纸采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。

## 另见

- [Gems](gems.md)
- [包](packages.md)
