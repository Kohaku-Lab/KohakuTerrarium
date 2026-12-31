---
title: Gems
summary: Your personal assistant, who lives with you in KohakuTerrarium. It looks after your projects and sessions, lends a hand with your own affairs, and is there whenever you write.
tags:
  - guides
  - gems
---

# Gems

A Gems is your personal assistant, and your KohakuTerrarium is the home you share: its projects, sessions and
creatures, this computer, and whatever else it can reach. It wakes by itself every day, sees what has changed, what is
stuck and what you will need next, and takes care of it. You reach it in the page, on your phone, in Discord, Telegram or
QQ. When there is nothing to do it rests; two or three messages in a week are normal.

It lends a hand with all of it, in the house: "tell me when a test in one of my projects breaks, and repair it on a
branch", "look after the release"; and outside: "remind me to call mum on Sunday", "what do I need for a new passport?",
"tell me when the ticket gets cheaper", "sort these bills". It has a browser of its own for the websites where you signed
it in, gives larger pieces to other creatures, and brings you the result. You can also [ask it how KT works](#ask-it-about-kt),
and it shows you the button.

```bash
kt gems new Ruby --for "look after my projects"
kt gems list
kt gems open Ruby
```

A Gems sees every session and every project of your KT, new ones too, and can read
files anywhere on this machine. You need not name a folder. Those you care about most it can know best:
`--folder ~/letters`, or **Folders you care about most** on its page. At its own times it is told
what was committed and written in each of your projects since it looked last; those folders come first. When accounts
are on, a Gems sees the sessions of its account and the files that account may open.

Gems live in the KT server (`kt serve`, `kt web` or the app). They stop when it
stops. When it starts again they go on, and what was due in between becomes one
wake that says how late it is. When that is more than two hours late and within the two hours
before its first time of the day, it plans the day at once and does not wake again for it.

After a restart of the computer a Gems sleeps until KT runs again. To start KT whenever
you log in: Settings → **Startup** → **Start at login**, or `kt serve at-login on`. The
setup of a Gems offers it as well. The desktop app has **Start at login** under Settings →
**Desktop**.

Where KT runs [on an Android phone by itself](use-from-outside.md#the-android-app), a Gems wakes only while
Android lets the app run. One that wakes every day belongs on a computer; the app shows it there with
**Connect to my computer**.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Set up a Gems | The **Gems** row of the sidebar → **Set up** | `/gems` → **Set up a Gems** | `kt gems new [name] --for "<what>"` |
| See what it did, and its list | Its row → its picture at the top → **Diary**; the list stands in the column beside the conversation, on a phone behind the button at the top | `/gems` → the Gems → **Diary**, **List** | `kt gems diary <name>`, `kt gems work <name>` |
| Talk to it | Its row, then write | `/gems` → the Gems → **Talk** | `kt gems open <name>` |
| See what it used in the last days | Its row → its picture at the top: with the sessions it started | `/usage`, for all sessions | `kt usage` for all sessions |
| See about what it uses in a month | Its row → **Settings**, below the rhythms | `/gems` → the Gems → **Settings** → **Rhythm** | `kt gems show <name>` |
| Wake it, or let it rest for today | Its row → its picture at the top → **Wake now**, **Rest today** | `/gems` → the Gems → **Wake now**, **Rest today** | `kt gems wake <name>`, `kt gems rest <name>` |
| Change picture, model, rhythm, times or quiet hours | Its row → **Settings** | `/gems` → the Gems → **Settings** | `kt gems set <name> <key>=<value>` |
| Reach it from a chat app | Its row → **Settings** → **Chat apps** | `/gems` → the Gems → **Chat apps** | `kt gems connect <name>`, `kt gems chat <name>` |
| Remove it | Its row → **Settings** → **Remove …** | `/gems` → the Gems → **Let it go** | `kt gems remove <name>` |

## Setting one up

Three short steps, each filled in already, and **Start now** in every one: its name and its
picture; what you would like it to help with, its rhythm with what that uses in a month, its browser and
computer; and how it tells you. Everything else is in its settings and has a value that works.

**What would you like it to help with?** has examples to press, and can stay empty: it asks you when you
meet. How it should talk to you belongs there too.

**Remember earlier things** is off until you choose it, here or later in its settings. Beside the book about you, a model
then looks once more at what happened, keeps it for later and brings it up when it matters again, in every project. This
uses tokens of its own whenever something new reaches it, which are not in the numbers shown for a month. It is the plugin Agentic Memory of the
package kt-biome, which KT installs when you choose it. Each Gems has a memory of its own.

**A browser of its own** is on. It uses Google Chrome or Microsoft Edge when one is there; the setup gets what is
missing, and signs in to websites, in the same way as [Settings → Computer and browser](browser.md#open-it), where a
switch gives the browser to every creature. **A computer of its own** is off until you choose where it works, for
example with Windows programs in the background; [Computer use](computer-use.md) says what each place is.

## The page of a Gems

A press on its row opens the conversation with it, and you can write at once. Its wakes stand among your
messages, each with its time and why it woke, and with what it has to tell you. Those that found nothing are one
line of their day. What came while you were away stands below a line **New messages**. Its questions are answered
where they stand, and the browser or screen it works on is shown there live: press it to see it large, take over
and give it back. What it did for an answer is one line above it, which opens to each step.

The column beside the conversation has what you share; on a phone it is behind the button at the top, which
also says how many decisions wait for you:

- **For you to decide**: what waits for you in any session. Only you answer it, never the Gems.
- **At work for you**: the teams it began and the creatures of its own session, each with its state. The same row
  stands at the end of the conversation. A press opens the team over the right side of the page: choose a creature
  or a channel, read along, answer and write. Esc or a press beside closes it, and **Open as a session** shows the
  whole session with its graph.
- **List**: what it has to do, from you and from itself.
- **What it knows of you**: the [book](#what-it-can-do) all your Gems share, by subject, to correct or
  take out.

The menu of its picture at the top has:

- **Diary**: its diary alone, without the conversation. **Back to the conversation** stands at its end.
- **Wake now** and **Rest today**, and what it used in the last days.
- **Open as an ordinary session**: the same conversation with its creatures, channels, files and side views.
- **Set up another Gems**: for a task of its own. The search of KT leads there too.

It wakes at once after its setup, and you see it work. It says hello, tells
you who it is, and asks how you like to be called. What you write into its list, it begins within a
minute or two. A wake opens to its steps and what it took: minutes, money where the
price is known, and tokens, with those that came from the cache apart. Its sub-agents are
counted; sessions it started count for themselves. The seven days on its page may be more than
the entries added up, because they hold the sessions it started too.

<img class="when-light" src="../pictures/gems-diary-light.webp#gh-light-mode-only" alt="The page of a Gems: its wakes and the conversation with it in one stream, and the field to write to it" width="390">
<img class="when-dark" src="../pictures/gems-diary-dark.webp#gh-dark-mode-only" alt="The page of a Gems: its wakes and the conversation with it in one stream, and the field to write to it" width="390">

## What it uses in a month

The setup, its settings, `kt gems show` and `/gems` say it in one line: tokens, and money where
you pay by the token and KT knows the price. A subscription pays in tokens only, so no money is
named. Before it has lived for two days and woken five times this is a guess for a
Gems with a few projects. From then on it goes by the last 14 days, with the sessions it started;
the other rhythms and another model are worked out from that.

The model and the rhythm decide the most. A wake that finds nothing is one short answer; what
costs are the sessions it starts. After a pause of an hour, the older tool results and wake texts in
its conversation are shortened, so that a month does not make each wake dearer.

## When a Gems wakes

There is always a next time, at the latest on the following day. The rhythm
decides the usual times:

| Rhythm | Usual times |
|---|---|
| **A day of its own** `day` (default) | 09:00 and 21:00: it plans its day, and closes it. |
| **Rounds** `patrol` | 09:00, 13:00, 17:00 and 21:00. |
| **One thing after another** `steady` | 09:00 and 21:00, and about once an hour while its list has open entries. |

It also wakes when

- a session it started, or chose to watch, ends its turn, fails or asks something;
- an entry of its list is due, or a time it chose itself. Say when in your own words: once, daily, on
  weekdays, every Monday and Thursday, on the 5th or on the last day of each month;
- you put something on its list: about a minute later, once for several entries. While it
  rests, it reads them when the rest is over;
- a creature writes to it. Every creature sees your Gems in `group_status` and
  reaches them with `group_send`;
- a message in a channel it listens to names it with `@`, answers it, or has no other
  listener. What others talk about there does not wake it: it reads that at its next wake.
  While it rests, only its name, an answer to it or `@all` wakes it;
- you call it into any channel with `@Ruby`. While it rests, it comes for that alone and rests on;
- something happens on your phone that you chose under **When it wakes** or that an entry of its list waits for: the
  phone begins to charge, is unplugged, touches an NFC tag, or arrives at a place you named or leaves it. The [KT app](use-from-outside.md#the-android-app) tells it;
- you wake it.

A session you started yourself does not wake it, and neither does an answer it has
already read by looking at the session. A wake that fails, for instance
because the key is refused, is tried again after 5, 30 and 120 minutes and then
at the usual times. A model service that does not answer is no such failure: the
Gems [waits for it](#what-it-can-do), and only where you switched waiting off for the provider do
these pauses hold for it too.

`kt gems rest Ruby` interrupts its work and that of the sessions it started, and
lets it sleep until the next morning. When you say it in the morning, before its first wake,
it sleeps through that day too.

An entry of the diary tells what is new since the one before; the one of Sunday evening looks
back at the week. What still waits for your decision stands in the conversation as a card. Wakes that found nothing are one line of their day, which opens to each of them. A wake that
ran commands belongs there only when no commit, branch or file of the projects is newer than
the wake.

## Several Gems

Each Gems knows the others by name, sees in `kt_look` which session is whose, and can write
to them with `kt_send`. Such a letter wakes the other one, which answers when it is asked for
something. What arrives while it works, or right after, it reads together at its next wake; one that rests, after the rest. When two write to and fro, the
pause before each next letter doubles from `collect_seconds` on, within a day; the usual times
stay as they are, and every wake reads the letters that wait.

## What it can do

A Gems has seven tools for the whole KT: `kt_look` (what runs, what is saved, what
waits for an answer, the documentation, the settings, the tokens used, the warnings and
errors in KT's log, and which page you have open), `kt_start` (start or continue a session), `kt_send` (write to a
creature, a channel or you), `kt_change` (interrupt, stop, end, rename, archive, move to another machine, change the
model, set the times at which a creature wakes by itself, switch a tool, plugin or sub-agent of a running creature, add creatures, channels and wires), `kt_set` (change a setting you asked for),
`kt_point` (show you in the page where to press) and `kt_work` (its list and its
next time).
Besides them it has the tools of the creature it is made from, and a skill for matters with an
authority: expense claims, applications, returns, renewals. It looks up the rules in force, takes your last
accepted one as the example, fills in copies of the forms, and tells you what only you can do.

When other [machines](laboratory.md) have joined, it can start a session on one of them:
"run the tests on gpu-box, in /srv/app". The folder is one of that machine. The package
of a creature is installed there if that machine lacks it, where the account may install
packages; the files of any other creature are sent along.
Without your word for it, a session starts on this computer, and one of a project on
another machine starts there.

Nothing in a Gems waits for you. Tool approval is off in its own session and in
those it starts; if you switch the `permgate` plugin on in one of them, it stays
on. A question that you do not answer within 30 minutes closes, and the creature
decides by itself. Approvals asked in your own sessions stay yours: a Gems neither
sees nor answers them.

While the service of its model does not answer, a Gems tries again without end, every ten
minutes after the first tries, unless you switched waiting off for that
[provider](models-and-keys.md#when-the-model-does-not-answer).

Changes it thought of itself go to a branch `gem/<name>`. It works on them in its own
folder, `gems/<id>/changes`, so nothing new appears next to your projects; with an
account that is kept to its folder, in `.gems/<id>` there. This is an instruction
in its prompt, not a lock. When you have taken a change over, it removes the branch.

**What it knows of you** is a book on its page: who you are and how you like things, and a page for each subject, such as a
person, your flat, a trip. All your Gems read and write the same one, so you tell a birthday once. Each line says who wrote
it, when, and from which conversation. You can correct a line, give it a day or take it out; what it said before is kept
behind it. What you take out can be put back for seven days, then it is gone from the file. A line with a day comes up some days before and on the day, once or every year. Accounts have a book each. It is the file `book.json`
in the folder `gems`, and stays when you remove a Gems. What a Gems notes for one matter is its [memory](memory.md).

Its list is yours as well: to-dos, reminders, what you wait for. Either of you adds to it and settles it.

## Ask it about KT

"How do I add a model?", "Why does everything ask me first?", "Use this from my
phone": a Gems looks it up in the documentation of your version, sees what is set
at the moment, and answers with both. Where you set something, it gives a link that
opens the settings at that very place; in ktui and in chat apps it names the place.
Keys, tokens and passwords it only knows as set or not set.

It can also show you: a frame goes around the button or field in the page you have open,
with a line of text, and moves on when you have done that step, into another part of the
page too. Try "show me how to add my own provider".
Ask "how does Studio work?" or "how do channels work?", and it starts the lesson of that page. You do every step yourself; Esc,
Close or a click beside the frame ends it. With no page open you get a link that
begins it. Your Gems sees which part of KT is open and which of these controls are in
view, never what you type, and which session you had open last: "is this one expensive?"
means that one. Saved sessions you delete yourself: it frames their menu in
History.

Tell it to change a setting, and it does: theme, language, zoom, notifications, the
default model, the model for compaction, who writes summaries, how long log files stay,
options of tools and plugins, asking before changes, how many creatures a team may have,
packages and the libraries they come from, MCP servers, drives, the places for computer
use, updates, the process the creatures run in, whether KT starts when you log in, the
desktop app, whether messages name the open file, the config of your creatures, and a Gems itself. Every open page and ktui follow
within seconds; the desktop app takes over its own settings when its window is open. When
something needs a restart of KT, it says so. It tells you what it was, what
it is now and how to change it back, and its diary keeps both values. With accounts, it
changes what you could change on the page yourself. Keys, logins, use from outside,
accounts, removing machines and devices, and the config files that hold keys stay with you;
there it gives you the link. Saved sessions are deleted on the page only.

An [agent from outside](symbionts.md#the-whole-kt) that manages the whole KT does the same.

## What its figure does

Its figure works while it works, calls you while it has a question for you, and sleeps in
its quiet hours. After a wake a Gems may choose what the figure does until the next one, so
that you see how it went before you read a word: one sits in the rain, another shows a
thumb up. When you come back after more than ten minutes, it greets you.

## A picture of your own

KT draws a Gems as one of its small dragon girls. To use your own drawing, open its row →
**Settings** → **Look** → **Your own** (the first step when you set one up). One picture
is enough: KT moves it a little as a whole. Choose a zip file with all pictures, or one picture after the other; on a phone that is easier.
You see it act before you take it. **Download an example** on that page gives you a zip
file that works, to replace the pictures in.

| Picture | Name in the zip file | |
|---|---|---|
| Still | `still.png` | needed: stands there when nothing moves |
| Working | `working.webp` | moves while it works |
| Waiting | `waiting.webp` | calls you when it has a question |
| Idle | `idle.webp` | moves now and then |
| Sleeping | `sleeping.webp` | after three minutes without anything |
| Face | `face.png` | for small places; KT cuts one out of the still picture otherwise |
| Acts | any other name | shown now and then; `glad` after work is done, `sorry` after a failure |

- PNG, WebP or GIF; the moving ones are animated WebP, GIF or APNG. The endings may differ
  from those in the table. A KT that runs on a phone reads no WebP.
- Leave the ground transparent and draw all of them on a canvas of the same size: then
  the figure keeps its place and size from one to the next. What reaches beyond the still
  picture may do so, up to a third above it.
- Each up to 20 MB, 4096 pixels wide and high and 300 frames; a zip file up to 60 MB.

KT keeps no file as you gave it: it draws the frames anew, smaller. The pictures belong to
your account and lie in `looks` beside its sessions. In a terminal the id of a picture is
its name with `own-` before it: `kt gems set Ruby look=own-kitty`. When you delete one,
each Gems that had it gets one of KT's pictures.

## How it tells you

Too much, or the wrong things? Say so in its chat: "nothing about the blog, only money and
discounts". It keeps that, for messages, cards and diary.

One matter is one message, also when it is a card that waits for your yes: a new version of a
card you have not answered yet takes the place of the old one without a second message.

What a Gems found out always stands in its diary. While KT is open or in the tray, a
result also rings as a notification of the app on every device that allows them; a
click opens the Gems. A phone gets them [while KT is closed there](use-from-outside.md#notifications-while-kt-is-closed)
too, once you switched that on. The last step of the setup asks for these notifications and for a
chat app. Quiet hours, from 22:00 to 08:00 unless you change them in its settings, hold
results back until they are over.

In the installed desktop app, closing the window leaves KT in the tray as long as a Gems
lives there. The setup also offers to start KT with the computer; later that is
**Start at login** in [Settings → Desktop](desktop-app.md#tray-and-attention).

With `kt app`, closing the window leaves KT running without a tray icon. Open it again
with `kt app`, end it with **Quit KT** in the settings of your Gems or with
`kt app --quit`.

## In Discord

A Gems can be reached from Discord, through a bot that is yours. Discord
support comes with `kt-biome` (`kt install @kt-biome`, or **Install** in
the settings of your Gems, under Chat apps).

```
kt gems connect Ruby
```

1. Open [Discord's page for bots](https://discord.com/developers/applications), sign
   in and press **New Application**. Its name is the name people see.
2. Choose **Bot** on the left, press **Reset Token**, then **Copy**.
3. Paste the token into KT. It goes into KT's key store, and KT switches on "Message
   Content Intent" for the bot, so that it can read what you write.
4. Open the invite link that KT shows, and add the bot to a server of yours. A server
   with nobody else in it is fine.
5. Your Gems greets you there with a direct message; answer it. In a channel write
   `@Ruby hi`.

Every channel or direct message where you do step 5 becomes a **place**. There are two
kinds; KT picks the likely one and you can change it:

- `mine`: only for you. The whole conversation appears there, also what you write to
  your Gems in KT, under your name. What it does in its own wakes stays in its
  diary; its results come at the time they would ring.
- `group`: others read along. The conversation with you never appears there. Whoever
  speaks to the Gems there, with `@Ruby` or a reply, is answered there; in the rest of the
  talk it joins in only when it has something to say. What you ask there it does as if
  you had asked in KT; what others ask it takes as a wish.

In any [channel](channel-rooms.md#call-your-gems) of KT, name it with `@Ruby` or answer a message of its own, and
it comes and answers there. It can also be a member: open its conversation, add a creature and a channel, and let
it listen and write there.

You are heard everywhere, others only where you add them; who is not heard gets no answer.
To let a whole group be heard, turn on **Listen to everybody here** for that place on its
page, or use `--everybody on`; the page also names who wrote there without an answer, and
one click lets that person be heard.

```
kt gems chat Ruby                                 # the places, and who is heard
kt gems chat Ruby --place work --hear Eve         # Eve wrote there and may be heard
kt gems chat Ruby --place work --everybody on
kt gems chat Ruby --place ruby --kind mine
kt gems chat Ruby --place work --collect 30       # wait 30 s for more words
kt gems chat Ruby --place work --typing off
kt gems chat Ruby --disconnect Rubybot            # removes the bot and its token
```

Messages that come close together get one answer. In a place that is `mine` your Gems
waits until nothing has come for 2 seconds, and longer while you are typing; a group is
collected for 10 seconds. The app shows that it is typing from the moment it starts
to work; in a group only when somebody has spoken to it.

In a place that is `mine` you see the answer while it is written. Discord shows a message that
grows without ringing; the complete answer takes its place and rings. Telegram and QQ can do this
in the private chat only. `--typing off` turns it off together with the sign that it is typing.

What you write while KT is off is read when it starts. When the model is away, the bot
says so once and answers as soon as it is back. Pictures it makes come with its
answer, files up to 10 MB.

It sees emoji of servers, stickers and GIFs as pictures, each one once in a
conversation; a model without pictures reads their names. It can write the emoji of the
servers its bot is in, and those you upload for the bot on Discord's page, by name:
`:hypercat:` arrives as the emoji. It can also answer with a reaction, or reply to one of
your messages. It knows the name it has there. Your reactions
to its messages do not wake it; it reads them with your next message. KT shows the same
pictures in the conversation. A bot that was invited before KT asked for "Use External
Emoji" and "Add Reactions" gets these rights when you open its invite link again.

A voice message comes as sound for a model that hears. Any other model gets what is said in it as
text, when KT has a [model for voice input](voice.md): the same one, also when that is a service.
It is written down up to a length of ten minutes.

Other chat apps can be added by packages, see
[Custom modules](custom-modules.md#chat-apps).

## In Telegram

Telegram support comes with `kt-biome` too. The connection goes out from
your computer; no public address is needed.

```
kt gems connect Ruby --app telegram
```

1. Open [@BotFather](https://t.me/BotFather) in Telegram, send `/newbot` and answer its
   two questions: a name, and a username that ends in `bot`.
2. Copy the token it sends you and paste it into KT. KT switches "Group Privacy" off
   for the bot, so that it can read a group you add it to.
3. Open the link that KT shows and press **Start**. This tells KT that the bot is yours,
   and links your private chat.
4. For a group, open the second link and choose the group. A topic of a group is a place
   of its own.

Places, who is heard and `kt gems chat` work as in Discord. What differs:

- What you write to it in KT appears as a quote under your name, sent by the bot.
- Telegram does not tell bots that somebody is typing, and does not let them look back:
  when the connection breaks while an answer is sent, it can arrive twice.
- What you write while KT is off is kept by Telegram for 24 hours.
- It can send files up to 50 MB and read files up to 20 MB.
- The bot cannot write first: press **Start**.
- It can write the custom emoji that people used in its chats. They are drawn when
  the account that made the bot has Telegram Premium; otherwise the ordinary emoji
  appears. In a group it hears of reactions only as an administrator.
- A bot has one reader. Use one that no other program uses.

## In QQ

QQ support comes with `kt-biome` too, through an official QQ bot. The connection goes
out from your computer; no public address is needed.

```
kt gems connect Ruby --app qq
```

1. Open [q.qq.com](https://q.qq.com), sign in with QQ and press **创建机器人** (make a bot).
2. On the page of the bot copy its **AppID** and **AppSecret**, not the Token. QQ shows the
   AppSecret only once; if it is lost, make a new one there.
3. On the same page choose **WebSocket** under **事件订阅与回调地址** (how events come), and
   leave the list **IP 白名单** empty.
4. Paste both into KT. In a script give them as one line, `AppID:AppSecret`.
5. Send the bot the code that KT shows; it is in your QQ contacts as soon as you have made
   it. This tells KT that the bot is yours, and links your private chat. If it is not in your
   contacts, the link or the QR code adds it and sends the code by itself.
6. For a group, add the bot to it and write there once what KT shows: `@Ruby` and a short
   code. In QQ you have another id in every group, so this is how KT knows you there: who
   links a group with the code counts as you in it, so keep it to yourself. A code is good for
   one use. To have somebody else heard, let them write something there and click their name on
   the page, or add them with `--hear`. A bot of a personal account can join groups that you own or run.

Places, who is heard and `kt gems chat` work as in Discord. What differs:

- What you write to it in KT does not appear in QQ; its answers do.
- **Who can talk to it.** You can at once, with the QQ account that made the bot. As long as it is
  not public, enter the QQ numbers of others at q.qq.com under **开发设置** (体验号码, up to 20). QQ
  does not let the bot of a personal account become public.
- **When it may write.** A message to it can be answered for 60 minutes, four times in a
  private chat and five times in a group, or fifty times in a group that the owner of the
  bot runs. Beyond that it writes by itself, at most 1000
  messages a day to one person or group and none between 0:00 and 6:00 in China, and only
  where that is switched on: in a private chat you do that in the profile of the bot
  (**允许主动发消息**), in a group its owner or an admin opens the bot in the list of members on
  a phone (**机器人主动在群聊内发言**).
- **One message still arrives in a private chat when it is not.** QQ takes one on the day of
  your last words, one until the third day after, one until the seventh and one until the
  thirtieth. When there is more, that message says so.
- **What cannot be sent waits in KT.** The settings of your Gems and `kt gems chat` say how
  many messages wait and why, and your Gems knows it. They go out in one message after the
  next message there, or as soon as it is switched on; what is older than ten minutes says
  when it was written.
- In a group it hears only messages that mention it, unless the owner of the group lets it
  read all of them, at the same place on a phone.
- What you write while KT is off is not kept by QQ: write it again.
- Pictures and stickers appear as pictures, videos up to 30 MB as videos, everything else up
  to 200 MB as a file. Voice messages come with the words QQ has understood, and as sound for a
  model that hears. A bot cannot put
  reactions on messages in QQ.
- A bot has one reader. Use one that no other program uses.

## Settings

`kt gems set Ruby rhythm=patrol quiet_from=23:00`. Besides `name`, `purpose`,
`looks_after` (folders you care about most), `creature`, `model` and `look`:

| Setting | Default | Meaning |
|---|---|---|
| `rhythm` | `day` | See above. |
| `slots` | those of the rhythm | Usual times, such as `09:00,21:00`. |
| `wakes_on` | none | What wakes it on your phone, such as `when charging between 18:00-06:00; when tag desk`. |
| `timezone` | of the browser that made it | IANA name; empty: this computer's. |
| `steady_minutes` | 60 | Pause between two wakes of `steady`. |
| `own_ideas` | `branch` | `in_place`: its own changes may go into the project directly. |
| `browser` | `on` | It has a browser, as soon as this computer has one. `off`: none, whatever other creatures have. |
| `computer` | none | The place where it works at a screen, such as `windows.background`. None: that of every creature, if you opened one. |
| `worker` | a general one | Creature of the sessions it starts without naming one. |
| `app_notices` | `on` | `off`: results ring in no app, only in the chat apps. |
| `remembers` | `off` | `on`: a model looks once more at what happened, keeps it for later and brings it up when it matters again, in every project: the plugin `agentic_memory` of kt-biome, which KT installs for it. It uses tokens of its own whenever something new reaches it, on a small model of the same service where KT knows one. Switched off again, what is written stays. |
| `stickers` | `on` | It may end an answer with a [sticker](stickers.md) when KT has some. `off`: never. |
| `quiet_from`, `quiet_to` | `22:00`, `08:00` | Results do not ring in this time. The same time twice: no quiet hours. |
| `unanswered_minutes` | 30 | When an open question closes; 0 leaves it open. |
| `compact_at` | 200000 | Its conversation gets this long, in tokens, before it is compacted; every wake reads all of it again. A context length that you choose together with its model, at the setup or in its chat, is this same number, so what you chose last holds, at once and with every other model too. When nobody has spoken to it for an hour, it keeps only the first lines of what its tools returned before, but its notes, its list and your answers whole; the session has the full text, for you and for its `search_history`. A model that holds less compacts earlier. 0: as long as its model can hold. |
| `collect_seconds` | 10 | How long news of a session is collected before it wakes. |
| `calm_wakes_per_hour` | 6 | From this many wakes by one session on, the pause doubles each time, |
| `longest_collect_seconds` | 300 | up to this one. |
| `merge_minutes` | 15 | Times this close together are one wake. |
| `retry_minutes` | `5,30,120` | Pauses after failed wakes. |
| `longest_turn_hours` | 12 | A longer turn is stopped and tried again. |
| `unopened_results` | 3 | With this many unread results, new ones wait for the evening, unless you gave it the task. It is told at each wake which ones you have not opened, so that it does not tell them again. Writing to it counts as having read them. |
| `keep_done_days` | 14 | How long finished entries stay in the list. |
| `quote_chars` | 600 | How much of a session's answer it reads when it wakes. |

## When you change it

- **A new name** goes to its conversation and its creature too, and the sessions it started
  show it.
- **The creature it is made of** is KT's own or the one you chose. When that one gets other
  tools or another prompt, by an update of KT or by you in Studio, your Gems takes them over by
  itself: when KT starts, or when it wakes after an hour's pause. What you chose for it stays:
  name, picture, model, what it is for, the tools and plugins you switched, its conversation and
  its notes. When the files of the creature cannot be used, it goes on as it was and tells you why.

## Where it is kept

A Gems is a folder `gems/<id>/` next to your sessions: `gem.json` (description,
settings, state), its list, its results and its diary. Its conversation is an
ordinary session, which History shows with the mark of the Gems. `kt gems remove` deletes the folder and leaves every session and what is in `changes`.

When two KT run on one computer, for example the app and `kt serve`, each Gems lives in the
one that had it first. Only that one wakes it, connects its chat apps and tells you things. The
other shows it as living in another KT, and lets it live, with everything it had, within a minute
after the first one ended. Its session, like every other one that is open in the first, is
listed there as **open in another KT**.

When the file of its conversation cannot be opened, because another program holds it or the
drive is away or full, the wake fails, says why and is tried again. Only when the file is
damaged beyond repair in four wakes in a row does it begin a new conversation, and says so; when you
deleted the file, it does so at once.

With accounts on, every account has its own Gems. On a
[laboratory](laboratory.md) host they live on the host and look after all its
sessions, those that run on a worker too: they read them, write to them, answer their
questions and hear when a turn ends. While a worker is away, a message to its session waits
until it is back; a session that does not run is resumed on its own worker.

## See also

- [`kt gems`](../reference/cli.md#gems-kt-gems)
- [HTTP API](../reference/http.md#gems)
