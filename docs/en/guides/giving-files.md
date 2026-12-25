---
title: Give a creature files
summary: How to attach pictures and files on the page, the phone, in ktui and in kt run, what the model gets of each, and what stays in the session.
tags:
  - guides
  - chat
---

# Give a creature files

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

## What the model gets

| You give | The model gets |
| --- | --- |
| A picture (PNG, JPEG, GIF, WebP) | The picture, its name and place. One over 5 MB is made smaller first. Other kinds are turned into JPEG when the browser can draw them, and are named with their place otherwise. |
| A picture, to a model that sees none | Its name and place. When you change to a model that sees pictures, that one gets the picture. |
| A text, a table, code | The whole text up to 96 KB or 2,000 lines; of a longer one the beginning, and the creature reads on. |
| A PDF of up to 20 pages | The text of its pages, with the rows and columns of tables kept, and a picture of each page for a model that sees pictures |
| A longer PDF | Its name, place and number of pages; the creature reads the pages it needs. |
| A sound, to a model that hears | The sound, its name and place: MP3 and WAV up to 10 MB, for Gemini also AAC, AIFF, FLAC and OGG. |
| Any other sound, a video | Its name, place and size; a creature with commands can work on the file. |
| An archive, a program, any file over 10 MB | Its name, place and size |
| A folder | Its place and the names of what is in it. ktui takes one of its own computer; a browser cannot, so attach the files or write the path. |

Whatever a model will not get, KT says before you send: under the attached files on the page, and
in a notice in ktui.

A file is read once, with the message that brings it. Later turns send the same text again, also
after you change the file or resume the session, so the provider's cache stays valid. To show a
changed file, attach it again or ask the creature to read it.

KT knows of the common models which of them hear. A sound goes to them through an
OpenAI-compatible service (OpenAI, OpenRouter, Gemini, your own server). The OpenAI connection over
WebSocket, Codex, Claude and Grok subscriptions get its name and place. If the service refuses the
sound, the conversation says so and goes on without it.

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
