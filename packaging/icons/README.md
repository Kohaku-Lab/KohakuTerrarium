# Icons

Every icon of KohakuTerrarium but the mark (below) comes from one picture, `source/figure.png`: KT, as the page shows
her on the message box. She stands on deep blue with an amber line around her.

`make_icons.py` writes all the files below. After a change of the picture, a colour or a size, run
it and commit the result; `tests/unit/packaging/test_app_icons.py` fails when a file is not what the
script writes.

```bash
python packaging/icons/make_icons.py
```

These values stand in `make_icons.py` and nowhere else; the green of "KT 測試" is `GREEN` in
`packaging/android/trial.py`.

| Part | Value |
|---|---|
| Figure | 1.27 times as wide as the tile, in the middle, its upper end at 0.03; what is outside the tile is cut |
| Ground, `GROUND` | from `#38568a` at the top to `#1a2b4b` |
| Ground of small icons, `GROUND_SMALL` | from `#5375b3` to `#284069`, so that the tile keeps its edge on a dark bar |
| Line, `OUTLINE` | `#f5b63f`, 11 pixels for a tile of 824 |
| Corners | 185 for a tile of 824 |

Simply made smaller, the face is lost. So a small icon shows less and draws it more clearly:

| Pixels | What the icon shows |
|---|---|
| up to 24 | the head, without the strands of the hair, the eyes a little larger, the line one pixel wide |
| up to 32 | the head, the line one pixel wide |
| above 32 | the icon as it was designed |

## The mark

Three places take the shape alone and give it a colour of their own: the activity bar of VS Code,
and themed icons and notifications of Android. A tile would be a plain square there, so they get
the mark: KT in one colour, her eyes open and drawn as lines. Such a place puts dark ink on a light
ground or light ink on a dark one, and lines are right on both. The drawings are outlines in
`source/mark/`:

| Drawing | For |
|---|---|
| `mark.svg` | the themed icon |
| `mark-small.svg` | the notification, the activity bar |
| `mark-24.svg` | the notification on a screen where it has 24 pixels |
| `mark-16.svg` | the compact activity bar |

`kohaku-mark.svg` of VS Code holds two of them and shows one by its own size.

Where KT chooses ground and ink itself, there is a pair with a filled face, written to `mark/`:
`light.png` in dark ink for a light ground, `dark.png` in light ink for a dark one, and a simpler
drawing of each for up to 48 pixels. On the ground of the other one the face is dark and the eyes
are light, so they are never given to a place that changes the ink. No place uses them yet.

## Which system reads which file

| File | Read by |
|---|---|
| `hicolor/*.png` | `.deb`, `.rpm` and AppImage: `/usr/share/icons/hicolor/<size>/apps/kohakuterrarium.png`. For the picture of the AppImage file itself (`.DirIcon`), linuxdeploy always takes the one of 64 pixels. The first one in `tauri.conf.json` is also the icon of the window on X11 |
| `tray/*.png` | the tray of the desktop shell, compiled in. Windows gets the exact size of its tray, Linux 32 pixels, the menu bar of macOS the largest one. All show the head |
| `app.icns` | the macOS app and its `.dmg` |
| `src/kohakuterrarium/app_icons/app.ico` | Windows: the program, its windows, the taskbar, notifications, shortcuts, both installers and the entry in Apps & features; also the window of `kt app` |
| `src/kohakuterrarium/app_icons/app.png`, `app-mac.png` | the window of `kt app` on Linux, and its place in the Dock |
| `src/kohakuterrarium/app_icons/app-*-<pixels>.png` | Briefcase's Android targets: launcher, round launcher, upper layer of the adaptive icon, splash |
| `packaging/desktop/src-tauri/setup/pictures/*.bmp` | the windows of both Windows installers: the figure on warm stone, or on white in the head of a page |
| `mark/*.png` | nothing yet: the mark for a light and for a dark ground |
| `packaging/android/template/app/src/main/res/drawable*/kt_*` | Android: the ground of the launcher icon, its shape for themed icons, and the mark of the notification in the status bar |
| `src/kohakuterrarium-frontend/public/favicon.ico` | the tab of the browser |
| `.../public/favicon.png`, `favicon-512.png` | notifications of the page, and the page installed as an app of Chrome or Edge |
| `.../public/favicon-tile-*.png` | the page on a home screen: 180 pixels on an iPhone or iPad, the others ("maskable" in `manifest.webmanifest`) on Android |
| `src/kohakuterrarium-frontend/src/design/marks/kt-mark-*.webp` | the mark in the page (`BrandMark.vue`): the rail, an empty chat, the first page, Settings |
| `docs/docs-assets/favicon.png` | the tab of the documentation |
| the pictures of the website and of the README's title (`SITE_ASSETS` and `README_IMAGES` in `make_icons.py`) | written only where these folders are |
| `extensions/vscode/media/kohaku-icon.png`, `kohaku-tab.png`, `kohaku-mark.svg` | VS Code: the extension in its list and in the stores, the tab of the page, the activity bar |

Notes on single formats:

- hicolor has no folder for other sizes: an icon outside these sizes is not found.
- Tauri puts a file named `@2x` into `<pixels>x<pixels>@2`, where a desktop expects twice as many
  pixels. Therefore there is none; a screen with a scale of 2 takes the next larger icon.
- The ico holds bitmaps up to 128 pixels and a PNG for 256, which the installers and old parts of
  Windows need.
- The macOS icon has the margins of Apple's grid, 824 of 1024 pixels; macOS 26 shrinks an icon
  without a tile and puts it on one of its own. In a list of the Finder (up to 32 pixels) the
  margin is one sixteenth, so that the face has the pixels.
- Android and "maskable" icons are cut by the system, often to a circle. There the figure is
  smaller, so that both antlers stay inside.
