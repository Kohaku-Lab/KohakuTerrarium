---
title: Give somebody a copy
summary: How to give another person of the same server a copy of a session or a Pearl, and what comes along and what stays with you.
tags:
  - guides
  - sessions
---

# Give somebody a copy

On a server [with accounts](authentication.md#layer-4-user-accounts) you can give another person a
copy of a session or of a Pearl. They get one of their own in their own folder. Nothing is shared
afterwards: what either of you changes or deletes later does not reach the other.

## How

| What | Where |
| --- | --- |
| A session | **History** → the session's menu (`···`) → **Give a copy to…**; also in **View** → **Overview** |
| A Pearl | Its card on the page **Pearls**, or **⋯** above it on the canvas → **Give a copy to…** |
| The session in ktui | `/give`, or `/give <name>`, when ktui is attached to a server |
| A session, by whoever runs the server | `kt admin users give <name> <session>` |

The list has the names of all accounts that are in use. A session may run meanwhile: the copy has
what was written so far.

They are told on the page and in ktui, also when they were not there, and on a phone with
[notifications while KT is closed](use-from-outside.md#notifications-while-kt-is-closed). The notice stays until they
open or close it. A session is then in their **History** and a Pearl on their page **Pearls**, both
with your name. The copy starts nothing by itself.

## What comes along and what stays

| | Copy of a session | Copy of a Pearl |
| --- | --- | --- |
| The conversation | All of it, also what tools read and wrote. What you wrote has your name there, and so have the calls that you refused or stopped; what they write afterwards is theirs. | Stays with you |
| Pictures and files in the messages | Come along, also pictures and videos that an answer shows from a folder | Stay |
| Pearls | All, with every version and the pictures they show | This one, its newest version, with what a page keeps |
| The files of the working folder | Stay, except the pictures that answers and Pearls show. The creatures of the copy work in the other person's own folder and are told so. | Stay, except the pictures the Pearl shows |
| The creatures | Come along with their prompt, tools and model | Stay. What a page sends to its creature goes nowhere, and KT says so there. |
| A creature of a package | Is the one of the package, which everybody on the server has | |
| Tools, plugins and other parts whose code is in your own folder | Stay. KT names them when you give the copy. | Stay |
| Keys and passwords | Stay. A model uses the keys the other person or the server has. | Stay |
| Drives, invited agents, open questions | Stay | Stay |
| What it cost so far | Counts for you | Counts for you |

A copy shows the pictures and videos that you see in the original, up to 32 MB each. When a page or a
document names a picture of the working folder by its whole path, also in the data of a page, the copy has
the path in the folder. KT tells you which pictures of a Pearl it could not find, and which machine has pictures and
is not connected; give the copy again once it is. What comes from outside the working folder is named
before you give the copy.

Your choices about what a creature may do are not theirs. When you switched the sandbox or
[asking before changes](asking-before-changes.md) off, or a creature starts a program or an MCP
server of yours, the other person sees that in a list above the conversation, and it waits until
they press **Use all of it**, as in every [session from elsewhere](sessions.md#a-session-from-elsewhere).

What a conversation holds is in the copy: before you give one, think of what the creature read in it.

From a [limited account](authentication.md#layer-4-user-accounts), which runs no code of its own, a
copy brings no tools that run commands and no plugins or MCP servers either, unless its creature is
one of an installed package.

A copy for somebody without an account on this server is a file:
[Copying or backing up sessions](sessions.md#copying-or-backing-up-sessions).
