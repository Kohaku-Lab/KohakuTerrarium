# chat

The door of one creature to chat apps. It knows no Gems; `studio/gems/places/` is the
one who uses it now. The class of an app is a `ChatApp` (`modules/chat_app/base.py`)
that a package declares under `chat_apps:`.

```
chat/
├── apps.py          the apps that installed packages bring
├── door.py          ChatDoor: links, places, `say`, what a setup shows
├── wire.py          one live link: who is heard, new places, catching up, files
├── inbox.py         messages become one turn; kept until it is answered; retries
├── delivery.py      one place's share of the outbox, in order, each message once
├── writing.py       what a place shows of an answer that is still being written
├── pieces.py        a long text as several messages or a file
├── connections.py   one connection per bot in the process, shared
├── symbols/         emoji, stickers and GIFs: small pictures, names that can be written
├── conversation.py  what user and creature said, read from session events
└── record.py        door.json
```

- A place is `mine` (it carries the whole conversation) or a `group` (only what is
  sent there on purpose). Only the owner of the bot links a place, by a message to
  the bot there; who writes a code of KT counts as the owner.
- In: a message is saved in `door.json` together with the position of its place, so a
  crash finds either both or none. It stays there until its turn has ended. Its key is
  the `pending_id` of the turn, which tells after a restart whether the session has it.
- Out: `outbox.jsonl` holds each thing said once, by its `source`. Every place has its
  own position in it. Before a message is sent, that is noted; when its fate is
  unknown, `history()` is searched for it first.
- What an app takes nothing of at present (`NotNow`) waits in the outbox, and so does what
  comes after it. The place shows how much waits and why. When the way is open again, plain
  texts at the front go out as one message (`Place.batch`), as such an app may take only a
  few. `ChatDoor.outcome` tells who said something what became of it;
  `studio/gems/places/places.py` tells the creature once that its words wait, and once that
  they have arrived.
- An answer grows only in a place that is `mine`, in an app with `STREAM`, and when nothing
  else is to be sent there. What is shown stays the beginning of the message, so
  `growing_text` leaves out what may still turn into a link, a block or a sticker, and
  `split_text(begun=)` does not cut before its end. The next entry of the outbox that
  begins with it completes it; else the end of the turn does.
- In an app where a person has another id in every place (`ids_differ`), `Link.place_code`
  links a place, or lets one more person be heard there; it is good for one use. Who links
  a place with it is the owner there (`Place.owner_id`); who is only let in is not.
- An emoji stands in a text by its name. `symbols/` holds each picture once, as it came
  and small for a model; who uses the door decides whether the model has it already. The
  names told to a creature are chosen again only when the app has others.
- What is possible in a place is declared by the class of its app: `can`, the abilities
  that have one name everywhere, and `actions`, its own. Nothing here knows an app.
  `studio/gems/talk/ways.py` makes the line from it that a Gems reads when a message
  comes by a way it does not know yet (`core/incoming/ways.py`), and the topic `gems:ways`.
  `studio/gems/places/deeds.py` checks what is asked for against it.
- A reaction without a message named goes to the last one the creature has read, which
  need not be the last that arrived.
- Who writes in a place and is not heard there is shown where the place is set
  (`Wire.passers_by`), as long as KT runs; those who spoke to the bot are kept the longest.
- A reaction to a message of the bot waits in its place for the next message.
- The token is in the key store under `Link.token_name`, and nowhere else.
