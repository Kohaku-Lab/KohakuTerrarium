---
title: Canvas and Pearls
summary: "See, change, compare and keep the pages, documents, code, pictures and videos your creatures make."
tags:
  - guides
  - interface
  - canvas
---

# Canvas and Pearls

Ask a creature for a page, a document or a picture, and it stands beside the chat. That space is the **canvas**. One thing on it is
a **pearl**. Every change is a version you can go back to, and the page **Pearls** has all of them, from every session.

<img class="when-light" src="../pictures/canvas-page-light.webp#gh-light-mode-only" alt="A page a creature made on the canvas: what got more expensive in November, with buttons to try" width="485">
<img class="when-dark" src="../pictures/canvas-page-dark.webp#gh-dark-mode-only" alt="A page a creature made on the canvas: what got more expensive in November, with buttons to try" width="485">

## Where to set it

| To do | Web page, desktop app | ktui | Files |
|---|---|---|---|
| Open the canvas | A pearl's card in the chat, or the canvas button with the number above the composer | | |
| Have something made | Ask for it in the chat | Ask for it in the chat | |
| Find what was made in any session | The page **Pearls**, after History in the sidebar | `/pearls` | |
| Open a pearl without the chat of its session | Its card on the page **Pearls**, or **Open by itself** at the top of the canvas | `/pearls` → the pearl: its text; `b` opens it in the browser | |
| Change a pearl yourself | The pencil on the canvas (**Edit**) | | |
| Delete a pearl | **More** → **Delete** on the canvas, or the bin on its card on the page **Pearls** | `/pearls` → the pearl → `d` | |
| Put a code block on it | **Open in canvas** on the block | | |
| Switch it off or on for a running creature | `/plugin disable ui.apps` in its chat | the same | |
| Give it to a creature in every client | **Studio** → the creature → **What it is made of** → **Tools** | | `canvas` under `tools:` in its config |

It is on by default. The creatures of `kt-biome` can also make pearls while you talk to them in the
terminal. In ktui, `/pearls` lists those of every session: a document or code is read there, with its
older versions, and `b` opens a page or a drawing in the browser.

## What a pearl can be

| Kind | What you see |
|---|---|
| Page | HTML that runs: a calculator, a chart you can change, a small game. |
| Document | Text with headings, lists and tables. |
| Code | Code with line numbers and colours. |
| Image | A picture the creature generated, drew as SVG or took from a file. Ask for a change ("the same in green", "with our logo") and it is the next version, so you can compare the two. Pictures that belong together, such as a set of icons, are one pearl each. |
| Video | A video the creature generated. |

Files of your project are not pearls. The creature writes those into the folder, and the change shows
in the chat.

## Ask for one

Say what you want to keep or use:

- "Make a page where I can compare the three offers."
- "Write the travel plan as a document on the canvas."
- "In the plan, move the museum to Tuesday."

A new pearl of the creature you chat with opens beside the chat by itself, also in place of a file or another pearl, but not while you change a pearl, over a question, a terminal or a screen, or on a phone.
After that you open it, and each new version has a card in the chat.

You need not wait until it is finished. While the creature writes, the canvas shows a document as it
reads and a page or code as its text; a page is drawn when it is complete. **Watch**, beside **Writing for
the canvas…** in the chat, opens it. If you stop the creature, nothing is kept of what it had not finished.

## Look at it

The line at the top of the canvas holds:

