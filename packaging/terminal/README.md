# Terminal install

The one-line installers and what they download.

| File | What |
|---|---|
| `install.sh` | Linux / macOS: `curl -fsSL .../manifests-stable/install.sh \| sh` |
| `install.ps1` | Windows: `irm .../manifests-stable/install.ps1 \| iex` |
| `build_runtime.py` | Builds `kt-runtime-<platform>.tar.gz` (`.zip` on Windows) + `.sha256`: the pinned Python (`../desktop/python-runtime.json`) and the launcher package, staged with the desktop app's helpers (`../desktop/stage_runtime.py`) |
| `build_setup.py`, `setup.nsi` | Builds `kt-<version>-win-x64-setup.exe`: that runtime with one packed release in a setup program, for winget |
| `build_portable.py` | Builds `kt-<version>-macos-arm64.tar.gz`: that runtime with one packed release, for Homebrew. KT runs from a copy of both in the home folder, so that an upgrade leaves an open KT its files |

## Without GitHub

When GitHub does not answer, or sends less than 50 KB a second, the installers take the same
runtime in two parts: the pinned Python from npmmirror, and `kt-bootstrap-<platform>` (all
the rest) from `terrarium.kohaku-lab.org/get/releases/<channel>/`. `kt-parts-<platform>.txt`
there names both with their SHA-256. `KT_DOWNLOAD_SOURCES=china` begins with them. The
launcher then installs the release from the wheels it is made of, which the channel manifest
names with their SHA-256 (`launcher/libraries/wheels.py`). A base of one's own (`KT_INSTALL_BASE`) is
the only place asked.

## How an install goes

1. On Linux, `install.sh` first refuses a system without glibc 2.28 or newer (`MIN_GLIBC`,
   the same as `GLIBC_FLOOR` in `scripts/build_release_tree.py`) and names the pip way.
   The installer downloads `kt-runtime-<platform>` from the channel's fixed release
   (`manifests-<channel>`), checks its sha256, and unpacks it into
   `~/.kohakuterrarium/runtime/terminal/<first 12 of the checksum>/` (`python/`,
   `bootstrap/`, and `archive.sha256`, the checksum of the archive). When a runtime with
   the published checksum is there and starts, this step is skipped.
2. It runs `python -m kohakuterrarium.launcher --install --channel <channel>`: the launcher
   reads the channel manifest, downloads the release tree for the platform, checks and
   activates it in `~/.kohakuterrarium/runtime/versions/` (shared with the desktop app),
   with progress on stderr (`KT_LAUNCHER_TERMINAL=1`).
   The launcher also names the runtime in `runtime/terminal/current`.
3. `kt shims install` runs through the launcher, with `KT_PYTHON` / `KT_BOOTSTRAP_DIR`
   naming the runtime, and writes `kt`, `kt-ui`, `kt-cli`, `kt-tui`, `kt-link` wrappers into
   `~/.local/bin` (Windows: `%LOCALAPPDATA%\KohakuTerrarium\bin`, added to the user PATH;
   there `--install --add-commands` of step 2 runs it). It then points what starts at login
   and the hooks of outside agents at this runtime.
4. When `~/.local/bin` is not on PATH, `install.sh` adds one marked line to the start file
   of the user's shell. `KT_NO_MODIFY_PATH` prints the line instead.
   `kt shims check` then asks a shell like the user's for the PATH of a new terminal
   (`hosting/installs/new_terminal.py`). When another `kt` comes first there, what it says of
   that one is the end of the installer.
5. In a terminal it opens `kt setup --if-needed` (`install.sh` through `/dev/tty`, since
   stdin is the script). `KT_NO_SETUP=1` turns that off. The exit code stays the
   installer's, whatever the user does in the setup.

What the installers say on the way is in the language of the system: they have the launcher of
the runtime say it (`launcher/trouble/installer.py`), and say it in English themselves where
that runtime does not know the sentence. Before that runtime is there they show
only names of files and places. What stops them is said in English.

Afterwards `kt self-update` installs newer trees (and refreshes the launcher copy in
the current runtime). The `kt` commands stay the files they were: the first start of one that
an older version wrote writes all of them anew, and what starts at login and the hooks of
outside agents with them (`renew_commands` in `hosting/installs/follow.py`).
`kt self-uninstall` removes the wrappers, their PATH entry and the runtimes.

## Several runtimes side by side

No installer touches a runtime that is there: a KT that is open goes on with the Python and
the standard library it was started with. The commands start the newest one, and an older one is
deleted at the next install or start of a server when no program runs from it
(`launcher/runtimes.py`, `hosting/installs/follow.py`). While the commands and `current` name
different ones, as after an installer that was ended halfway, nothing is deleted. An install of KT 2 has one runtime directly
in `runtime/terminal/`; it is treated as an older one.

On Windows a `kt` that is open reads on in `kt.cmd` when it ends, so everything that comes
after the start of Python stands on that same line.

`kt self-uninstall` runs from what it removes, so on Windows a PowerShell without a window finishes it
(`cli/uninstall/later.py`): it gives the folders another name as soon as `kt` has ended and then
deletes them. Until they have it, `%LOCALAPPDATA%\KohakuTerrarium\removing` is there, and
`install.ps1` waits for its end, at most ten seconds.

## The setup program for winget

`setup.nsi` does what `install.ps1` does, with the runtime and the release inside instead of
downloaded: it puts the runtime into its folder and runs the same last step,
`--install --bundled --add-commands`. `/S` asks and shows nothing. It ends with 3 on another
processor, 4 when files cannot be written and 5 when the launcher fails; its reason is then in
`~/.kohakuterrarium/logs/launcher.log`.

It adds `uninstall.exe` in `runtime/terminal/`, which runs `kt self-uninstall --yes`. As long
as that file is there, the launcher keeps the entry `KohakuTerrarium-terminal` in the list of
apps of Windows and writes the version that is active into it, also after `kt self-update`:
winget compares with that and offers nothing older. A setup with an older release than the
active one leaves the active one.

## Releases

`.github/workflows/release.yml` builds `kt-runtime-*` on each platform (jobs
`build-terminal-runtime` and `build-macos-terminal-runtime`) and uploads them, their two parts and both installers to `manifests-<channel>`,
next to the channel manifest, overwriting the previous ones. Release trees include the
`ktui` extra. The macOS files can come later than the others; until then a Mac installs the
release before, or, in a channel that never had files for it, `install.sh` says that they follow.

## Testing an installer locally

Both installers take a base URL for the runtime and a feed URL (`KT_INSTALL_BASE`,
`KT_FEED_URL`; `install.sh` also `--base`, `--feed-url`). The launcher accepts plain
`http://` for loopback hosts, so a folder served with `python -m http.server` holding a
runtime archive, release trees and a manifest from `scripts/publish_manifest.py` stands in
for a release. Use a temporary `KT_CONFIG_DIR` / `HOME` (and on Windows
`KT_NO_MODIFY_PATH=1`).
