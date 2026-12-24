---
title: Splitting tabs side-by-side
summary: Split the main area of the web page into groups of tabs, side by side.
tags:
  - guides
  - frontend
---

# Splitting tabs side-by-side

The main area of the page can be split into multiple
**tab-groups**, VSCode-style. Each group is a full tab strip with its
own active tab, and groups can host *any* kind of tab, so you can put
a session next to another one next to the Lab, all visible at once.

Splitting is **always available**; there is no flag or toggle. If you
never split, you see exactly one group with one tab strip; the gestures
below work the whole time.

> Splitting applies to the desktop / wide layout. On the compact
> (mobile) shell tabs stay a single strip.

## Splitting a group

- **Drag a tab to the edge of any group's body**: the *left / right /
  top / bottom* 25 % edge zone, and that group splits in the
  corresponding direction, with the dragged tab landing in the new
  sibling group. A drop-zone tint shows where the split will land.
- **Keyboard:** `Ctrl+\` splits the focused group horizontally (new
  group on the right); `Ctrl+Alt+\` splits it vertically (new group on
  the bottom).

The focused group is outlined; click anywhere in a group to focus it.
New tabs (the `+` menu, or opening a creature / session) open into the
focused group.

## Moving tabs between groups

- Drag a tab onto **another group's tab strip**, or the **center** of
  another group's body, to move it into that group.
- Drag a tab **within its own strip** to reorder it.

When a group loses its last tab it collapses automatically and its
sibling expands to fill the space.

## Resizing

Drag the divider between two groups to change their split ratio. The
ratio is clamped so neither side drops below 10 %.

## Closing

- Close a tab with its `×` (or middle-click). If that empties a group,
  the group collapses.
- `Ctrl+Shift+W` closes the whole focused group (only when more than
  one group exists; you can never end up with zero groups). The
  Lab is never closed; if it lived in the closed group it
  relocates to a surviving group.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `Ctrl+\` | Split the focused group horizontally (new group on the right). |
| `Ctrl+Alt+\` | Split the focused group vertically (new group on the bottom). |
| `Ctrl+Shift+W` | Close the focused group (when more than one exists). |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Cycle focus to the next / previous group in tree order. |
| `Ctrl+1` … `Ctrl+9` | Focus the Nth group in tree order. Active only while there are two or more groups; with one group, or while a session has the focus, these keys go to the session tabs. |

The keys do nothing while you write in a text box; click beside it first.
Two conversations of the same session also fit into its Chat page: see
[Two conversations at once](multi-chat.md).

## Back and Forward

In a browser, Back and Forward lead through the tabs, sessions and pages of
Studio in the order you opened them, also after a reload. Back closes an open
dialog first; a dialog is no step of its own, and neither is a click into
another group. The desktop app and VS Code have no such buttons.

## Persistence

Your tab-group layout is saved per browser (localStorage) and restored
on the next visit, including which groups exist, their split ratios,
and which tab is active in each. Layout is intentionally not part of the
URL; bookmark the route, not the arrangement.
