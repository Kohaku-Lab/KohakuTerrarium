# Desktop shell (Tauri 2)

A native window around the local Python backend, shipped as `.msi`/`.exe` on
Windows and `.dmg`/`.app` on macOS. `kt app` (pywebview) shares the same page,
server and host-bridge contract.

```
Tauri shell ── spawns ──> python/python(.exe) -m kohakuterrarium.launcher.sidecar
   │                         │ prepares the versioned release (first run: bundled-release/)
   │ progress events         │ runs serving/desktop/server.py
   ▼                         ▼
 shell/index.html        http://127.0.0.1:<port>/?kt_launch=<token>  (cookie-gated)
```

The shell starts Python before it makes the window, so both load at the same time;
progress and errors wait until the loading page is there to show them.

After either initial startup or backend restart, the main window opens `/healthz`
on the backend first and starts the token exchange from there. This also covers
restarting from the loading shell's failure page. A redirect that starts on the
loading page is cross-site, and macOS WebView can omit the `SameSite=Strict`
session cookie on that redirect. The `/healthz` document does not count as the
app page having loaded.

Each of these pages takes the place of the one before it (`replace_page` in `window.rs`), so the
history of a window holds only pages of KT: Back and the side button of a mouse stay in the app. Should
the loading page be shown again while the backend runs, it goes on to KT (`shell_has_loaded`).

This navigation applies to packaged builds on all desktop platforms, including
Windows and macOS. The `desktop-shell` CI job runs Rust checks and tests, not a
packaged WebView smoke test; packaged startup and failure recovery need separate
platform validation.

### The first start

The first start after an installation, and the first after an update that brings a newer
release, unpacks `bundled-release/` into `runtime/versions/`. The archive is read once while
eight threads write its files, because an antivirus looks at each file as it is closed. The
release brings its bytecode, and so do `python/` and `bootstrap/`: to compile a module at its
first use takes longer than to unpack its bytecode, and an app in a folder its user may not
write to would compile at every start. The price is a larger download, about a quarter more.

The bar shows how much of the archive is read, and then how many of the modules of a server
are loaded.

## Layout

| Path | Purpose |
|---|---|
| `src-tauri/src/backend.rs` | start, watch, restart, repair and stop the Python backend; progress and state-file protocol |
| `src-tauri/src/runtime/` | backend status and memory (`stats.rs`), diagnostics bundle (`diagnostics.rs`) with credential removal (`redact.rs`), runtime repair (`repair.rs`) |
| `src-tauri/src/attention.rs` | one attention state drives the tray dot, tooltip and taskbar progress |
| `src-tauri/src/tray.rs` | tray icon and menu (waiting sessions, sessions, new session, backend, diagnostics) |
| `src-tauri/src/dialogs/` | the operating system's file and folder dialogs |
| `src-tauri/src/settings.rs` | declared shell preferences, read and patched by the page |
| `src-tauri/src/popout.rs` | session windows and their reopening at the next launch |
| `src-tauri/src/pictures.rs` | pictures of the page: saving one, and its own window |
| `src-tauri/src/window.rs` | main window and navigation policy |
| `src-tauri/src/commands.rs` | native operations the app page may call (mirrors the pywebview shell) |
| `src-tauri/src/navigation.rs` | which URLs may load in the window |
| `src-tauri/src/smoke.rs` | headless self-check for installer tests |
| `src-tauri/src/leave.rs` | every exit and restart of the app, with a time limit for the event loop |
| `src-tauri/capabilities/main.json` | the commands the main window may invoke |
| `src-tauri/src/rights.rs` | lets the page of the app's own server, and no other address, invoke them |
| `shell/index.html` | loading and error page shown before the backend is ready |
| `stage_runtime.py` | downloads the pinned interpreter, stages the launcher and the release archive |
| `python-runtime.json` | pinned python-build-standalone release, and the wheel with the C++ libraries of Microsoft that go beside the Windows interpreter |
| `macos/` | signing and notarizing of the macOS app, with the entitlements |
| `../icons/` | every icon and the script that makes them (`../icons/README.md`) |

The Rust constants and names that Python and the frontend also use are compared by
`tests/unit/packaging/test_desktop_contract.py`.

## Develop from source

Run `python scripts/dev_desktop.py` after the one-time editable Python, npm and
Rust setup. The real desktop window loads local Python and Vite without rebuilding
a release archive. See [DEVELOPMENT.md](DEVELOPMENT.md) for setup, isolation,
restart behavior and validation boundaries.

## Build

