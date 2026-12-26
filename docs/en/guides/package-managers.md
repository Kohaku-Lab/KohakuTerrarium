---
title: Package managers (apt, dnf, winget, Homebrew)
summary: Install, update and remove KohakuTerrarium with apt, dnf, winget or Homebrew, and what is different from the other ways to install it.
tags:
  - guides
  - install
  - update
---

# Package managers

There are two packages. Both can be installed side by side; they share your sessions and
settings in `~/.kohakuterrarium`.

| Package | What you get |
|---|---|
| `kt` | The commands `kt`, `kt-ui`, `kt-cli`, `kt-tui`, `kt-link`, and with `kt serve` the web page |
| `kohakuterrarium` | The [desktop app](desktop-app.md) |

## Debian and Ubuntu

For Ubuntu 22.04, Debian 12 or newer, on x64 and arm64. Add the source once:

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium.sources
sudo apt update
```

Then install one or both:

```sh
sudo apt install kt
sudo apt install kohakuterrarium
```

## Fedora

On x64 and arm64. Add the source once:

```sh
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium.repo
```

```sh
sudo dnf install kt
sudo dnf install kohakuterrarium
```

The first time, dnf shows the keys that sign our packages and asks whether to accept them.

## Windows

On x64, for your user only, without administrator rights:

```powershell
winget install KohakuLab.kt
winget install KohakuLab.KohakuTerrarium
```

Open a new terminal afterwards so that it finds `kt`.

## macOS

On Apple silicon:

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

## Update and remove

The package manager that installed `kt` also updates it, and on Linux the desktop app too: `kt self-update`
and Settings → **Version and updates** tell you whether there is a newer version and which command installs it.

The desktop app from winget or Homebrew is the same as the one from the release page: it
[updates itself](app-update.md), and `winget upgrade` or `brew upgrade` does not take it back to an older version.

| | Update | Remove |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

With apt, dnf and Homebrew, a KT server that runs in the background goes on with the version it was started
with: run `kt serve restart` after the update.

With winget, end `kt` before you update `KohakuLab.kt`: close every `kt` that is open in a terminal and run
`kt serve stop`, then `kt serve start` after the update. This holds for `winget upgrade --all` too. While a KT
runs, winget cannot replace its files: it stops with "Access is denied", and the `kt` commands are gone.
End what still runs, in PowerShell, and update again; your sessions and settings are not touched:

```powershell
Get-Process | Where-Object Path -like "*KohakuLab.kt*" | Stop-Process
winget upgrade --id KohakuLab.kt
```

The desktop app needs none of this: its installer ends the background server and starts it again. It also closes a
KT that is open in a terminal of the app.

Run `kt self-uninstall` first: it takes away the background server, the start at login and what KT downloaded,
and ends with the command of this table. Your sessions, settings and keys stay in `~/.kohakuterrarium`;
`--purge` deletes them too. [More about it](terminal-commands.md#remove-kt-and-come-back).

A `.deb` or `.rpm` you downloaded from the release page works too. Nothing updates it until you add the
source above, which takes one command; from then on KT is updated together with your system. The package never
adds the source by itself: `kt self-update` and Settings → **Version and updates** show the command.

The desktop app of KT 2 kept its updates in your home folder. Once KT comes from apt or dnf these copies are
not used any more: Settings → **Files** → **Older versions of KT** shows their size and deletes them.

An older version can be installed by its number, for example `sudo apt install --allow-downgrades kt=3.0.0`
or `sudo dnf downgrade kt-3.0.0`. The source keeps the newest five.

## Nightly builds

apt and dnf also have a source with the daily builds. Use it instead of the one above:

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium-nightly.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium-nightly.sources
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium-nightly.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium-nightly.repo
```

## When KT is installed twice

The [one-line install](terminal-commands.md) puts its own `kt` into your home folder. With a package
installed too, your terminal runs whichever comes first on PATH. `kt --version` and `kt doctor` list every
`kt` they find and how to remove each one.

## See also

- [Getting started](getting-started.md): the other ways to install
- [App update](app-update.md): how KT updates itself when no package manager does
