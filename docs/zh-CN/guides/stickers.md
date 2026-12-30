---
title: 贴纸
summary: 在任何聊天和频道里发贴纸，让 Gems 用贴纸回话，还能做自己的贴纸包。
tags:
  - guides
  - frontend
  - gems
---

# 贴纸

KT 有 71 张手绘贴纸，画的是琥珀、KT、蜜蜡和宝石们。它们不随安装包附带：第一次点开消息框里的笑脸时，会问你要不要下载（3 MB）。下载后显示全部贴纸，最近用过的排在前面。可以输入词语搜索（KT 支持的六种语言都行），也可以按画的是谁来筛选。

一张贴纸就是一条独立消息，点了立即发出；正在写的内容留在输入框里。终端界面里，`/sticker` 按词语列出贴纸，`/sticker good night` 发出最贴切的那张。

## 模型读到什么

只有一小段文字，例如 `[sticker: Kohaku says hi]`。图是给人看的，所以一张贴纸只花几个 Token。聊天记录、搜索结果和你复制出来的内容里，也是这段文字。

## Gems 和它的贴纸

[Gems](gems.md) 偶尔会在回答末尾配一张贴纸。它只说一种心情，图由 KT 挑，有合适的就优先用它自己那个角色的。没有合适的就什么都不显示。它设置里的 **贴纸** 开关可以关掉这个功能；它向你汇报的工作结果里永远不带贴纸。别的生物不会被告知贴纸的事。

在 Discord 这类聊天软件里，贴纸以图片形式送到，你在 KT 里发的那张也一样。不支持发文件的软件，收到的是你那张贴纸的文字；Gems 的贴纸则什么都收不到。

## 自己的贴纸包

一个贴纸包是一个文件夹，里面放图片（`.webp`、`.png`、`.gif` 或 `.jpg`，最好是正方形、透明背景）和一个 `stickers.json`：

```json
{
  "title": "Office cat",
  "by": "Ann",
  "license": "CC BY 4.0",
  "link": "https://creativecommons.org/licenses/by/4.0/",
  "words": { "tired": ["tired", "sleepy", "good night"] },
  "stickers": [
    {
      "file": "sleeps.webp",
      "who": ["cat"],
      "says": { "en": "The cat sleeps", "de": "Die Katze schläft" },
      "find": ["tired", "keyboard"]
    }
  ]
}
```

| 字段 | 含义 |
|---|---|
| `file` | 图片，放在这个文件夹或其子目录里。去掉扩展名就是贴纸的名字。 |
| `who` | 画的是谁：KT 某张形象的 id，如 `kohaku`、`onyx`，或任意名字。 |
| `says` | 消息里代表这张贴纸的文字：写一段，或每种语言各写一段（`en`、`zh-TW`、`zh-CN`、`ja`、`ko`、`de`）。两张贴纸不应写相同的话。 |
| `find` | 搜索时能命中它的词，最贴切的放前面。某个词如果是 `words` 里的键，就代表那一组全部词语。 |
| `names` | `who` 里的 id 叫什么，写法同 `says`：`{"cat": {"en": "The cat"}}`。KT 自己的角色已经有名字。 |
| `title`、`by`、`license`、`link` | 显示在贴纸下方。 |
| `licenses` | 某个角色的贴纸许可不同时才需要写：`{"cat": {"license": "CC0", "link": "https://..."}}`，用 `who` 里的 id。 |

把文件夹放进 `~/.kohakuterrarium/stickers/`。[扩展包](packages.md)也可以这样带上贴纸：

```yaml
stickers:
  - name: office-cat
    path: stickers/office-cat
```

缺图片或条目不完整的贴纸会被跳过，日志里写明是哪一张。

<a id="没有网络时"></a>

## 不联网时

把贴纸的压缩文件解压到 `~/.kohakuterrarium/stickers/kohaku/`。环境变量 `KT_STICKERS_URL` 可以换一个下载地址；那里放的如果是另一套包，在地址末尾用 `#sha256=...` 给出校验和。

## 许可

KT 的贴纸 © Kohaku-Lab，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 授权。其中带琥珀的 21 张按 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 授权：不得用于商业用途，用它们做出的作品须以相同方式共享。以上限制只针对把贴纸从 KT 里单独拿出来用的情况；作为 KT 的一部分，任何人都可以使用，公司也可以。

<a id="另见"></a>

## 延伸阅读

- [Gems](gems.md)
- [扩展包](packages.md)
