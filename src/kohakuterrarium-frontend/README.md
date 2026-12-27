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

The dev server listens on this computer only. For a phone on your network: `npm run dev -- --host`. That
opens the API with it, because the page passes `/api` and `/ws` on.

What a test file asks for is what it pays for, 860 times in a whole run:

- `vitest.setup.js` brings the English texts. A test that shows another language loads it first,
  `beforeAll(() => loadLocale("de"))`; without that it reads English.
- A test of pure functions begins with `// @vitest-environment node` and gets no page.

How the parts work (session layout, sockets, theme): [docs/en/dev/frontend.md](../../docs/en/dev/frontend.md).

## Tree

```
src/
├── main.js, App.vue                 # start, router, the frame of the page
├── style.css, print.css, fonts.css  # theme variables, the printed page, fonts
├── structure.json                   # the order of the folders: who may import whom
├── platform/                        # API client, sockets, languages, theme, hosts, desktop bridge; knows no feature
├── design/                          # controls, form fields and layout parts without a subject
├── state/                           # what several features ask and none of them draws; no components
│   ├── sessions/                    # running and saved sessions, their members, projects and names
│   ├── tabs/ settings/ palette/     # what is open and where it is
│   ├── machines/ gems/ setup/       # machines, Gems, how far the first run is
│   └── attention/ waiting/ resume/ newSession/ message/ connect/
├── features/                        # one folder per subject, with its components, stores and helpers
│   ├── shell/                       # the frame: list on the left, tabs, phone shell, palette, windows
│   ├── session/                     # a session: its pages, dock, side views, members, phone layout
│   ├── chat/                        # transcript, messages, tool calls, composer, inline UI, rooms
│   ├── graph/ budding/ canvas/ drives/ memory/ screen/ files/ editor/  # what stands beside a chat
│   ├── lab/ history/ waiting/ newSession/ find/ places/         # ways to a session and to a page
│   ├── settings/ setup/ accounts/ models/ cluster/ update/      # settings, first run, sign-in, machines
│   ├── catalog/ studio/                                         # packages, creature and module editing
│   ├── gems/ symbionts/                                         # who looks after the whole KT
│   ├── connect/                                                 # Claude Code, Codex, agy … in a team, a session, or managing KT
│   ├── markdown/ pageFrame/ pictures/ stickers/ looks/ voice/   # text, pages and pictures in a message
│   ├── triggers/ room/                                          # when a creature wakes; when it reads a channel
│   └── phone/ questions/ attention/ pointing/ terminal/ installs/  # parts that many of the others show
├── ext/                             # the host of UI extensions, their kinds, overlays, the SDK
└── public/chat/                     # what the shared chat package offers to other apps
```

## Where a new file goes

1. **Into the feature whose subject it is about**, whatever it is: component, store, API call, helper. There are no
   common folders for components, stores or utils.
2. **Several features ask for it and it draws nothing?** Into `state/`, in the folder of its subject.
3. **Several features show it?** A feature of its own, which stands before them in the order. It goes to `design/` only
   if it has no subject, and to `platform/` only if it knows no feature.
4. A feature that only has to show a part of another one gets it from its caller: as a slot, a prop, or a component the
   shell registers at the start.
5. A new subject gets a new folder in `features/` and a place in the order.
6. A test lies beside the file it tests: `name.js`, `name.test.js`.
7. A folder holds at most 20 files without tests. Split it by subject before that, never by kind of file.

## Who may import whom

`src/structure.json` has all folders in one order. A folder imports its own files and those of the folders before it:
`platform` and `design` stand first, `state` near them, `session` and `shell` last. `src/structure.test.js` reads the
imports and fails for one that goes the other way, for a circle between files, for a component in `state/`, and for a
folder that is too large or holds a single file without a reason in `structure.json`.

Tests may import from anywhere. Use `@/` for a file in another folder (`@/platform/api/api`). Nothing in the app imports
`public/chat/`.

The VS Code extension (`extensions/vscode/`) holds a build of this page. `platform/desktop/vscode/`
is what the page knows about VS Code: `editor.js` talks to the extension, `inbox.js` takes what it
sends, `versions.js` compares the page with the KohakuTerrarium it shows.
