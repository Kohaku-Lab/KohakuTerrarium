---
title: The workspace
summary: "Files, editor and chat side by side: open and edit files, see and undo what a creature changed line by line, and ask about marked lines."
tags:
  - guides
  - interface
  - files
  - editor
---

# The workspace

The **Workspace** page of a session (`Ctrl+4`) has the creature's folder at the left, an editor in the middle and the chat at the right. Read what a creature
wrote, correct it, and tell it about a line, without another program.

<img class="when-light" src="../pictures/workspace-light.webp#gh-light-mode-only" alt="The workspace: the file tree with a changed file, the editor with the changed lines in green, and the chat with the team" width="800">
<img class="when-dark" src="../pictures/workspace-dark.webp#gh-dark-mode-only" alt="The workspace: the file tree with a changed file, the editor with the changed lines in green, and the chat with the team" width="800">

Files and chat fold away, and their edges are dragged. A narrow window shows one of the three at a time.

## Files

- A click opens a file in a tab of the editor. **changed** marks files a creature changed that are not committed yet.
- The plus makes a **new file** or a **new folder**, or **uploads** files. The menu of a file has **Rename**, **Download** and **Delete**.
- The name at the top changes to the folder of another creature of the session, on [whichever machine](laboratory.md) or [server](work-elsewhere.md) it works.
- Drag a file into the chat to [name it](conversation.md#name-a-file-or-a-creature).

**Touched by the creature**, below the tree, lists what it wrote, read, ran and failed on. A written file opens as its difference.

## Changes since the last commit

In a folder with Git, **Changes** above the tree lists every file that differs from the last commit, whoever changed it: a letter for modified (M), new (A), renamed (R),
deleted (D) or in conflict (!), and the lines added and removed. The number beside the word is how many there are.

- A click opens the file beside what it was, in a tab. Long unchanged parts are folded; a click opens them.
- **File** above the difference leads to the file, **diff** above a changed file leads back.
- Mark lines on either side to [ask about them](#ask-about-lines). The creature is told the file, the line numbers, and for lines at the left that they were there before.

The list and an open difference follow when a creature finishes, when you save and when you press Refresh. Staging and committing are done elsewhere.

## The editor

It is Monaco, the editor of VS Code: tabs, colours for more than 20 languages, find and replace, several cursors.

- `Ctrl+S` saves. Text you have not saved stays on this device and is there after a reload.
- When the file changed on the disk meanwhile, the editor says so before you save.
- Markdown is edited as code or as it looks (**Code**, **Rich**). Everything **Rich** draws with comes with KT, so it works
  without internet too. A PlantUML diagram stands there as its text until you press **Draw it**: then plantuml.com gets
  the text of the PlantUML diagrams in this file and draws them, for as long as the file is open.
- Pictures, PDF, video, sound and HTML pages open in a tab as well.
- The button with the two letters changes the text size of the editor alone.

## Lines a creature changed

They are green until they are committed, and a red mark stands where it removed some. The bar above the file says who changed how many places, leads from one to the next, and has
**Undo in this file**. Click the edge of a green line for that place alone: who changed it, what stood there before, **Undo**.

What you wrote stays, saved or not. The same undo is in the chat, at the call and [at the end of the turn](conversation.md#take-changes-back). Changes of
sessions from before KT 3 are shown without **Undo**.

## Ask about lines

Mark lines, and three buttons appear:

<img class="when-light" src="../pictures/workspace-ask-light.webp#gh-light-mode-only" alt="Marked lines in the editor with Ask about this, Fix this and Explain below them; the message box has their label and a question" width="800">
<img class="when-dark" src="../pictures/workspace-ask-dark.webp#gh-dark-mode-only" alt="Marked lines in the editor with Ask about this, Fix this and Explain below them; the message box has their label and a question" width="800">

- **Ask about this** (`Ctrl+I`) puts a label such as `cart.py:9-10` into your draft. Write the question and send it.
- **Fix this** and **Explain** are sent at once; your draft stays.

The label in the sent message leads back to the lines, also when they moved; when they changed, it shows what they said then. It works in a difference, and in a file
[beside the chat](conversation.md#the-side-view), too. On a phone, tap the lines.

## What the creature knows of it

A message says which file is open and which lines are marked, once, and again when that changed. The line **Looking at …** above the message box shows it, and its × leaves the
file out. The switch for all sessions: Settings → **Behaviour** → **Tell creatures which file is open**.

## See also

- [The terminal in the page](terminal-in-the-page.md)
- [VS Code](vscode.md): the same marks, undo and questions in your own editor.
- [What waits for you](proposals.md): work a creature hands in before it goes into your files.
