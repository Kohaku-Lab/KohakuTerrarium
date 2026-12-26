# stickers/

Pictures that stand for a mood. In a message a sticker is only its words,
`[sticker: Kohaku says hi]`; models read that, and people see the picture.

| File | What it does |
| --- | --- |
| `pack.py` | A pack: a folder with pictures and `stickers.json`; reading one |
| `shelf.py` | All packs: `<KT home>/stickers/*` and the `stickers:` slot of packages; read again when one changes |
| `match.py` | The sticker for a mood or a few words, in any language, those of one figure first |
| `marks.py` | The marks in a text: taking them out for a chat app |
| `picture.py` | The PNG with a white edge that a chat app gets |
| `offer.py` | KT's own pack: where it is, its checksum, fetching it |

KT's own pack is not in the repository. `scripts/stickers/build.py PICTURES OUT` makes the
zip from the pictures, `kohaku.yaml` (who is on each, its words), `moods.yaml` (the words
of each mood) and `names.yaml` (who is no figure of KT), and prints the size and checksum for `offer.py`.

The user picks an exact sticker, so only the exact words of one are drawn or sent as a
picture. A Gems writes a mood: `studio/gems/talk/prompt.py` tells it so while there is a
pack, the page asks `POST /api/stickers/match`, and `studio/chat/door.py` finds the same one
for the chat apps.

The pictures are under CC BY 4.0, those that show Kohaku under CC BY-NC-SA 4.0; as a part of KT
everybody may use them. The pack says it (`license`, and `licenses` by who is on a sticker), holds a
file for each of the two (`scripts/stickers/licences/`), and the panel names those of the stickers it shows. Guide:
`docs/en/guides/stickers.md`.
