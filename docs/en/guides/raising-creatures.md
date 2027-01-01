---
title: "Studio: raise a creature"
summary: "Say what a creature shall do, try it on your own files, say what was wrong, change every part by hand, and start a conversation with it."
tags:
  - guides
  - interface
  - studio
  - creature
---

# Studio: raise a creature

**Studio** is where you make creatures, by talking or by hand. One sentence is enough to begin.

<img class="when-light" src="../pictures/studio-say-light.webp#gh-light-mode-only" alt="The first page of Studio: What shall it do? with a sentence written in it and the button Raise it" width="320">
<img class="when-dark" src="../pictures/studio-say-dark.webp#gh-dark-mode-only" alt="The first page of Studio: What shall it do? with a sentence written in it and the button Raise it" width="320">

The **keeper**, a creature of KT, builds what you ask for and tries it. You try it too and say what was wrong. The page of a creature
shows both:

<img class="when-light" src="../pictures/studio-light.webp#gh-light-mode-only" alt="The page of a creature in Studio: what wakes it, who it is and what it is made of; at the right the conversation with the keeper, and a tab to try it" width="800">
<img class="when-dark" src="../pictures/studio-dark.webp#gh-dark-mode-only" alt="The page of a creature in Studio: what wakes it, who it is and what it is made of; at the right the conversation with the keeper, and a tab to try it" width="800">

| | |
|---|---|
| **The design** | What wakes it, the creature with its model, where its result goes; who it is; its tools, sub-agents, skills, plugins and MCP servers. You change each where it stands |
| **Keeper** | Say what should be different |
| **Try** | Talk with it as it is now |

A first one step by step, with a tool of your own and a package: [First package in Studio](../tutorials/first-package-in-studio.md).

## Where it is

| What you want to do | Where |
|---|---|
| Begin one | **Studio** at the top of the left column → **What shall it do?** → **Raise it** |
| Tell the keeper what to change | The creature → **Keeper** |
| Talk with the creature | The creature → **Try** |
| See what it is made of, change it by hand | The page of the creature; a click opens a part |
| Give it a tool, a sub-agent, a skill, a plugin or an MCP server | The **+** at each kind under **What it is made of** |
| Give it another name, or say what it is for | Click the name at the top, or the sentence below its picture |
| Give it another picture | Click the picture |
| See how it came to what it is, go back, compare | **How it came to this** at the top |
| Make it a team, or one creature again | Say it to the keeper; **Back to one** beside **Who is in it** |
| Work with it | **Start a conversation** at the top right |
| Change how it compacts, searches or calls tools | **More settings** at the end of its page |
| Open one, start a conversation with it, copy, rename or delete it | **⋯** on its card or a right click, on the first page or in the left column |
| Delete one, or bring it back | **⋯** on its card, or a right click → **Delete**; **Recently deleted** on the first page |
| Make one from a session you have | Right-click the session in the left column → **Make a creature of this** |
| Keep a team from a session you have | The same menu → **Save this team…** |

Both keep the creature as it works in the session: the tools, sub-agents and plugins you turned off
or on, their options, its MCP servers, times and model. What you chose for every creature stays in
your settings; where the session has something else, that is kept with the creature. A message names
what is not kept, such as a tool of the team that you turned off.

A tool, sub-agent or plugin that is not there any more, because its package is gone, say, is marked
under **What it is made of**. Click it to read why and to take it out; the rest is saved as always.
One that comes from the creature this one is built on is taken out there: a button opens it.

In [ktui](ktui.md), `/studio` lists your creatures. There you raise one, change one by talking with its
keeper, try it, rename it, start a session of it, or make one of the creature you are talking with. The
parts and their files are on the page.

On a phone and on a tablet held upright the design, the keeper and the try are three tabs at the
bottom. A dot on one of them says that something changed there.

## Say what you want

One sentence is enough: *Every month, go through my bank statements and tell me what costs
more than before.* The keeper decides what you left open, says what it assumed, and asks only
what it cannot find out. It names the creature, writes who it is, gives it tools, writes one
when KT has none for the job, and tries the result with a message of its own.

Inside the folder of the creature and the folder made for its trial nothing asks for
permission. What leaves them, a file elsewhere or a program to install, waits for your answer
as [your setting](asking-before-changes.md) says. You may leave the page while it works: in
the list of creatures a turning ring means that one is at work, a dot that one waits for you.

## What only you have

Some creatures need an account, a password or a key: one that reads your mail, for example.
Then a field for each stands above both conversations, and the keeper says what goes in and
where you get it. Do not write a password into the conversation. What you put into a field is
kept with your API keys on this computer; the files of the creature and its sessions only have
the name of it. You change or remove it under **From you**, below the parts.
In ktui it is **From you** at the creature in `/studio`.

