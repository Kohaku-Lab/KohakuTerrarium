# KohakuTerrarium for VS Code

Work with the creatures of [KohakuTerrarium](https://github.com/Kohaku-Lab/KohakuTerrarium) beside your code. The extension shows the page of the KohakuTerrarium on your computer in the side bar or in an editor tab, and joins it with the editor.

## What you can do

- **Everything of the page**: chat, the graph of your creatures, canvas, files, terminal, history and settings.
- **Creatures know what you look at**: a message says which file is open and which lines are marked. It is said once, and again only when it changed. A press on the cross beside "Looking at" leaves it out.
- **Ask about lines**: mark lines, open the context menu and choose `KohakuTerrarium` > `Ask About This`, `Fix This` or `Explain This`. The quick fixes of a reported problem hold `KohakuTerrarium: fix this problem`.
- **See and undo changes**: lines a creature changed are marked in the editor, with `Undo` and `What stood here` above them. What you typed yourself stays.
- **Files open in the editor**: a file named in the chat opens in VS Code at its lines.

## Start

1. Install KohakuTerrarium: `pip install kohakuterrarium` (Python 3.10 or newer).
2. Start it: `kt serve start`. The desktop app of KohakuTerrarium does as well.
3. Open KohakuTerrarium in the activity bar.

The extension finds the KohakuTerrarium of this computer by itself. If yours runs at another port, use the command `KohakuTerrarium: Set the Address of KohakuTerrarium`. In a remote window (SSH, WSL, a container, a VS Code in the browser) the extension runs on the remote computer and finds the KohakuTerrarium there.

A new session starts in the folder that is open in VS Code.

## Versions

The page is part of the extension. It works with every KohakuTerrarium of the same main version. When a part is missing in an older one, or the extension is the older of the two, one line says what to update; everything else goes on.

Interfaces that packages bring to KohakuTerrarium are not run inside VS Code. Their pages have a button that opens them in the browser.

## Your data

- The extension talks to the KohakuTerrarium on the computer it runs on, at `http://127.0.0.1`. It sends nothing to its makers and collects no usage data.
- It sends there what you write, and with a message the path of the file you look at, the numbers of the marked lines and their text. For files that creatures changed and that are open in VS Code it also sends the text of the editor, to find the changed lines in it. The KohakuTerrarium on your computer does not pass that text on.
- KohakuTerrarium sends your messages, and what its creatures read, to the model provider that you chose in its settings. What that provider keeps is up to its terms.
- To find KohakuTerrarium the extension reads `~/.kohakuterrarium/run/web.json` and asks a few local ports. When you protected KohakuTerrarium with a host token or accounts, the token and the login are kept in the secret storage of VS Code.
- Links open in your browser only when you press them.
- Pages and apps that a creature writes run in a closed frame. They may load things from the web, as in the browser.

## Source and build

The source is in [`extensions/vscode`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/extensions/vscode), and that of the page in [`src/kohakuterrarium-frontend`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/src/kohakuterrarium-frontend). To build the package (Node 22 or newer):

```bash
cd src/kohakuterrarium-frontend && npm ci
cd ../../extensions/vscode && npm ci && npm run package
```

`npm test` runs the tests. [RELEASING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/extensions/vscode/RELEASING.md) says how a version reaches the stores. `node scripts/build.cjs --code` builds all but the page.

| Folder | What is there |
| --- | --- |
| `src/bridge/` | Runs in front of the page: its requests, sockets, pictures and downloads go through the extension |
| `src/host/page/` | Shows the page and carries out what it asks for |
| `src/host/connect/` | Finds KohakuTerrarium |
| `src/host/editor/` | The open file, questions about lines, and marks of changes |

Documentation of KohakuTerrarium: [docs](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/docs/en). Questions and problems: [issues](https://github.com/Kohaku-Lab/KohakuTerrarium/issues).

## License

[KohakuTerrarium License 1.0](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/LICENSE).
