---
title: Give a creature files
summary: How to attach pictures and files on the page, the phone, in ktui and in kt run, what the model gets of each, and what stays in the session.
tags:
  - guides
  - interface
  - chat
---

# Give a creature files

Pictures, text, tables, PDFs, sound, video, folders: give them to a creature with your message, and it gets what its model can take.

## How

| Where | How |
| --- | --- |
| Web page | **+** and the picture button beside the message box, drag files onto the conversation, or paste a picture. Several files at once work everywhere. |
| Phone, tablet | **+** at the message box: camera, photos, files, or a file of the project |
| ktui | `/attach <path>` for a file or a folder, `alt+v` for the clipboard |
| `kt run --task` | Name the path in the task. |

`@` names a file that is already in the creature's folder. Only its place is sent, and the
creature reads it.

Text you paste stays text, however long it is.

The other way round, a click on the name of a file in the chat shows it. A web page the creature wrote shows and plays
[what lies beside it](canvas.md#a-page-in-the-working-folder).

## What the model gets

| You give | The model gets |
| --- | --- |
| A picture (PNG, JPEG, GIF, WebP) | The picture, its name and place. One over 5 MB is made smaller first. Other kinds are turned into JPEG when the browser can draw them, and are named with their place otherwise. |
| A picture, to a model that sees none | Its name and place. When you change to a model that sees pictures, that one gets the picture. |
| A picture or file, to [an agent from outside](symbionts.md#pictures-and-files) such as Claude Code | Its name and place; the agent opens it with its own program. |
| A text, a table, code | The whole text up to 96 KB or 2,000 lines; of a longer one the beginning, and the creature reads on. |
| A PDF of up to 20 pages | The text of its pages, with the rows and columns of tables kept, and a picture of each page for a model that sees pictures |
| A longer PDF | Its name, place and number of pages; the creature reads the pages it needs. |
| A sound, to a model that hears | The sound: up to 20 minutes, and the creature plays on from there with `read` |
| A sound, to any other model | Its length, loudness (LUFS) and true peak, measured on your computer, with its name and place, and a spectrogram if the model sees pictures |
| A video, to a model that watches | The video, made small: up to 3 minutes, and `read` goes on |
| A video, to any other model | Up to 12 pictures from it, its length and loudness, and its sound if the model hears |
| An archive, a program, any other file over 10 MB | Its name, place and size |
| A folder | Its place and the names of what is in it. ktui takes one of its own computer; a browser cannot, so attach the files or write the path. |

Whatever a model will not get, KT says before you send: under the attached files on the page, and
in a notice in ktui. A model with a context below 100,000 tokens gets less at once: a shorter part of a
recording, fewer pages of a PDF and fewer pictures. The note says how much, and the creature opens the rest itself.

A file is read once, with the message that brings it. Later turns send the same text again, also
after you change the file or resume the session, so the provider's cache stays valid. To show a
changed file, attach it again or ask the creature to read it.

## Sound and video

The same holds for a voice message from Discord, Telegram or QQ and for a file the creature opens
with `read`, such as a mix a program has just saved. It can read a part again, from any second on, and
then gets more pictures of that part.

- **Which models.** Gemini and some others on OpenRouter hear and watch; GPT-6.3 Astra hears, also with a
  ChatGPT subscription; Claude does neither. KT knows it of its own models, asks llama.cpp, and
  reads what a provider says of the models in its list. For any other model, choose it under
  Settings → **Models** → the model → **All settings** → **Takes beside text**.
- **When a service refuses it,** KT goes on with what other models get and says so in the chat.
- **Tokens.** A minute of sound takes about 2,000 tokens, a minute of video about 18,000. They count again with
  every turn, mostly at the lower price of the cache. One request holds 20 minutes and 10 MB of recordings;
  when there is more, the earlier ones are left out, and the creature can play them again.
- **What stays.** What was played is kept with the session, so a resumed one is the same. A model you change to gets
  what it takes. A compaction keeps what was said about a recording, not the recording.

**What KT needs for it.** A sound or video goes as it is where the model takes its format: WAV and MP3
to every model that hears, more formats to a Gemini on OpenRouter, MP4, MOV and WebM to one that watches.
For a WAV of 16 bit in mono or stereo KT also needs nothing more. Other formats, cutting them, their
loudness and spectrogram, and pictures from a video need a converter on the machine where the creature works. KT takes the first of these:

1. The Python package PyAV, with `pip install "kohakuterrarium[media]"`.
2. PyAV as KT downloads it, 18 to 37 MB. The chat offers that with one button when a file needs it, ktui
   with `alt+g`, and Settings → **Computer and browser** → **Sounds and videos** for each machine. What you gave
   before is then heard with your next message; **Answer again** has the last one answered anew.
3. `ffmpeg` and `ffprobe` on the `PATH`.

Without one, the creature is told the length and format, and that it did not hear the rest. There is
nothing to download for Android and for Linux without glibc.

## Large files and other machines

One message carries 10 MB. What does not fit is saved in the folder `attachments` of the creature's
working folder, on the machine where the creature works. It has no size limit but the disk. A
channel has no folder: give a larger file to one creature, or write its path.

While the connection is away, a message whose files fit waits and is sent by itself when the
connection is back. A file that has to be saved needs the connection: KT says so and keeps your
message with its files in the box.

## What stays

- Pictures and files a message carries are kept beside the session, in `given_images` and
  `given_files` of its artifacts. They are there after a resume, go along with a fork, a move to
  another machine and an export, and can be saved from the message in the chat.
- Deleting the session leaves them unless you tick the box for its pictures and videos.
- A message you take back before its turn takes its files along.
- The creature works on its own copy, in `given_copies` beside them, and may change it. The file in
  the chat stays what you gave.
- A fork of the session has a copy of its own, as the file was at the fork. What either changes, the
  other does not see.
- Files saved in the creature's folder, and files given by path in ktui, belong to you: KT never
  deletes them.