In the config it is a `${NAME}`, so the value also counts for every other creature that names
it, and before a variable of the same name in the environment. On a KT with accounts, an
administrator fills in these fields.

## Try it

<img class="when-light" src="../pictures/studio-try-light.webp#gh-light-mode-only" alt="A trial: a message asked by the keeper, and the answer of the creature" width="320">
<img class="when-dark" src="../pictures/studio-try-dark.webp#gh-dark-mode-only" alt="A trial: a message asked by the keeper, and the answer of the creature" width="320">

**Try** is a trial: a conversation with the creature as its files are now, which is not among your
conversations in **History**. For one that is, see [Start a conversation](#start-a-conversation). A message above which stands
**Asked by your keeper** came from the keeper while it was testing. Above each answer stands who
gives it: **Keeper** on the one side, the face and the name of the creature under **Try**.

The creature works in an empty folder of its own at first. When your sentence speaks of a
folder of yours, the keeper asks which one before it builds anything. To try it on something real, use
the folder button at the top of **Try** and choose yours. There it asks before it changes
something, if your KT asks.

## Say what was wrong

<img class="when-light" src="../pictures/studio-changed-light.webp#gh-light-mode-only" alt="The text Who it is, marked with: the keeper just changed this, and Take back" width="320">
<img class="when-dark" src="../pictures/studio-changed-dark.webp#gh-dark-mode-only" alt="The text Who it is, marked with: the keeper just changed this, and Take back" width="320">

Go to **Keeper** and say it in your words: *The table is too long, I only need what went up.*
The keeper has read what you tried. It changes the part the fault came from and sends the same
message again.

**Not right** above the trial takes you there. The keeper also sees which part you have open, so
"this tool" is enough.

What it does counts at once. Beside each thing it touched stands **the keeper just changed this**,
and what it wrote is marked in the text. **Take back** makes that one thing what it was and leaves
the others, and what you typed since.

When its files cannot be read or it does not start after a change, the page says why. **Let the
keeper mend it** beside it has that repaired.

## Change it by hand

The page shows a turn of the creature, from left to right: what wakes it, the creature with the
model it thinks with, and where its result goes. Below stand who it is and what it is made of:
tools, sub-agents, skills, plugins and MCP servers. You write right where the text stands. Nothing
has to be saved.

The **+** at a kind opens the shelf: what comes with KT, what your packages bring and what you made,
and how much each adds to what the creature reads every time. **Add** puts it in. When nothing fits,
**Let the keeper make one**, or **Write it myself**.

A click on a part opens its page:

<img class="when-light" src="../pictures/studio-tool-light.webp#gh-light-mode-only" alt="The page of a tool: what it is given, what comes back, and Try it alone" width="390">
<img class="when-dark" src="../pictures/studio-tool-dark.webp#gh-dark-mode-only" alt="The page of a tool: what it is given, what comes back, and Try it alone" width="390">

- **A tool**: what it is given and what comes back, when to use it, and beside that **Try it alone**,
  which calls it once with what you fill in, in the folder of the trial. Below stands its code,
  which you change right there when it is yours.
- **A plugin**: where in a turn it steps in, its settings (the question mark beside one tells its
  name, type and default), and **With it and without it**: the
  creature answers the same question twice, and both answers stand beside each other.
- **A sub-agent**: who it is, when it is sent, its tools and its model.
- **A skill**: its text, and when the creature reads it.
- **An MCP server**: how it is reached and what it can do.

A part that does not say what it is for says so, and **Write a sentence** beside it takes you to the
place. The creature chooses its tools and sub-agents by that sentence.

Each page ends with who else in the project has the part: code that several creatures share changes
for all of them.

A tool that comes with KT or a package is not changed for everybody: **Make its own one** has the
keeper write a version that only this creature has.

**More settings**, the last line of the creature, has what is seldom changed: which model writes the
summary when a conversation gets long, and when; how it searches earlier conversations; how it
writes its tool calls, how many messages its model sees, what it is built on, and its version.
Closed, the line says only what is not as usual.

## When one is not enough

Another creature is worth it when two things shall happen at the same time, when one shall not see
what the other sees, or when it lives on another computer. To be able to do one thing more, a tool is
enough.

Say it to the keeper: *Somebody for the orders too.* It raises the second one at once, and the page
shows the team in its jar: you beside it, its channels, its creatures, and a line for every way they
talk. The conversation with the keeper and the trial go on. As long as nothing else was changed,
**Back to one** makes it the one creature it was; the files of the other stay.

- **What this team does** is one sentence, written where it stands.
- **Who is in it** lists them. A click on one opens its page: there you change it like any other
  creature, and below stands whom it hears and where its result goes. **Take … out of the team** is there
  too. When only one is left, the team is that creature again.
- **How they talk** has the channels, and who hands its result to whom. For another way, press
  **Add a way** and say it to the keeper.
- Under **Try** you talk with each of them or in a channel, where `@name` calls one.

A member that comes from a package, or that is written in the file of the team, has no files here to
change. **Make one of your own** has the keeper make one that is like it.

The team is a folder too, `terrariums/<name>/`, and its members keep theirs under `creatures/`. How
its file is written is in [Terrariums](terrariums.md).

## Go back, or compare two generations

Every change makes a new generation, and the earlier ones are kept. **How it came to this** lists
them, each with what was asked for. **Back to then** makes the creature what it was. **Compare with
now** loads that generation beside the one you have now. What you write in the
box below goes to both; it stands once, with both answers beside each other below it. How an
answer came about, its thinking and its tools, is one line that opens. The messages you tried
last stand above the box: press one to ask it again, or **Ask all again**.

At the top of each side you choose which generation it is. **Keep this one** makes the creature
what that side is; what it was until then stays in the list, so you can go back again.
**Leave** changes nothing.

Each side works in a copy of the trial folder. A folder with more than 5,000 files or 200 MB is
not copied: then both work in it, and the page says so.

## Start a conversation

**Start a conversation** at the top right begins a session of the creature, like any other session:
it stays in **History**, and the creature works in the folder you choose. The dialog shows the
description of the creature, and with it what it expects to find in the folder you choose.

A creature that wakes by itself says there when it does so next, and so does the empty
conversation of its session. It wakes while KT is open and its session is running; the desktop
app may stay in the tray.

Say to the keeper when it shall wake, or set it yourself with the **+** at **What wakes it**: **Wake it at
intervals**, or **Wake it at a time**, every day, on certain weekdays or on certain days of the
month, the last one too. How that is written in its config is in [Configuration](configuration.md).

In **Try** the clock does not wake it. **Wake it now, as at 08:00** above the conversation sends
the creature exactly what it is told at that time, so that you see what it does then.

A running session keeps what it began with. After a change in Studio, **Start a
conversation** begins another.

## Where these conversations are

The talk with the keeper, the trials and the comparisons belong to the creature: you find them on
its page in Studio, and the search does while Studio is open. **History**, the projects, **Stats**, the terminal and a [Gems](gems.md) leave them out. In
**History** the eye beside the search shows them, marked **Studio** with the name of the creature.
What they cost is counted, as one line **Studio** (see [Cost](cost.md)).

## Parts, projects and packages

- **Triggers, inputs, outputs, tools, sub-agents and plugins** of a workspace each have an editor: a form or the whole file, parameters, hooks,
  documentation, options, **Check**, and which creatures use it.
- **Open any folder** as a workspace, or an installed package. From a package you copy a part to change it.
- **Make a package…** puts what you made into one for another computer. [Packages](packages.md)

## Delete one

**⋯** on a card of the first page, in the left column or at the top of the page of a creature, a team or a part has
**Delete**; a right click opens the same menu. It is gone from every list at once, with all that is in its folder, also what
you put there yourself.

It can be brought back for 30 days: with **Restore** in the notice right after, or later under **Recently deleted** on the
first page of Studio. It comes back to its folder as it was, with its picture and the talks with it in Studio. When something
else has its name by then, it gets a number behind it. The number of days is the same as for sessions
([Settings](settings.md) → **Files** → **Recently deleted**), and the room can be emptied there. With 0 days you are asked first, and it is gone at once.

What else used it:

- **Conversations** with it stay and go on, also those that sleep. They have a copy of its settings and its prompt. Its own tools
  work in them for as long as it can be brought back; after that such a conversation goes on without them.
- **Creatures, teams and Gems built on it** are named in the notice. Their cards say what is missing until it is back or
  you build them on something else.
- **A new conversation** that would begin with it begins with another one, and says so.

What an installed package brought belongs to the package: there the menu leads to the **Library**, where you remove the
package. In a package that is a link to a folder of yours you delete like anywhere else.

## Its files

A creature is a folder: `creatures/<name>/` of the workspace, with `config.yaml`,
`prompts/system.md` and the code of its own tools. Change them with any editor and the trial
takes the change over when it has answered. How they are written is in
[Creatures](creatures.md); how they become a package for others in [Packages](packages.md).

## See also

- [First package in Studio](../tutorials/first-package-in-studio.md)
- [Ask before changes](asking-before-changes.md)
- [Gems](gems.md): creatures that look after your whole KT
