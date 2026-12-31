# KohakuTerrarium 3.0.5

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.4](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.4). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

Many thanks to @SLAPaper, whose three reports (#884, #885, #886) are most of this version.

## What is new

### The page

- The files a turn changed stand in one line under the answer, with **Undo this turn** beside them. Press the line to see each file. When commands changed files too, the line says that those stay (#886).

### The terminal interface

- A short or narrow terminal, such as a pane beside your editor, shows more of the conversation. In a short one the tabs, the frame of the input box and the line of keys give way first (#885).
- A question stands there once, with its answers side by side when they fit. In a narrow terminal long answers go on in the next row instead of being cut (#885).
- A permission shows which file or command it is about, however small the terminal is (#885).
- Your draft and the answer you are on stay when you change the size (#885).

## Fixes

- Speaking by the keyboard works on a Mac: press or hold `⌃⇧V` (Control, Shift, V). macOS may keep the old keys, `⌃⇧Space`, for switching the keyboard language. The other systems keep `Ctrl+Shift+Space` (#884).
- On a Mac, the list of keyboard shortcuts shows the signs of a Mac keyboard: `⌃`, `⌥`, `⇧`, `⌘` (#884).
- The desktop app shows the words of installed packages. Before, the names of the texts could stand there instead (thanks to @DNLINYJ).
- On Linux and macOS, a program that a creature runs can be stopped with Ctrl+C, also when a script started KT in the background with `&`.
