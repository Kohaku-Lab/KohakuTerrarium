---
title: Downloads that do not arrive
summary: What KT does when GitHub, PyPI or another place does not answer or crawls, as in mainland China, and how to choose where files come from.
tags:
  - guides
  - install
  - network
---

# Downloads that do not arrive

GitHub, PyPI or Google's servers do not answer everywhere, or send a few kilobytes a second. KT then takes the
file from another place by itself. On a network where all of them are fast, nothing changes and nothing more is
asked.

If you have a proxy, KT uses the one your system is set to, and nothing on this page needs a change:
[Company and school networks](company-networks.md).

`kt doctor` measures the places and says which are slow:

```sh
kt doctor
```

## What KT does by itself

1. It asks the official place first.
2. When that does not answer within six seconds, or sends less than 100 KB a second, KT measures the other
   places it knows. It changes to a clearly faster one and goes on where the file stopped.
3. It remembers for a day which place is good on this network, and begins there. On another network it
   starts from the official place again.

| What | Other places |
|---|---|
| Python libraries, also those of the browser, of pictures and sounds, and of voice | The mirrors of PyPI at Huawei, Aliyun, Tencent and Tsinghua (TUNA) |
| Chromium for the [browser](browser.md), Python for other computers | npmmirror |
| The list of releases, the marketplace, the packages in it, the installers, stickers, model prices | `terrarium.kohaku-lab.org`, KT's own site |
| The voice model Whisper large v3 turbo | ModelScope |

**With `automatic`, a mirror cannot change a file unnoticed.** KT compares the SHA-256 of what a mirror sends with the one it has from
the official place or from its own site. A file that differs is thrown away and fetched from elsewhere. The lists
themselves have no such number, so they come only from GitHub or from KT's own site, and an older list never
takes a version back. For the libraries that `pip` looks up itself, KT's site hands on
the list and the checksums of PyPI with the files of a mirror. The lists of the mirrors themselves are used only when
you choose `china`.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Choose where files come from | Settings → **Version and updates** → **Download sources** | `ctrl+k` → **Download sources** | `kt config downloads set kind <automatic\|official\|china>` |
| Name addresses of your own | The same card → **Addresses of your own** | | `kt config downloads set own <https://START/=https://MIRROR/>` |
| See how fast each place is | | | `kt doctor` |

## Choose the places

| Choice | What it does |
|---|---|
| `automatic` | As above |
| `official` | Only the official places, however slow |
| `china` | Mirrors in mainland China first, the official places last |

For one terminal only:

```sh
export KT_DOWNLOAD_SOURCES=china
```

The variable stands above the setting.

### Addresses of your own

For a mirror KT does not know, say which addresses it replaces. KT asks it first, for everything that begins
like this, `git` included:

```sh
kt config downloads set own https://github.com/=https://mirror.example/github/
```

Several stand one behind another. On the page each has a line. A mirror you name is trusted with the lists too,
so name only one you trust.

An index you set for `pip` or `uv` is used for all libraries, whichever of the two KT runs. KT then asks no other one.
All settings for a network without the open internet are in
[Company and school networks](company-networks.md#mirrors-and-no-direct-internet).

## Install where GitHub does not answer

The one-line install finds the way by itself: it takes the Python from npmmirror, KT and its libraries from the mirrors
of PyPI, and the list with the checksums from KT's own site. `KT_DOWNLOAD_SOURCES=china` skips the wait for GitHub:

```sh
export KT_DOWNLOAD_SOURCES=china
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
$env:KT_DOWNLOAD_SOURCES = "china"
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

With Python 3.10 or newer, `pip` does it too:

```sh
pip install -i https://terrarium.kohaku-lab.org/get/pypi/huawei/ kohakuterrarium
```

KT itself then comes from its own site, as soon as a version is out, and its libraries from the mirror at Huawei Cloud,
both with the checksums of PyPI. For another mirror write `aliyun`, `tencent` or `tuna` in place of `huawei`. Those get new
libraries later, sometimes by hours, and `pip` then says `404` for one of them.

The first creatures come with KT, so `kt` can start without another download.

## What has no other place

- **The voice models Qwen3-ASR and Breeze** are only at Hugging Face. `HF_ENDPOINT` names a mirror, but the known
  ones send large files on to Hugging Face. Take Whisper large v3 turbo, or let a
  [service hear](voice.md), which needs no model on this computer.
- **The desktop app and the packages of apt, dnf, winget and Homebrew** come from GitHub.
- **The Docker images** are at GitHub, on `ghcr.io`.
- **Programs of other companies**, such as Claude Code: KT does not download them. Install them as their makers say.
- **A package from a Git address** that is not in the marketplace comes from that address only.
- **The model itself.** Use a provider that is reached from where you are: [Models and keys](models-and-keys.md).