```
python packaging/desktop/stage_runtime.py --platform win-x64 --release-dir <dir with kohakuterrarium-*.tar.zst>
cd packaging/desktop/src-tauri
node ../../../src/kohakuterrarium-frontend/node_modules/@tauri-apps/cli/tauri.js build   # after npm ci there; or: cargo build  (development)
```

`--stamp-version` writes the project's numeric core version into `tauri.conf.json`.

## Run without installing

```
KT_DESKTOP_RESOURCES=<stage dir> cargo run
```

`KT_DESKTOP_SMOKE_OUT=<file>` runs headless: the window stays hidden, and once the
backend is ready and the page has loaded the shell writes a JSON report there and
exits. Status 0 requires the Vue app to be mounted and an authenticated request
from the WebView to succeed, along with any additional probes that were requested.

With `KT_DESKTOP_SMOKE_OVERLAY` also set, the shell opens a native overlay window
(`overlay.rs`) and the report's `overlayWindow` says whether that window loaded the
app page and called a native command from it. `KT_DESKTOP_SMOKE_TRAY` creates the
tray icon and reports whether its attention badge can be shown and cleared
(`tray`). `KT_DESKTOP_SMOKE_SUMMON` registers and releases a system-wide shortcut
(`summonShortcut`). `KT_DESKTOP_SMOKE_POPOUT` opens a session window and reports
whether it loaded the app page and called a native command (`popoutWindow`). The
installer tests always set all four plus `KT_DESKTOP_SMOKE_MENU`, which builds the
application menu and counts its top-level menus (`menu`). They also set
`KT_DESKTOP_SMOKE_BACKEND`, which restarts the backend and checks that the new
process answers with the same launch token (`backendRestart`);
`KT_DESKTOP_SMOKE_HISTORY`, which goes back from the first page of the app and shows the
loading page while the backend runs (`windowHistory`);
`KT_DESKTOP_SMOKE_DIAGNOSTICS`, which plants credentials in the log, builds the
diagnostics bundle and checks that none of them survived (`diagnostics`); and
`KT_DESKTOP_SMOKE_REPAIR`, which reinstalls the shipped release and checks that the
backend returns on a rewritten pointer (`runtimeRepair`). The tray probe also
rebuilds the tray menu.

`tests/unit/packaging/test_desktop_contract.py` finds command modules by scanning
`src-tauri/src`; `MANUAL-CHECKS.md` lists what only a person at a desktop can check.

With `KT_DESKTOP_SMOKE_UPDATE` also set, the self-check fetches the update feed and
downloads the advertised build, which verifies its signature; the report's
`shellUpdate` says what happened. To try it locally: build a signed installer
(`TAURI_SIGNING_PRIVATE_KEY=<key> tauri build --bundles nsis --config
tauri.updater.conf.json --config <{"version": "9.9.9"}>`), publish it with
`updater_manifest.py` on a local HTTP server, and build the shell with an override
config that points `plugins.updater.endpoints` there and sets
`dangerousInsecureTransportProtocol`. A dry run of `release.yml` builds such a shell with the
inputs `update_feed` (that address) and `version` (one below the version it is to find); nothing
that is published can have it.

## Updates

The shell updates itself from `latest.json` on the latest stable release, signed
with the key whose public half is in `tauri.conf.json`. The private half is the
`TAURI_SIGNING_PRIVATE_KEY` repository secret; builds without it produce unsigned
installers and no updater artifacts. On macOS the job `sign-macos-updater` uses it. A signature names the version
it was made for, and the updater refuses one of another version than the announced: the release workflow signs
every update for the whole version (`3.0.2-dev.20261229`, where the installer itself has `3.0.2`), and
`updater_manifest.py` writes no manifest when the two differ. The Python runtime updates separately through
the launcher.

`src/updater/ahead.rs` fetches a newer shell ahead of time, when the page asks for it (`keep_shell_update`,
in the mode `auto-on-launch`). The package waits in `shell-update/` of the app's local data folder and is put in at the
beginning of the next start, before the backend; its signature is checked both times. It is tried once: when the
app is still the older one afterwards, the page offers the button instead and says why, if that is known. A package
whose signature is refused is not fetched again. It is held back while a process
runs from the Python of the app, and never used by the MSI, a `.deb`, an `.rpm` or a source checkout.
A release says in `shell_version.txt` in which version the app itself changed last, which
`scripts/shell_version.py` finds by comparing the files the app is made of with the releases before. The page
speaks of a newer app, and the app fetches one, only when the installed app is older than that.
`tests/shell_ahead.rs` runs the updater against a server on 127.0.0.1 with keys of its own.

### The template of setup.exe

