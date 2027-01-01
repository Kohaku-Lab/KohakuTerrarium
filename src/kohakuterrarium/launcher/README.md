# launcher

Starts the packaged app. It keeps several releases of KT side by side in the folder
`runtime/`, names one of them as the one to start, and updates or repairs them.

It must run when the rest of KT does not. So nothing here imports from the rest of
`kohakuterrarium`.

| Module | What it holds |
|--------|---------------|
| `bootloader.py`, `pointer.py` | prepare the folders and hand over to the release that is named |
| `sidecar.py` | the entry of the Tauri desktop app: the server for its window |
| `terminal.py`, `interpreter_mode.py` | the entry of the one-line install; the app behaving as `python`, and how KT starts a Python of its own with its own modules only (`own_code`; see `own_module` in `utils/process/interpreter.py`) |
| `feeds.py`, `tags.py`, `downloader.py`, `urls.py`, `trust.py` | which release there is, its download, and whom to trust for it |
| `newer.py` | whether a newer release is out, and whether the desktop app has changed since the one this KT runs in, and whether an old one brings back the version the user left |
| `update_runner.py`, `tree_ops.py`, `versions.py`, `_lock.py` | installing, updating, going back; one at a time |
| `libraries/` | a release from the wheels it is made of, where its archive at GitHub does not come; whether all its files are there |
| `keeping.py`, `old_copies.py` | which releases stay to go back to, and the removal of the others by KT or by the user |
| `runtimes.py`, `listing.py` | the terminal install: its Python and launcher, a folder for each version, and its entry in the list of apps of Windows; the copy, also one for each version, that a package with a packed release runs from |
| `repair.py`, `migration.py` | the release that came with the app put back; what older apps left behind |
| `package_install.py`, `leave_app.py` | a KT from a package manager; the packed release it brings; what the Windows installer does before removing the app |
| `paths.py`, `settings.py`, `runtime_info.py`, `log.py` | folders, settings, what the page shows of all this, the log |
| `splash/window.py`, `splash/server.py`, `splash/dpi.py` | the window while the app starts |
| `outside/` | the way to the internet, for all of KT: which proxy (`proxies`, `pac`, `desktop`) and which certificates (`trust`), what stood in the way (`told`, `filters`), what programs that KT starts have to know (`programs`), downloads with the standard library alone (`fetch`, `waiting`), what the user chose as download sources (`chosen`) |
| `outside/ways/` | the other ways to what KT downloads, for all of KT: where else there is something (`table`), which way was good on this network (`remembered`), how fast one is (`watch`). Without a checksum only KT's own address stands beside the first one |
| `trouble/` | what a person reads when KT cannot start, what they do with a package manager KT does not know (`managed`), and what the one-line installers say (`installer`), in six languages |

See `packaging/desktop/README.md` for the app around it.
