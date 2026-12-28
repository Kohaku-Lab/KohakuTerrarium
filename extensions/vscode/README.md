# KohakuTerrarium for VS Code

[KohakuTerrarium](https://github.com/Kohaku-Lab/KohakuTerrarium) runs AI agents on your computer, alone or in teams. It calls them creatures. This extension puts them beside your code: it shows the page of KohakuTerrarium in the side bar or in an editor tab, and joins it with the editor.

![A creature changed a file: the chat on the left, the marked lines with Undo in the editor](https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/extensions/vscode/media/store/changes.png)

## What you can do

- **Everything of the page**: chat, the graph of your creatures, canvas, files, terminal, history and settings.
- **Creatures know what you look at**: a message says which file is open and which lines are marked. It is said once, and again only when it changed. A press on the cross beside "Looking at" leaves it out.
- **Ask about lines**: mark lines, open the context menu and choose `KohakuTerrarium` > `Ask About This`, `Fix This` or `Explain This`. The quick fixes of a reported problem hold `KohakuTerrarium: fix this problem`.
- **See what they make**: a page, document or picture a creature made (a Pearl) opens in the view and works there. A creature that uses a computer shows its screen beside your code.
- **See and undo changes**: lines a creature changed are marked in the editor, with `Undo` and `What stood here` above them. What you typed yourself stays.
- **Files open in the editor**: a file named in the chat opens in VS Code at its lines.
- **Know what waits for you**: the status bar shows how many creatures work and turns yellow when one needs your answer. A message says so when the view is hidden. The notification settings of the page turn it off.

![Marked lines with the menu Ask About This, Fix This and Explain This, and an answer about them in the chat](https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/extensions/vscode/media/store/ask.png)

![A page a creature made, in use beside the code](https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/extensions/vscode/media/store/pearl.png)

![The screen of a creature that tries something in a terminal](https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/extensions/vscode/media/store/screen.png)

![A creature asks something while its view is hidden: a message, and a number in the status bar](https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/extensions/vscode/media/store/question.png)

## Start

Press the KohakuTerrarium icon in the activity bar.

- **KohakuTerrarium is installed**: the extension runs `kt serve start` if none is running, and shows the page. It keeps running after VS Code is closed; `kt serve stop` ends it. The setting `kohakuterrarium.startAutomatically` turns this off.
- **It is not installed**: the view offers a button. It downloads KohakuTerrarium and the Python it needs from [the releases on GitHub](https://github.com/Kohaku-Lab/KohakuTerrarium/releases) and installs them for your user, without administrator rights. The button shows the line it runs, and a terminal shows what happens. Nothing is installed before you press it. You can also install it yourself with `pip install kohakuterrarium`.

The extension finds `kt` on `PATH` and where the installer puts it; `kohakuterrarium.command` names another one. It joins a KohakuTerrarium that runs on this computer already, also the one of the desktop app, which ends with the app. For one at another port of this computer use the command `KohakuTerrarium: Set the Address of KohakuTerrarium`.

In a remote window (SSH, WSL, a container, a VS Code in the browser) all of this happens on the remote computer, where your files are.

A new session starts in the folder that is open in VS Code. The [guide](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/guides/vscode.md) says more.

## Versions

The page is part of the extension. It works with every KohakuTerrarium of the same main version. When a part is missing in an older one, or the extension is the older of the two, one line says what to update; everything else goes on.

Interfaces that packages bring to KohakuTerrarium are not run inside VS Code. Their pages have a button that opens them in the browser.

## Your data

- The extension talks to the KohakuTerrarium on the computer it runs on, at `http://127.0.0.1`. It sends nothing to its makers and collects no usage data.
- It sends there what you write, and with a message the path of the file you look at, the numbers of the marked lines and their text. For files that creatures changed and that are open in VS Code it also sends the text of the editor, to find the changed lines in it. The KohakuTerrarium on your computer does not pass that text on.
- KohakuTerrarium sends your messages, and what its creatures read, to the model provider that you chose in its settings. What that provider keeps is up to its terms.
- To find KohakuTerrarium the extension reads `~/.kohakuterrarium/run/web.json` (or the folder that `KT_CONFIG_DIR` or `KT_SERVER_RUN_DIR` names), asks the local ports 8001 to 8050, and looks whether the home folder that a KohakuTerrarium names is on this computer. For the desktop app it also reads which ports are noted in `runtime/host-api` and the key file `remote-access/control.key` in the same folder. The key proves to the app that the request comes from you; it is not sent anywhere. When you protected KohakuTerrarium with a host token or accounts, the token and the login are kept in the secret storage of VS Code.
- It downloads something only when you press the install button, from GitHub.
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
| `src/host/connect/` | Finds, installs and starts KohakuTerrarium |
| `src/host/editor/` | The open file, questions about lines, and marks of changes |
| `src/host/status/` | The status bar and messages |

Documentation of KohakuTerrarium: [docs](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/docs/en). Questions and problems: [issues](https://github.com/Kohaku-Lab/KohakuTerrarium/issues).

## License

[KohakuTerrarium License 1.0](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/LICENSE).
