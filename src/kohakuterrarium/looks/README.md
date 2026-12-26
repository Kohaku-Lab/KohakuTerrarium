# looks

Which figure stands for a creature or a Gems on the page.

| Module | What it holds |
|--------|---------------|
| `own.py` | the set that comes with KT |
| `small/` | one small picture of each, for terminals; `scripts/looks/build.py --terminal` makes them |
| `choice.py` | which look a new creature or Gems gets |
| `made/` | looks a user makes: pictures come in one by one or as a zip file, are checked, and become a look; one picture is enough, and one whose name says no part is an act called as its file |

The licence of the pictures is in `src/kohakuterrarium-frontend/src/features/looks/pictures/LICENSE.md`;
it holds for `small/` too.

What decodes pictures blocks and runs in a thread. The page draws the figures
(`src/kohakuterrarium-frontend/`).
