# KohakuTerrarium web frontend

The Vue 3 page that `kt serve`, `kt web` and the desktop app show. JavaScript only. The build goes to
`src/kohakuterrarium/web_dist/`.

```bash
npm install
npm run dev            # hot reload, proxies to the Python API
npm run test           # vitest
npm run format:check
npm run lint
npm run build
```

How the parts work (session layout, sockets, theme): [docs/en/dev/frontend.md](../../docs/en/dev/frontend.md).

## Tree

```
src/
├── main.js, App.vue                 # start, router, the frame of the page
├── style.css, print.css, fonts.css  # theme variables, the printed page, fonts
├── features/                        # one folder per subject
│   ├── session/                     # a session: its pages, dock, side views, phone and touch layout
│   ├── chat/                        # transcript, messages, tool calls, composer, markdown, widgets
│   ├── shell/                       # list on the left, tabs, new session, palette, windows, updates
│   ├── graph/                       # the graph of a session, the live graph
│   ├── gems/                        # Gems
│   ├── symbionts/                   # outside agents that manage the whole KT
│   ├── connect/                     # the one entry: Claude Code, Codex, agy … in a team, a session, or managing KT
│   ├── guests/                      # outside agents invited into a session
│   ├── drives/                      # drives
│   ├── canvas/                      # canvas cards
│   ├── converter/                   # what opens sounds and videos: offered in the chat, its settings
│   ├── memory/                      # memory of a creature
│   ├── history/                     # saved sessions and their viewer
│   ├── studio/                      # creature and module editing
│   ├── editor/                      # Monaco and Vditor
│   ├── catalog/                     # packages and the marketplace
│   ├── models/                      # model list and switcher
│   ├── settings/                    # the settings page
│   ├── setup/                       # first-run guide
│   ├── accounts/                    # sign-in, accounts, hosts
│   ├── cluster/                     # choosing a machine, machines that are away
│   ├── lab/                         # the start page: recent sessions, start a new one
│   └── attention/                   # toasts and notifications
├── design/                          # controls and layout parts without a subject
├── platform/                        # what every feature needs and that knows none of them
│   ├── api/ ws/ hosts/              # HTTP client, sockets, which host the page talks to
│   ├── desktop/ device/ clipboard/  # desktop bridge, screen and input kind, clipboard
│   ├── i18n/ theme/ prefs/ time/    # languages, dark mode, preferences, clocks
│   └── links/ navigation/ pageVersion/ scope/
├── ext/                             # host of UI extensions, their kinds, overlays, the SDK
└── public/chat/                     # what the shared chat package offers to other apps
```

## Where a new file goes

1. **Into the feature whose subject it is about**, whatever it is: component, store, API call, helper. There are no
   common folders for components, stores or utils.
2. A Pinia store and its helpers go into the feature's `store/`. The other subfolders are named after a part of the
   subject (`composer/`, `tabs/`), not after a kind of file.
3. **Used by several features?** Leave it in the feature it is about and import it from there. It goes to `design/` only
   if it draws something without a subject, and to `platform/` only if it knows no feature.
4. A new subject gets a new folder in `features/`.
5. A test lies beside the file it tests: `name.js`, `name.test.js`.
6. A folder holds about 25 files at most. Split it by subject before that.

## Who may import whom

| Folder              | Imports                                                    |
| ------------------- | ---------------------------------------------------------- |
| `platform/`         | `platform/`                                                |
| `design/`           | `design/`, `platform/`                                     |
| `features/`, `ext/` | all of the above and each other                            |
| `public/chat/`      | the parts of `features/`, `ext/` and `platform/` it offers |

Tests may import from anywhere. Use `@/` for a file in another folder (`@/platform/api/api.js`).

The VS Code extension (`extensions/vscode/`) holds a build of this page. `platform/desktop/vscode/`
is what the page knows about VS Code: `editor.js` talks to the extension, `inbox.js` takes what it
sends, `versions.js` compares the page with the KohakuTerrarium it shows.
