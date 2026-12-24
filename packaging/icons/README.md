# Icons

Every icon of KohakuTerrarium comes from the two pictures in `source/`:

- `figure.png`: the whole figure
- `bust.png`: the same figure, closer and without the cup

`make_icons.py` writes all the files below. After a change of a picture or of a size, run it and
commit the result; `tests/unit/packaging/test_app_icons.py` fails when a file is not what the
script writes.

```bash
python packaging/icons/make_icons.py
```

| Pixels | What the icon shows |
|---|---|
| up to 24 | the face with the antlers, from `bust.png` |
| up to 64 | the bust |
| above 64 | the whole figure |

## Which system reads which file

| File | Read by |
|---|---|
| `hicolor/*.png` | `.deb`, `.rpm` and AppImage: `/usr/share/icons/hicolor/<size>/apps/kohakuterrarium.png`. For the picture of the AppImage file itself (`.DirIcon`), linuxdeploy always takes the one of 64 pixels. The first one in `tauri.conf.json` is also the icon of the window on X11 |
| `tray/*.png` | the tray of the desktop shell, compiled in. Windows gets the exact size of its tray, Linux 32 pixels, macOS the largest one |
| `app.icns` | the macOS app and its `.dmg` |
| `src/kohakuterrarium/app_icons/app.ico` | Windows: the program, its windows, the taskbar, notifications, shortcuts, both installers and the entry in Apps & features; also the window of `kt app` |
| `src/kohakuterrarium/app_icons/app.png` | the window of `kt app` on Linux and macOS |
| `src/kohakuterrarium/app_icons/app-*.png` | Briefcase's Android targets: launcher, round launcher, adaptive foreground, splash |
| `favicon.ico`, `favicon.png` | the web page and the documentation |
| `favicon-tile-*.png` | the web page on a home screen: 180 pixels on an iPhone or iPad, the others through `manifest.webmanifest` on Android and for an installed page of Chrome or Edge |

Notes on single formats:

- hicolor has no folder for other sizes: an icon outside these sizes is not found.
- Tauri puts a file named `@2x` into `<pixels>x<pixels>@2`, where a desktop expects twice as many
  pixels. Therefore there is none; a screen with a scale of 2 takes the next larger icon.
- The ico holds bitmaps up to 128 pixels and a PNG for 256, which the installers and old parts of
  Windows need.
- The macOS icon has the margins of Apple's grid. It stands on a light blue
  tile, `MAC_TILE` in the script: macOS 26 shrinks an icon without a tile and puts it on
  one of its own.
- An adaptive Android icon keeps the head inside the part that every launcher mask shows; the
  lower end of the figure lies outside all masks.
