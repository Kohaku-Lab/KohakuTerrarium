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

The packages come with KT 3.0; winget has them as soon as Microsoft has accepted them.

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

Open a new terminal to find `kt`. It is the same as the [one-line install](terminal-commands.md), with an entry in
the list of apps of Windows. The second one is the desktop app, which can also bring the commands:
**Settings → Desktop → Terminal command**.

## macOS

On Apple silicon:

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

## Update and remove

The package manager that installed `kt` also updates it, and on Linux the desktop app too: `kt self-update`
and Settings → **Version and updates** tell you whether there is a newer version and which command installs it.

The desktop app from winget or Homebrew and `kt` from winget are the same as those from the release page: they
[update themselves](app-update.md), and `winget upgrade` or `brew upgrade` does not take them back to an older version.

| | Update | Remove |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

A KT server that runs in the background stays the old version until it is restarted. Its page says so once the new
one is installed, with a button that restarts it; in a terminal it is `kt serve restart`.

With winget and Homebrew nothing fails until then: a server or a `kt` that is open keeps the files of its version
until it ends. apt and dnf replace the files of the running server, so things in it can fail until you restart it.
The same goes for `pip`, `pipx` and `uv`.

The installer of the desktop app restarts the background server by itself. It also closes a KT that is open in a
terminal of the app.

Run `kt self-uninstall` first (`winget uninstall` does it by itself): it takes away the background server, the start
at login and what KT downloaded, and ends with the command of this table. Your sessions, settings and keys stay in
`~/.kohakuterrarium`;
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

## Packaging KT for another package manager

This is for people who make a package of KT for the AUR, Nix, Gentoo, Void and so on, for example out of our
`.deb`. One file tells KT that a package manager installed it: `installed-by.json`, in `/usr/lib/kt` for `kt` and in
`/usr/lib/KohakuTerrarium` for the desktop app, beside the folder `python`.

```json
{"manager": "external", "package": "kt-bin"}
```

With it KT never updates itself: it runs the release of your package, and says that an external package
manager updates, repairs and removes it. Without the file KT updates itself in the home folder of the user, past
your package.

| Field | What to write |
|---|---|
| `manager` | `external`, or the name of the package manager, such as `pacman`. Only `apt`, `dnf`, `zypper` and `brew` mean ours, with their commands: do not leave the `apt` of our `.deb` |
| `package` | The name of your package |
| `name` | Optional: the name of the package manager as people read it |
| `update`, `repair`, `remove` | Optional: the command for each. KT shows it where it names a command and never runs it; `{package}` becomes the name of the package |

Leave a command out when there is not one that is right for everybody. In a `PKGBUILD` that takes our `.deb`:

```sh
depends=(glibc ca-certificates)
options=('!strip' '!debug')
install=kt-bin.install
package() {
  bsdtar -xf data.tar.* -C "$pkgdir"
  bsdtar -xOf control.tar.* ./prerm > "$pkgdir/usr/lib/kt/before-removal"
  cat > "$pkgdir/usr/lib/kt/installed-by.json" <<'END'
{"manager": "external", "package": "kt-bin", "name": "pacman (AUR)", "remove": "sudo pacman -R {package}"}
END
}
```

and `kt-bin.install` beside it:

```sh
pre_remove() {
  sh /usr/lib/kt/before-removal remove
}
```

Leave the rest as it is:

- `installed-by.json`, `python`, `bootstrap` and `release` stay side by side in one folder. The commands in
  `/usr/bin` hold the path of that folder; the desktop app has to lie in `/usr/lib/KohakuTerrarium`.
- Do not strip the programs (`!strip` above; `makepkg` does it by itself): the Python of KT does not start any more.
- The Python files are compiled already, and Python does not look whether one changed since. After a patch, compile
  that file again and write its new size into the `RECORD` of its library, or `kt doctor` calls it damaged.
- The `prerm` of our packages ends the KT server in the background, which saves its sessions. Run it with the
  word `remove` before your package is removed, not when it is updated: `kt-bin.install` does that.

## See also

- [Getting started](getting-started.md): the other ways to install
- [App update](app-update.md): how KT updates itself when no package manager does
