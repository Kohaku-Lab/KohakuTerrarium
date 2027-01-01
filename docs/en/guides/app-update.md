---
title: App update
summary: How the desktop app and the one-line install update KohakuTerrarium. Ready-made releases, versions side by side, going back, channels, mirrors.
tags:
  - guides
  - update
  - desktop
---

# App update

The desktop app and the [one-line install](terminal-commands.md), also when winget brought them, update
KohakuTerrarium by themselves:
the launcher downloads a ready-made release for your system, checks it, puts it beside the version you
have, and switches over at the next start. An install made with `pip`, `pipx` or `git` is updated with
that tool instead. `kt` from apt, dnf or Homebrew, and the desktop app from apt or dnf, are updated by
[that package manager](package-managers.md). winget has KT as soon as Microsoft has
accepted it.

An update runs no `pip`, `venv` or `git` on your machine.

## Where to set it

| To do | Web page, desktop app | Command line |
|---|---|---|
| See the version, check, update | Settings → **Version and updates** → **Check for updates**, **Update to …** | `kt self-update --check-only`, `kt self-update` |
| Go back to the version before | Settings → **Version and updates** → **Roll back to …** | `kt self-update --rollback` |
| Choose what happens at start | Settings → **Version and updates** → **Automatic updates** | |
| Choose the channel | Settings → **Version and updates** → **Which versions** | `kt self-update --channel <name>` |
| Stay on one version, use a mirror | Settings → **Version and updates** → **Advanced** | `--pin <version>`, `--feed-url <url>` |
| Update the window itself | Settings → **Desktop** → [App updates](desktop-app.md#updates) | |

## How it works

The launcher is a small program that uses only the Python standard library. It knows which version is
active, downloads and unpacks releases, and starts the active one:

```
~/.kohakuterrarium/
├── app-settings.json
└── runtime/
    ├── active                      ← which version is active
    ├── versions/
    │   ├── 3.0.0/                  ← one unpacked release
    │   │   ├── site-packages/
    │   │   ├── scripts/kt
    │   │   └── manifest.json
    │   └── 3.0.1/
    ├── terminal/                   ← for `kt` in a terminal: a Python and the launcher,
    │   └── 1f937e488cbe/              each version of them in its own directory
    ├── package/                    ← for `kt` from Homebrew: each version with its Python
    └── manifest-cache/             ← the last manifest of each channel
```

Each version lives in its own directory. Switching versions means rewriting the small `active` file in
one step. The running process is unaffected; the new version takes effect at the next start.

## First launch

The desktop app carries one release. Its first start unpacks that release into `versions/` and makes it
active, without network. When a newer app is installed over an older one, the release it carries becomes
active too if it is newer than the one in use.

Without a carried release, as in the one-line install, the first start downloads the newest release of
the channel. Without network it stops with the message that the first launch needs it.

### A newer Python

A release is built for one version of Python, and the app or the one-line install brings that Python.
KohakuTerrarium runs only releases for its own Python. When the newest release needs a newer one, the
update says so: install KohakuTerrarium again, over the one you have. Sessions, settings and packages
stay, and the libraries that packages need are installed again at the next start. A `kt` or a server that is open
meanwhile goes on with the Python it was started with. With a system package
(apt, dnf, brew) the Python comes with the update.

## Updating

| Surface | How |
|---|---|
| **Settings → Version and updates** | **Check for updates**, then **Update to …** |
| `kt self-update` | Update now |
| `kt self-update --check-only` | Resolve + print latest; exit 0 if newer, 1 if up-to-date |
| `kt self-update --dry-run` | Resolve + print what would be installed |
| `kt self-update --rollback` | Revert pointer to the previous installed version |

Updates do not modify the running process. After an update succeeds,
quit and relaunch the app; the new pointer is read on next launch.

## Channels

| Channel | What | When you'd pick it |
|---|---|---|
| `stable` | Tested releases | default, recommended |
| `beta` | Candidates (such as `3.1.0rc1`), and every release | helping us try the next version |
| `nightly` | Daily automatic builds | cutting-edge / contributors |

Choose it in **Settings → Version and updates → Which versions** or with
`kt self-update --channel <name>`; the choice is kept.

### Trying a candidate

A candidate is a version given out to be tried before its release. Get it by choosing `beta`, or by
installing it over what you have:

```bash
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh -s -- --channel beta
```

```powershell
$env:KT_CHANNEL = "beta"; irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

Whoever installs a candidate, also with the installer of the desktop app, is offered the next candidate
and then the release, and after the release only releases. To get the candidates of later versions too,
choose `beta` in the settings. `kt self-update --rollback` goes back to the version before.

## Pinned version

Pin to a specific version to ignore channel updates until you unpin.
Useful when:

- A new release regresses behaviour you depend on and you want time
  to report + wait for a fix.
- A managed deployment standardises on a known version across nodes.

`kt self-update --pin 3.0.0` sets it; `--pin=` clears it. **Settings → Version and updates →
Advanced → Pinned version** offers the versions of the channel.

## Custom feeds (mirrors / offline servers)

Corporate / air-gapped users can host the release tarballs on their
own HTTPS server. The launcher needs:

- A `<channel>.json` manifest at `<your-base-url>/<channel>.json`
  (schema documented below).
- The tarball URLs inside the manifest pointing at wherever you've
  staged the artifacts (your mirror, intranet, S3-like store…).

Choose **Settings → Version and updates → Advanced → Release source → Custom mirror** and paste the base URL, or:

```
kt self-update --feed-url https://internal.mirror/kt --channel stable
```

The launcher fetches `<base>/<channel>.json` exactly as written, then
downloads + verifies the artifact whose `(platform, py_abi)` matches.
Custom feeds support exactly the same channel + pinning semantics as
the default GitHub Releases feed.

### Channel manifest schema

```json
{
  "schema": 1,
  "channel": "stable",
  "generated_at": "2027-01-19T00:00:00Z",
  "releases": [
    {
      "version": "3.0.1",
      "build_id": "20270119-153000-abc1234",
      "release_notes_url": "https://your.mirror/notes/3.0.1.md",
      "artifacts": [
        {
          "platform": "linux-x64",
          "py_abi": "cp313",
          "url": "https://your.mirror/dl/kohakuterrarium-3.0.1-linux-x64-py3.13.tar.zst",
          "sha256": "9f86d0...",
          "size_bytes": 178234567
        }
      ]
    }
  ]
}
```

Platform tags: `linux-x64`, `linux-arm64`, `macos-x64`, `macos-arm64`,
`win-x64`. ABI tags: `cp311`, `cp312`, `cp313`, `cp314`, `cp315`.

## Update modes

| Mode | Behaviour on launch |
|---|---|
| `manual` | Never check; you update from the UI explicitly |
| `notify-on-launch` | Check once a day at most; show a banner if newer is available |
| `auto-on-launch` | Check once a day at most, and install before KohakuTerrarium starts |

Set it in **Settings → Version and updates → Automatic updates**. `manual` is called **Never look for one by
itself** there, and also stops the daily look for [newer packages](packages.md#when-something-newer-is-there).

"Once a day" is `update.check-cache-hours` in the [settings file](#settings-file). The page, ktui and the start of the
app share one answer: as long as it is younger than that, none of them asks again. **Check for updates**,
`kt self-update` and opening **Version and updates** ask at once; with `manual`, opening the page asks nothing.

The same choice holds for the window of the desktop app, which is [a part of its own](desktop-app.md#updates).

## Rollback

Side-by-side installs keep prior versions on disk. Rollback rewrites
the pointer to the most-recent non-active version. No re-download. Until KT is restarted, the version card says
which version comes next, with a button that restarts KT and one that stays on the version that runs.

The version you went back to stays. The one you left comes again when you press **Update** or run
`kt self-update`; a newer one comes as usual. When a version is pinned, the app installs no other.

If your desktop app itself is from before 3.0.0 and **Automatic updates** is on **Install on launch**, choose
**Notify me on launch** before you restart; the version card has a button for it. Then the older version stays; with **Install on launch**, that app
installs 3.0 again at its next start.

From 3.x back to 2.x, KT opens your conversations as 2.x left them: 3.0 keeps its own copy of each in a
newer format. What was said and done in 3.x is there again once you return, and what you add to an old
conversation in 2.x becomes a conversation of its own then. A conversation begun in 3.x is listed in 2.x
but does not open there; its file stays untouched. Settings, keys and accounts stay. 2.x does
not know accounts that may only use some folders: there they can use all folders and run
commands. Where there are such accounts, the page and `kt self-update --rollback` say how many.

The `kt-biome` that came with KT goes back too, when the older KT cannot read the one that is there: KT puts
the copy from before into its place, or takes it out until you return to the newer KT. One you changed stays.
See [Packages](packages.md#the-official-pack-kt-biome).

```
kt self-update --rollback
```

Or click **Roll back to …** in **Settings → Version and updates**. Once an update has started well, KT
keeps the active version and the `update.keep-versions` others that were started last (default 1),
and removes older ones, whether the update came with the app, from the page or from `kt self-update`.
The running and the pinned version never go, nor one that a program still runs from. **Older
versions to keep** in the same place sets the number; **Settings → Files → Older versions of KT**
shows how much space they take and deletes them.

## Settings file

`~/.kohakuterrarium/app-settings.json`:

```json
{
  "feed": {
    "kind": "github_releases",
    "repo": "Kohaku-Lab/KohakuTerrarium",
    "url": null
  },
  "channel": "stable",
  "pinned_version": null,
  "update": {
    "mode": "notify-on-launch",
    "check-cache-hours": 24,
    "keep-versions": 1
  },
  "runtime": {
    "active-version": "3.0.1",
    "active-build-id": "20270119-153000-abc1234",
    "last-check-at": "2027-01-19T12:34:56Z",
    "last-check-error": null
  }
}
```

Hand-editing is fine; invalid fields fall back to defaults with a
one-line warning rather than wedging the launcher.

**Settings → Desktop → Repair runtime** in the desktop app empties `runtime/versions/` and installs again.

## What the launcher does NOT depend on

- `pip`: not bundled, not invoked
- `venv` / `ensurepip`: not used
- `git`: not invoked
- PyPI: only the configured feed (github_releases or custom) is queried
- Any third-party HTTP client: `urllib` only

The optional third-party deps are `zstandard` for `.tar.zst` support, and `truststore` and `PySocks` for
the certificates of the system and SOCKS proxies ([company networks](company-networks.md)). `.tar.gz` is the fallback path; everything works without
`zstandard` if your mirror serves `.tar.gz` artifacts.

## Developer note

If you run the framework from a git checkout (`pip install -e .` in
your own Python), the launcher is irrelevant. `kt self-update` will
detect you're outside a launcher install, change nothing and print the ways to
update such an install: `pip`, `pipx`, or `git pull` in your checkout.

## Failure recovery

| Failure | What happens |
|---|---|
| The downloaded file does not match its sha256 | It is deleted; the active version stays |
| The new version fails its smoke test | It is deleted; the active version stays |
| The disk is full, or the folder may not be written to | What was half unpacked is deleted; an installed version starts as usual |
| The pointer file is unreadable | The shipped release is unpacked again, else the newest one is downloaded |
| The folder of the active version is missing | The highest other version that runs here starts, else the shipped or the newest one is installed |
| The manifest cannot be fetched | The manifest fetched last is used, else the update ends with an error |

When nothing can start, the launcher says why in one sentence, in the language of your
system (English, 中文, 日本語, 한국어, Deutsch): no version runs here, none could be
downloaded, the disk is full, the folder may not be written to, or another start is under
way. The sentence appears in the terminal, on the loading page of the desktop app, or in a
message box where there is neither. The technical reason is in `logs/launcher.log`.

## See also

- [Configuration reference](../reference/configuration.md): every settings field
- [CLI reference](../reference/cli.md): full `kt self-update` flags