`nsis-hooks.nsh` and the files in `setup/words/` are parts of the template in `@tauri-apps/cli`, whose version
`package.json` of the page names; build with that one, not with the newest. Another version can have other hooks,
functions and variables. `tests/unit/packaging/nsis/` holds the template in use, and a test compares the
names. For a new version put its `installer.nsi` there and try both installers over each other again.

### Words, pictures and size of the installers

`setup.exe` speaks the languages of the page and takes that of Windows; for any other it speaks English. Each language has
one file in `setup/words/`: the bundler's own words of that language, changed where they say how an installed KT is
named and what is kept, then ours, `kt...`, and the font of its windows. A test compares the files. The
uninstaller speaks the language KT was installed in (`Installer Language` in the registry).

The `.msi` is English. Windows Installer has one language in a file, so Tauri writes a file of full size for each language
in `bundle.windows.wix.language`.

`packaging/icons/make_icons.py` writes the pictures in `setup/pictures/` from the figure of the icon: the tall one of
the first and last page (`side.bmp`), the one in the head of the others (`head.bmp`) and the two of the `.msi`.
They are made for a screen at 250 %, and `KT_FIT` (`setup/pictures/fit.nsh`) draws them in the size a window has; NSIS alone would leave out
lines of them. The setup of the terminal (`packaging/terminal/setup.nsi`) shows the same two pictures the same way.

At the end the uninstaller says above its bar where the sessions and settings still are (`KtDone`); the `.msi` says it
in a message after the removal, which closes itself after a minute (`KtSayStays`). What the browser in the window has cached goes with the app, what a person typed and
did not send stays (`cli/uninstall/desktop.py`); the box on the first page of the uninstaller deletes that too.

The size on the page for the folder and in the list of apps is what is installed and what the first start unpacks into
`.kohakuterrarium` together. `build_release_tree.py` writes the second into the manifest of the release
(`unpacked_bytes`), and `stage_runtime.py` hands it on as `unpacked-size.nsh` in the stage folder. While setup unpacks the
release, one file with most of the size, its bar has no end (`KT_BAR`).

### Where Windows installs to

`setup.exe` installs into the user's `AppData\Local`, the `.msi` into Program Files. Both keep
their folder in `HKCU\Software\kohaku\KohakuTerrarium`, and Tauri's `.msi` takes the folder of
`setup.exe` for its own. The uninstaller of `setup.exe` therefore deletes its values
(`installer.ps1`), and the `.msi` ignores a folder of `setup.exe` without an app in it
(`msi-hooks.wxs`).

KT is installed once, whichever of the two brings it. The `.msi` runs the uninstaller of `setup.exe` before
it copies files (`KtRemoveSetup`) and installs into its folder. `setup.exe` has the `.msi` removed: with
windows on Tauri's page about an installed app, without them in `KT_REMOVE_MSI`, where Windows asks for the
rights of an administrator unless setup has them.

Both uninstallers first run `launcher/leave_app.py`, which is `kt self-uninstall`, and then delete `python/`
and `bootstrap/` with the libraries of packages in them. An update does neither: before it copies files, setup
ends the server of `kt serve start` and the workers, which run from `python/` and hold its files
(`before-install` in `installer.ps1`), and starts them again afterwards: the workers and the server of a login by
their own start, one of `kt serve start` with the options in the server's own file
(`save-servers`, `start-servers`). A server that does not run then is named in the last window. The `.msi` does the
same with the same script (`KtPause`, `KtGoOn`), and names such a server in the Application log. An app that is open saves
its sessions and closes in both, so that its creatures go on at the next start. `setup.exe` asks first and has the
Restart Manager of Windows tell it. The `.msi` asks it by the event of `src/os/stop.rs`, before Windows looks for files in
use: there Windows would end the app's Python together with its window. Either way the app has 30 seconds. Setup asks before it
ends anything, so that Cancel changes nothing, and an installation that fails later starts again what it ended
(`.onInstFailed`, `KtGoOnCancelled`, `KtGoOnFailed`). An uninstaller that
another installer of KT runs only ends the server: the `kt` commands, the releases and the starts at login
are for the KT that comes. It knows this by the switch `/KTREPLACED` (from the `.msi`) or by a mutex that
`setup.exe` holds (`KT_REPLACING`) from its first window on (`KtGuiInit`). Commands and starts that name the
folder of the old KT follow the app at its next start (`refresh_installed_shims`, `hosting/at_login/moved.py`).

Explorer keeps the icon of a path, that of the shortcuts on the desktop too, also when another KT is installed
there. Both tell it `SHCNE_ASSOCCHANGED` once the files are in place (`Show-NewIcons`). It has to come from a
program of 64 bits, which `setup.exe` is not, and the notice for one file (`SHCNE_UPDATEITEM`) changes nothing.

