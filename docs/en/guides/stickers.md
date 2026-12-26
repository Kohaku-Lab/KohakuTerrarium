---
title: Stickers
summary: "Send stickers in every chat and channel, let a Gems answer with one, and make a pack of your own."
tags:
  - guides
  - frontend
  - gems
---

# Stickers

KT has 71 hand-drawn stickers of Kohaku, KT, Mila and the gems. They are no part of the
installation: the smiley in the message box offers to download them (3 MB) the first time
you open it. After that it shows all of them, those you used last first. Search by a word,
in any of the six languages of KT, or choose who is on it.

A sticker is a message of its own and is sent at once; what you are writing stays in the
box. In the terminal interface `/sticker` lists them by their words, and
`/sticker good night` sends the one that fits best.

## What the model reads

Only a short text such as `[sticker: Kohaku says hi]`. The picture is for people, so a
sticker costs a few tokens. The same text stands in the history, in searches and in what
you copy.

## A Gems and its stickers

A [Gems](gems.md) may end an answer with a sticker, now and then. It names a mood, and KT
chooses the picture, one of its own figure when there is one that fits. When none fits,
nothing is shown. The switch **Stickers** in its settings turns this off; the results it
tells you never have one. Other creatures are not told about stickers.

In a chat app such as Discord the sticker arrives as a picture, and so does one you send in
KT. An app that takes no files gets the words of yours, and nothing of a Gems'.

## A pack of your own

A pack is a folder with pictures (`.webp`, `.png`, `.gif` or `.jpg`, best square and with a
transparent ground) and one file, `stickers.json`:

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

| Field | Meaning |
|---|---|
| `file` | The picture, in the folder or below it. Its name without the ending names the sticker. |
| `who` | Who is on it: the id of a picture of KT such as `kohaku` or `onyx`, or any name. |
| `says` | What stands in the message for it: one text, or one for each language (`en`, `zh-TW`, `zh-CN`, `ja`, `ko`, `de`). No two stickers should say the same. |
| `find` | Words it is found by, the best first. One that is a key of `words` stands for all words there. |
| `names` | What an id in `who` is called, as in `says`: `{"cat": {"en": "The cat"}}`. KT's own characters have their names already. |
| `title`, `by`, `license`, `link` | Shown below the stickers. |
| `licenses` | Only when the stickers of somebody have another licence: `{"cat": {"license": "CC0", "link": "https://..."}}`, by the id in `who`. |

Put the folder into `~/.kohakuterrarium/stickers/`. A [package](packages.md) brings one with

```yaml
stickers:
  - name: office-cat
    path: stickers/office-cat
```

A sticker whose picture is missing or whose entry is incomplete is left out, and the log
says which.

## Without the internet

Unpack the file of the stickers to `~/.kohakuterrarium/stickers/kohaku/`. The variable
`KT_STICKERS_URL` names another place to download them from; `#sha256=...` at its end
is the checksum when that place has a pack of its own.

## Licence

The stickers of KT are © Kohaku-Lab under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The 21 that show Kohaku are under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/):
not for commercial use, and what you make of them is shared under the same licence. That is about
stickers taken out of KT: as a part of it everybody may use them, companies included.

## See also

- [Gems](gems.md)
- [Packages](packages.md)
