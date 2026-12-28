# Packages for apt, dnf, winget and Homebrew

Two packages everywhere: `kt` (terminal and server) and `kohakuterrarium` (desktop app). What a user does with
them is in `docs/en/guides/package-managers.md`; this page is about making and publishing them.

| | Package | Holds | Made by |
|---|---|---|---|
| apt, dnf | `kt`, `kohakuterrarium` | Python, launcher, the release unpacked and compiled | `linux/build_packages.py` |
| winget | `KohakuLab.kt` | the terminal commands, a setup `.exe` | `terminal/build_setup.py` |
| winget | `KohakuLab.KohakuTerrarium` | the setup `.exe` of the desktop app | Tauri |
| Homebrew | formula `kt` | Python, launcher, the release packed | `terminal/build_portable.py` |
| Homebrew | cask `kohakuterrarium` | the `.dmg` of the release | Tauri |

apt, dnf and Homebrew alone update `kt`, and on Linux the desktop app: `installed-by.json` tells the
launcher (`src/kohakuterrarium/launcher/package_install.py`). What somebody who packs KT for another
package manager writes into it is in `docs/en/guides/package-managers.md`. Both from winget, and the desktop app from the
cask, are files of the release and update themselves: the cask says `auto_updates`, and winget reads the
version the setup writes. When only the release in the home folder is newer, winget still offers the
newer app around it. No package touches `~/.kohakuterrarium`, and none has a script of ours that runs at
install. On Linux `before-removal.sh` runs when the package is removed, not on an update: it ends the
server and the workers in the background, which save their sessions, and names a KT that is still open.

## Where things lie

| What | Where |
|---|---|
| `.deb`, `.rpm`, `.tar.gz` | the GitHub release of the version |
| apt and dnf lists, public keys, source files | branch `package-index` of this repository, one commit, written only by the workflow |
| The address users see | `terrarium.kohaku-lab.org/apt` and `/rpm`: redirects of the site (`repository/redirects.txt`) to that branch and, for apt's `pool/`, to the release |
| Formula and cask | `Kohaku-Lab/homebrew-tap` |
| winget manifests | `microsoft/winget-pkgs`, by pull request |

The site holds nothing but the three redirect lines, so building it again changes nothing. apt takes
only paths below the address of its source, so the redirect of `pool/` is needed. dnf takes the
address of the release from its list.

GitHub keeps each file of the branch for up to five minutes. apt reads its list and the signature in one
file and the rest by hash, so it never sees a mix. dnf reads two files, `repomd.xml` and its signature: in
those minutes it may refuse our list, and `skip_if_unavailable` in the source file lets the rest of the
system update all the same.

Suites are the channels: `stable`, `beta`, `nightly`. A list keeps the newest five versions.

## The workflow

`.github/workflows/release.yml`:

1. `build-linux-packages`: build on Linux, install and run there.
2. `package-indexes`: sign, write lists and winget manifests. A dry run does this with a throwaway key
   and then installs, runs and removes the packages in fresh containers.
3. `publish-package-indexes`, `publish-winget`: after the release exists. winget gets stable releases
   only. Every step says so and does nothing when its secret is missing.
4. `build-macos-*`, `publish-macos`, `publish-macos-manifests`, `publish-homebrew`: the macOS files join
   the release as soon as GitHub has a Mac, then the formula and the cask of a stable release. Nothing
   else waits for them. A dry run installs, runs and removes both on a Mac (`check-homebrew`).

| Name in the repository settings | Kind | For |
|---|---|---|
| `PACKAGE_SIGNING_KEY` | secret | signs the apt and dnf lists and the `.rpm` files |
| `PACKAGE_SIGNING_KEYRING` | variable | the public halves of the signing key and of the spare |
| `HOMEBREW_TAP_DEPLOY_KEY` | secret | writes to `Kohaku-Lab/homebrew-tap`, and only there |
| `WINGET_TOKEN` | secret, optional | opens the winget pull request |

## Set it up once

Needs `gpg` and `gh`, signed in as an owner of the repository. On Windows run this in Git Bash,
which brings `gpg`.

**Signing key.** Makes two keys, puts the first into GitHub and writes the second, the spare, to a file:

```sh
python packaging/linux/repository/keys.py make --spare kt-spare-key.asc
```

Move `kt-spare-key.asc` to a place that is not on this computer (a password manager, a USB stick) and
delete it here. The first key exists nowhere but in the GitHub secret. Nothing prints a private key.

**Homebrew tap.** Make the public repository `Kohaku-Lab/homebrew-tap` with a README, then:

```sh
ssh-keygen -t ed25519 -N "" -C "kt release workflow" -f tap-key
gh repo deploy-key add tap-key.pub --repo Kohaku-Lab/homebrew-tap --allow-write --title "kt release workflow"
gh secret set HOMEBREW_TAP_DEPLOY_KEY --repo Kohaku-Lab/KohakuTerrarium < tap-key
```

Then delete `tap-key` and `tap-key.pub`.

**winget.** The first pull request is better opened by hand, since a reviewer may ask something.
Download the artifact `package-indexes` of the release run, then:

```powershell
winget install Microsoft.WingetCreate
wingetcreate submit winget\KohakuLab.kt\<version>
wingetcreate submit winget\KohakuLab.KohakuTerrarium\<version>
```

For later releases the workflow can do it with `WINGET_TOKEN`. It has to be a classic token with the
scope `public_repo`, which reaches every public repository of its account: use an account made for this.

**Site.** `docs/redirects.mjs` puts the lines of `repository/redirects.txt` into the site that Cloudflare Pages
builds from `main`, in that order and before its other rules.

## When a key is lost or stolen

Users trust both public keys from the start, so the spare takes over without anybody doing anything:

```sh
python packaging/linux/repository/keys.py replace --with kt-spare-key.asc --spare kt-new-spare.asc
```

Then publish a release, which signs the lists again. New users get the spare and its successor as
their two keys.

- **Users of before** know the old key and the spare, not the successor. A second loss would make them
  fetch the source file again, so tell them in the release notes after a replacement.
- **A stolen key** stays trusted by those users until they fetch the source file again. Whoever has it
  would still need to change the `package-index` branch or the site to reach anybody.
- **Both keys lost:** run `make` again. apt and dnf then refuse the source until each user fetches the
  source file again.

## Try it

```sh
python packaging/linux/repository/trial/run.py --packages dist/3.0.0 --version 3.0.0 \
    --newer dist/3.0.1 --newer-version 3.0.1
```

Needs Docker. It makes a throwaway key, serves the lists and packages as the site and GitHub would, and in
Ubuntu, Debian and Fedora adds the source, installs, starts `kt serve`, upgrades, goes back and removes;
changed lists and packages must be refused.
