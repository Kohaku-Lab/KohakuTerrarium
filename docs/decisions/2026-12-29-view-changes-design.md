# View changes: a creature shows something in the window that asked

Issue: Kohaku-Lab/KohakuTerrarium#626. How it is used:
[A conversation](../en/guides/conversation.md#let-the-creature-show-it). The parts of the
page: [frontend](../en/dev/frontend.md#views-a-creature-may-change-ktview).

## Intent

The user writes "show only errors here" or "put the graph beside this". The creature
changes the window that message came from, at once. The user sees one quiet line that says
what changed, with Undo. Every other window stays as it is.

## Decisions

- **The page owns the vocabulary.** A change is a name and an absolute value (`tab` to
  `graph`). Every one is about how things are shown, and every one can be undone. Nothing
  starts, saves or deletes something, and nothing is remembered as a choice of the user.
- **No question before it.** What can be undone with one click needs no confirmation.
- **The message carries its window.** `viewing.window` holds the name of the page
  (new at every load), the number of the message and what can be changed. So the
  creature reads the names beside the message, once, and again only when they differ.
- **Every window hears of the call, and one acts.** The call is an ordinary widget
  (`kt.view`), so it takes the way of every widget, also to a creature on another machine.
  It names the page, and only that page acts on it and answers.
- **The person comes first.** The page keeps what it showed at each message. When it has
  come to show something else since, the first call changes nothing and tells the creature
  what is shown now; the same call again does it.
- **A plain sentence when there is no window.** Ktui, chat apps, a closed window, a turn
  without a new message: the result says that nothing changed and why.

## Not part of it

- JavaScript, CSS, access to elements, pictures of the page, input to the computer.
- Windows that sent no message, and saved records without a creature.
- Views of packages: the registry of the page is internal.

## Trust

Windows of one account trust each other. The page is named by the client, so another
window of the same account could answer in its place; it could as well write the message.
From an answer the creature reads only names and values that match `[a-z][a-z_]*`, never a
free text of a client.