A program in use cannot be deleted on Windows, but moved. What an open KT holds goes to one folder
`removed-…` inside the app's folder and the one of the releases, and a `RunOnce` entry deletes it at the
next sign-in (`launcher/removal.ps1`; for the `.msi`, `KtRemovePrograms` in `msi-hooks.wxs`). A KT installed
before that sign-in is not touched. The uninstaller of `setup.exe` asks first, in `NSIS_HOOK_PREUNINSTALL`, and ends an
open KT when the person goes on; with `/S` and `/P` it ends it at once. Where setup
replaces files without it, the message of NSIS about a file in use names the KT that is open (`KtOpen`). With `/S`
setup closes that KT, as Windows does for a silent `.msi`. What `/S` and `/P` have to say is in the Application log of
Windows, under the source `Application`, for they have no last window. The `.msi` leaves
that to the dialog of Windows; its silent uninstall closes what is open, which only a property of the whole
package could change, for updates too.

### A newer Python

The installers, the terminal runtime and the release trees must have the same minor version of
Python; the builds stop when they differ. Change together:

- `python-runtime.json`: `python`, `tag`, `sha256` (from the `SHA256SUMS` of that release), and the wheel of `cpp_runtime`, which is named after it;
- `.github/workflows/release.yml`: `py` and `abi` of every release tree, and the `-cp3xx` names
  of the artifacts that later jobs download.

The Windows installer removes the `python/` and `bootstrap/` folders of an app that had another
minor version. The launcher runs only releases for its own Python (`runs_here` in
`launcher/tree_ops.py`).

Not tried with another Python: macOS, arm64, the app that updates itself over the network, the
Linux desktop packages, and the release workflow. Try them before such a release.

## Linux

Releases carry a `.deb`, an `.rpm` and an `.AppImage` for x64 and arm64 (the arm64 ones are
built on Arm runners). They need WebKitGTK 4.1, so Ubuntu 22.04, Debian 12, Fedora 36 or later.

The start script of the AppImage points `PYTHONHOME`, `LD_LIBRARY_PATH`, `PATH` and the GTK paths into
the image. `src/os/image.rs` takes them back for everything the shell starts, and runs Python from a
copy in `~/.kohakuterrarium/runtime/image`, which `kt` in a terminal and servers use after the app
ended. An image is not installed, so it registers no menu entry, `kt://` or session files.

The AppImage updates itself like the Windows and macOS builds. The `.deb` that Tauri writes is
not released: `../linux/build_packages.py` makes the `.deb` and the `.rpm` from it, with the
release unpacked and the type of the session files, and apt or dnf updates them as a whole
([`../linux/README.md`](../linux/README.md)).

Those two carry `installed-by.json` beside `python/`: the launcher then runs the release of the
package and leaves the versions of the home folder alone (`launcher/package_install.py`). The app
from winget or the Homebrew cask is the setup or `.dmg` of the release and updates itself.

Limits on Linux: the system-wide summon shortcut is unavailable under Wayland; close-to-tray
needs a desktop that shows tray icons (GNOME needs the AppIndicator extension). Windows-only
features (window material, notification buttons, Explorer verbs, recent sessions) are absent.
Wayland tells a program neither where the pointer nor where its windows are, and takes no place and no
"always on top" from it. So the page draws its own menus on Linux (`context_menu::supported`), the desktop puts a
session window or the creatures window where it wants, the creatures window can lie under others, and the desktop
pet stays inside the app window (`overlay::pointer_supported`).

## Signing

Windows builds are unsigned. The macOS app is signed by `macos/signing.py`, and the
repository secrets decide how; one line of the `Decide how the app is signed` step says
which way a build went:

- **none of them set:** ad-hoc signature, no notarization;
- **all of them set:** Developer ID signature with the hardened runtime, notarized, with the
  ticket attached to the app and to the disk image;
- **some of them set:** the build stops and names the missing ones.

| Secret | Holds |
|---|---|
| `APPLE_CERTIFICATE_P12` | the Developer ID Application certificate with its private key, a `.p12` file in base64 |
| `APPLE_CERTIFICATE_PASSWORD` | the password of that file |
| `APPLE_API_KEY_P8` | an App Store Connect **team** key, the text of the `.p8` file |
| `APPLE_API_KEY_ID` | its Key ID |
| `APPLE_API_ISSUER_ID` | its Issuer ID |

`python packaging/desktop/macos/account.py` makes the certificate with the owner of the account and
puts all five into the repository; `--renew` does it once a year for the certificate alone.

