# lessons

Short lessons on the pages of KT, each done by doing the real thing there, and what
every user has seen of them.

| Part | What it is |
|---|---|
| `lessons.json` | the lessons: where each begins, its steps as controls of `studio/manage/point/controls.json`, what it needs, and what somebody can do after it |
| `texts/` | their words, one file per language; the page, ktui and the managers read the same |
| `lessons.py` | both for Python |
| `kept.py` | whether a user is new, what they wanted first, which lessons they have seen |

A step is `{control, say, way?, done?, unless?, makes?, place?, opens?}`: `say` names its text
`lesson.<id>.<say>`, `way` the one while another control has to be opened first, the rest is that of a guide (`features/pointing` of the page, which
shows them). `phone` holds the steps of a phone where they are others; `false` when a phone
does not have the lesson.

A lesson opens by itself once, for somebody who had no saved session when KT first asked;
that is decided once and kept, like all of it, in the preferences of the user
(`studio/identity/ui_prefs.py`), so a second device and ktui go on from there. A manager
begins one with `kt_point(lesson=...)`.

One with `asks` does not open by itself: its page asks first (`lesson.<id>.ask`), once, and
both answers count as seen. The page leaves the question out for somebody who has made
something there already.