| Control | Does |
|---|---|
| The title | Lists the pearls of the session and what else is on the canvas. |
| **Version 2** | Lists the versions, who made each one and when. |
| The pencil, **Edit** | Lets you change the title and the text. |
| **Show source**, **Show result** | Switches a page or a document between its text and what it looks like. |
| **More** → **Download**, **Copy** | Takes the version you see with you. A page is one HTML file with its data in it, which opens without KohakuTerrarium. |
| **More** → **Save to the working folder** | Puts that file into the creature's working folder, on the machine it runs on. A file of the same name stays: the new one gets a number. |
| **More** → **Reload**, **Full screen**, **Open in a new tab** | For a page. |
| **Open by itself** | [Shows the pearl on a tab of its own](#open-one-by-itself). |
| **More** → **Delete** | [Deletes the pearl](#delete-one) with all its versions. |

A picture is shown whole at first. The wheel, or two fingers, makes it larger at the place you point at;
a click or a double tap switches between the whole picture and a large one, and a larger one is moved by dragging.
Below it are **Fit** and **Original size**. The keys: `+` and `-`, `0` for the whole picture, `1` for
its original size, and the arrows. Pictures of the chat, of files and of questions work the same way.

A page cannot reach the rest of KT, and it asks the internet for data only where you allow it. Of your files it shows only pictures from the
creature's working folder that it names itself; a download takes them along.
When a page asks for something that will not load, the creature is told so as it makes the page. Links open
in your browser. What a page stores, such as a high score or a list, is kept with it. A page loads
scripts, styles and fonts from a [list of known hosts](chat-widgets.md#sandbox-and-network). When it wants something
from another host, such as the tiles of a map or the weather of now, a line above it names the host: **Allow here** lets
this pearl load from it and send to it, **Always allow** every page; the hosts of all pages can be removed under Settings → Security check. A page can offer
files to download. What you do in
it can reach the creature as a message, only after you click in the page. The chat then has a line with the
name of the page and of the message; click it to see what was sent.

When a page does not work, a line above it says so; click it for the errors. You need not copy them: the
creature reads them with your next message.

## A page in the working folder

A creature can also write a page into its folder, with sounds, films, pictures, styles and scripts beside
it, and name it in the chat. Click its name, and it opens beside the chat (on a phone on
a page of its own) with everything that lies in the folder of the page and below:

- Pictures, sounds and films of any size; you can wind through them while they load.
- Style sheets, scripts, modules and fonts, also what these load themselves, and data it reads with `fetch`.
- Other pages: a link opens the next one in the same place, and the arrow at the top left leads back.

The page names its files as any page does: `sounds/a.mp3`, or by their whole place, `D:/films/a.mp4` or
`file:///D:/films/a.mp4`. A file outside the folder of the page (`../a.mp3`, or a whole place elsewhere) loads when that name
stands in the page itself and the creature may read it. A name that a script puts together loads only from the folder
of the page. The page itself may have any size; its source is shown up to 2 MB.

It works the same for a creature on another machine, on a phone and through an address from outside.
A page shown with a question loads these files too.

What does not load or cannot be played by your browser is named in a line above the page. A page does
not show another page inside itself.

A film or a sound that is named in the chat itself opens in the same place and plays while it loads, whatever its size.

What the page reads stays in it. It reaches the internet only where you allow a host, as a pearl does, and a host you allow
can then receive what the page read. A link whose address the page puts together itself asks for its host in
the same line. In VS Code such a page has its pictures only; the browser shows it whole.

## Versions

<img class="when-light" src="../pictures/canvas-versions-light.webp#gh-light-mode-only" alt="The list of versions of a page, each with who made it and when" width="485">
<img class="when-dark" src="../pictures/canvas-versions-dark.webp#gh-dark-mode-only" alt="The list of versions of a page, each with who made it and when" width="485">

An earlier version shows **Viewing version 1** above it, with three choices:

- **Compare with the latest version** shows two pages or pictures side by side, or one above the other
  where there is little room, and the differences of documents and code. **Show source** changes from two pages to
  the differences of their source. Neither page is connected to the creature.
- **Back to the latest version**.
- **Restore** adds the earlier version again as the newest one. Nothing in between is lost.

An earlier page runs on its own: using it changes nothing.

## Change one yourself

The pencil opens the title and the text of a page, a document or code. Saving adds a version of yours;
on [a tab of its own](#open-one-by-itself) also while the session does not run. If the creature made one meanwhile, nothing is overwritten: **Compare** shows both, and
you take **Use the new one** or **Keep mine**. When the two changes touch different places, **Keep both** puts
them together in the editor, for you to read and save. What you have not saved yet stays in this browser, also after
a reload. Once the editor closes, your version is in the session's file, also if KT or the computer stops right
then. An image has no text to change.

The creature learns of your change with your next message; the change alone does not wake it. Its own
next change is made on your version. Where the two touch the same place, it gets your version and repeats
its change there.

## Point at a place

<img class="when-light" src="../pictures/canvas-point-light.webp#gh-light-mode-only" alt="A place of the page stands above the message box: The bill of November, Streaming" width="476">
<img class="when-dark" src="../pictures/canvas-point-dark.webp#gh-dark-mode-only" alt="A place of the page stands above the message box: The bill of November, Streaming" width="476">

With the hand on the canvas you show the creature what you mean. Click an element of a page, or a
paragraph, heading or cell of a document; drag for an area of a page or a picture, or for lines of the
source. The place stands above your draft to the creature that made the pearl and goes out with your
message. The sent message shows it too, and a click on it opens that version. On a phone, tap the
element; on pictures and drawings a finger marks an area.

## Keep a code block

A code block in an answer stays in the chat. **Open in canvas** on the block makes it a pearl of that
creature: an HTML block becomes a page, a Markdown block a document, any other block code. From then on
it has versions, and the creature can read and change it like its own.

An interactive chart, card or form in the chat has **Open in canvas** as well. It is listed under **Also on the
canvas** and has no versions. **Remove from the list** takes it away.

## Where pearls are kept

Pearls are kept in the [session](sessions.md), each creature's with that creature. Other creatures of the
session can read them. You can change every one, a creature its own and those of the creatures it spawned, and a
privileged creature those of the whole team; the maker then reads what was changed. A fork has its own copies, and
deleting the session deletes its pearls. To keep one apart from the session, use **Download**.

## All pearls

<img class="when-light" src="../pictures/pearls-list-light.webp#gh-light-mode-only" alt="The page Pearls with a logo, a game, a travel plan and a bill as small pictures" width="520">
<img class="when-dark" src="../pictures/pearls-list-dark.webp#gh-dark-mode-only" alt="The page Pearls with a logo, a game, a travel plan and a bill as small pictures" width="520">

The page **Pearls** shows the pearls of every session, running or not and on every machine, each as a small
picture of what it looks like now: pages with their data and what is kept in them, documents, code and pictures. Pictures
from the working folder are read from there. The page finds
them by name, project, creature, what the session is about, or the words of a page, document or code
(the first 200,000 characters of each); then the card shows the line with your words. What has the words in its title comes first. A click on the
name of a project keeps to that project. The same unchanged pearl in several sessions, as after a fork,
is one card. A click opens the pearl by itself; **Open in its session** (on a phone behind **⋯**) opens the newest of these
sessions with the pearl on the canvas. Back on the page you are where you left it. The search of KT
(Ctrl+K) finds pearls by title, and the list on the canvas has a search of its own from eleven pearls on.

When the machine of that session is away, its pearls are shown from the copy on this computer; pictures that a
page or document takes from the working folder are missing. A text you change then is kept in your browser and
saved once the machine is back and KT is open in that browser, whichever session you look at. If the pearl was
deleted there meanwhile, your text becomes a new pearl; if the session no longer exists, you can download it. The
same happens while another program, such as a terminal, has the session open.

## Open one by itself

A pearl has a tab of its own, without the chat of its session. In a browser the address of that tab can be
kept as a bookmark or opened again. The session need not run and is not started:

- Versions, comparing, download, copy, full screen, editing and deleting work as on the canvas. What you
  change is written into the saved session, and the creature learns of it with your first message after the
  session runs again.
- A page keeps what you set in it. What needs an answer of the creature needs the session: a line above the
  page says so and leads there.
- While the session runs, a page can send to its creature, and a new version shows within a few seconds.
- **Give a copy to…** gives another account of the server [a copy of its own](give-a-copy.md).
- **Open in its session** goes to the chat, starting the session when it does not run.

## Delete one

**More** → **Delete** on the canvas deletes the pearl you see. On the page **Pearls**
it is the bin on the pearl's card, also for sessions that do not run. **Undo** in the notice brings it back, and
later its card in the chat does, with all its versions. For that KT keeps the content in the folder of the
session. To have nothing of it kept, delete the session.

- The conversation stays as it is. The pearl's cards in the chat say **Deleted** and have **Undo**. A fork, a copy
  you give to somebody, and a pearl deleted with an older KT have no **Undo**.
- The creature learns of it with your next message. It can no longer read the pearl or change it, until you bring it back.
- A picture that a message shows stays in that message; it only leaves the canvas and the page **Pearls**.
- Deleted on the canvas, a copy in a fork stays. The bin on the page **Pearls** deletes every unchanged copy the
  card stands for, and the notice says from how many sessions; a copy that was changed has a card of its own and stays.
- When another machine has a copy of the session and is away, the pearl goes from this computer at once. That
  machine deletes it once it is back, together with what was changed there meanwhile.

## On a phone

A card opens the pearl on the whole screen. The session's name at the top opens a sheet with **Canvas**
in it, which lists all of them. A reload opens the pearl you were looking at again. **More** → **Open by itself**
shows it without the session. Pearls cannot be edited there.

## See also

- [Chat widgets](chat-widgets.md): inline UI, and how a creature makes and changes pearls.
- [`canvas` in the tool reference](../reference/builtins.md#canvas).
- [What waits for you](proposals.md): work handed in for your yes.