`APPLE_ID`, `APPLE_APP_PASSWORD` (an app-specific password) and `APPLE_TEAM_ID` can stand in
for the three `APPLE_API_*` ones. Developer ID certificates are valid for one year; builds
warn during the last 30 days. Apps signed before the end stay valid.

### On a Mac of our own

A run started by hand from `main`, a release too, can sign on a Mac of our own instead of
GitHub's: the input `mac_sign` is the label of its runner. It has the two jobs with the Apple
secrets, `build-macos-release-tree` and `build-macos-desktop`, and no other. The key of the updater
does not go there: `sign-macos-updater` signs the archive on a machine of GitHub's. A release
of a pushed tag takes GitHub's Macs, for a tag names no label.

Certificate, keychain and key are temporary files. `signing.py` removes them when it ends, and
`signing.py clean`, a step that also runs after a cancel, what a build that was cut off left.
The part `signing` of `mac-trial.yml` tries this with a root, an intermediate and a certificate
made for the run.

`codesign` needs every certificate up to Apple's root. macOS has the root, and GitHub's Macs also
have the ones between, but a new Mac does not. Therefore `macos/apple/` holds both intermediates
that Apple publishes (G1 until February 2027, G2 until 2031), and `signing.py` checks their
SHA-256 and imports them beside the certificate. The keychain goes into the list of the account
and not of `HOME`, because the service that builds the chain reads only that one. Before the
first file a small one is signed, and an error there says what is missing.
`security verify-cert` cannot take its place: it accepts a chain that `codesign` cannot build.

### When Apple takes long

The app and then the disk image go to Apple's notary service, one after the other: the app gets
its ticket before the image is built around it, so that a Mac without a network finds one after
the image is ejected. An answer can take minutes or hours. The two have five hours together on
GitHub's Macs and 125 minutes on a Mac of our own. The rest of a release does not wait for them.

After that the job fails and names Apple's number of the submission. Apple goes on checking, and
the signed files are kept in the artifact `macos-at-apple`: "Re-run failed jobs" of the same run
asks for the answer to that number, attaches the ticket and goes on. Nothing is submitted a second
time. Only a file that Apple refused is not taken up again.

### What is signed

The Tauri bundler signs neither the interpreter nor its libraries, because they are resources.
`signing.py` finds every Mach-O file by its content and signs from the inside out:

| Part | Signature |
|---|---|
| libraries of `python/` and `bootstrap/` (`.so`, `.dylib`) | Developer ID, timestamp |
| `python/bin/python`, `python3`, `python3.13` (Tauri copies the links as files) | the same, hardened runtime, `macos/python.entitlements` |
| any other program | the same, hardened runtime, no entitlements |
| the app with the shell | the same, hardened runtime, `macos/app.entitlements` |
| the disk image | Developer ID, timestamp |
| libraries in the release tree | Developer ID, timestamp; signed in the `build-macos-release-tree` job, before the tree is packed |

The backend has no program of its own: it is the interpreter running the launcher and then
the release tree. The terminal runtime of the one-line installers is not signed; files
fetched by `curl` are not checked by Gatekeeper.

### Entitlements

| Entitlement | Interpreter | Shell | Why |
|---|---|---|---|
| `cs.disable-library-validation` | yes | | loads libraries that packages installed by the user bring, signed by others or ad hoc |
| `cs.allow-jit`, `cs.allow-unsigned-executable-memory` | yes | | packages that generate machine code (numba, some ML libraries) in the `python` tool and in plugins |
| `cs.allow-dyld-environment-variables` | yes | | `DYLD_*` variables with which a user points Python at libraries of Homebrew |
| `automation.apple-events` | yes | yes | commands that control other apps (`osascript`); macOS asks the user, in the name of the app |
| `device.audio-input`, `device.camera` | yes | yes | speech input and scripts that record; the QR scanner; macOS asks the user |

The texts of those questions are in `src-tauri/Info.plist`.

### The signature after installation

A file added to a signed app breaks its signature. Therefore the app ships the bytecode of
every module (`compile_bytecode` in `stage_runtime.py`), and packages install their Python
dependencies into `runtime/package-deps/` instead of the app. `pip install` run by hand with
the app's own interpreter still writes into the app.

### Trying it

A release run started by hand is a dry run and publishes nothing, unless it gets
`dry_run=false`. Without the secrets a dry run also signs the
installed app ad hoc with the hardened runtime and the entitlements above and runs the
self-check again, which shows whether they are sufficient. With the secrets it shows the whole
way, including Gatekeeper's answer.
