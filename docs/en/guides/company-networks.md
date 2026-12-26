---
title: Company and school networks
summary: KT behind a proxy, with certificates of the network, without the open internet, or with the home folder on a network share.
tags:
  - guides
  - install
  - network
---

# Company and school networks

KT uses the proxy and the certificates of your system. On most such networks there is nothing to
set. This page is for the others.

`kt doctor` tells what KT found: its line "way to the internet" names the proxy in use, and below the
checks it lists what of the internet is out of reach, and why.

## Proxy

KT looks for a proxy in this order:

1. The environment: `HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY`. `NO_PROXY` names what is reached without
   it: hosts, domains with everything below them, or networks such as `10.0.0.0/8`, separated by commas.
2. The settings of the system: Windows, with the setup script of a company too, macOS, or a Linux
   desktop with GNOME's settings.

Everything KT downloads or asks takes this way, and so do `git`, `pip`, `uv` and the MCP servers and agents it
starts. This computer itself is never asked through a proxy.

Addresses with `socks5://` work too. The proxy then looks up the names.

**A proxy that wants a name and a password.** Write them into the address, special characters as
`%` codes (`@` is `%40`):

```sh
export HTTPS_PROXY=http://name:password@proxy.example:3128
```

```powershell
$env:HTTPS_PROXY = "http://name:password@proxy.example:3128"
```

A variable set like this holds for this terminal only. For new ones, put the line into the file your shell
reads at its start (`~/.profile`, `~/.zshrc`), or on Windows into the environment variables of your account.
The one-line install says which of them are not kept yet.

The one-line install takes the same variable. On Windows it also signs in at the proxy of the system with
your Windows account.

**A proxy that wants your Windows account** (NTLM, Kerberos) works through a small helper on your
computer that signs in for you, such as Px or Cntlm. Point `HTTPS_PROXY` at the helper.

## Certificates

Some networks open encrypted connections and close them again with a certificate of their own. KT accepts
what your system accepts, beside the public certificates. So the file of your IT department belongs into the
system's store:

| System | How |
|---|---|
| Windows | Open the file, *Install certificate*, *Trusted Root Certification Authorities*. For your own account no administrator is needed |
| macOS | Add it in Keychain Access and set it to *Always Trust* |
| Debian, Ubuntu | Copy the `.crt` to `/usr/local/share/ca-certificates/`, then `sudo update-ca-certificates` |
| Fedora | Copy it to `/etc/pki/ca-trust/source/anchors/`, then `sudo update-ca-trust` |

Without the right to do that, `SSL_CERT_FILE` names one file with all certificates to accept. KT then accepts
only those, and tells the programs it starts to do the same. The file has to be in PEM form: text that begins
with `-----BEGIN CERTIFICATE-----`. The file therefore has to hold the public
certificates as well, unless the network opens every connection.

## Addresses that the network blocks

Many networks show a page of their own in place of a site they do not allow. KT then says "This network does
not let KT to …". Whoever runs the network can allow the address:

| Address | What needs it |
|---|---|
| `github.com`, `*.githubusercontent.com` | The install, updates, the library of packages and the packages themselves |
| `pypi.org`, `files.pythonhosted.org` | Python packages that a package of KT needs |
| The address of your provider, such as `api.openai.com` | The model |
| `auth.openai.com`, `chatgpt.com` | Signing in with ChatGPT, and its models |

## Mirrors, and no direct internet

Where only addresses inside the network can be reached, KT takes everything from there:

| What | Setting |
|---|---|
| The one-line install | `KT_INSTALL_BASE`: the address of a folder with the files of a release |
| Updates | `KT_FEED_URL` during the install, or a custom mirror in the settings: see [App update](app-update.md#custom-feeds-mirrors--offline-servers) |
| Python packages, also those of the [browser](browser.md) | `PIP_INDEX_URL` or `index-url` in pip's settings; `UV_DEFAULT_INDEX` where you use uv |
| Packages of KT | `KT_MARKETPLACE_SOURCES`: see [Packages](packages.md); git's `insteadOf` sends the addresses of GitHub to your own server |
| Chromium for the browser | `PLAYWRIGHT_DOWNLOAD_HOST` |
| [Stickers](stickers.md) | `KT_STICKERS_URL` |
| Models that [hear on this computer](voice.md) | `HF_ENDPOINT` for the models; the program that runs them comes from where Python packages do |
| Programs installed with npm | npm's own `registry` setting |
| A model inside the network | A provider with its own address: see [Models and keys](models-and-keys.md). `NO_PROXY` has to name its host when a proxy is set |

`kt doctor` asks the mirrors that you set, not the addresses they stand for.

git's `insteadOf`, for example:

```sh
git config --global url."https://git.example/mirror/".insteadOf https://github.com/
```

## Home folder on a network share

KT works with its folder on NFS or on an SMB share. There it writes its databases without a write-ahead log,
and keeps the index and the search data of your sessions on this computer, because these can be made again.

An SMB share on Linux has to be mounted with the option `nobrl`. Without it the share cannot
lock files, the databases of KT do not work, and the error says so. Where you cannot change the mount, put the
folder on this computer:

```sh
export KT_CONFIG_DIR=/var/tmp/$USER/kohakuterrarium
```

Use one session on one computer at a time.

## Without administrator rights

The one-line install, `pip` in a virtual environment and the `.exe` of the
[desktop app](desktop-app.md) put everything into your own folders.

## What does not go through a proxy

- Automatic detection of a proxy (WPAD), and setup scripts on macOS and Linux. Set `HTTPS_PROXY` there.
- Git addresses with `ssh`. Use the `https` ones.
- The Cloudflare tunnel of [use from outside](use-from-outside.md), which needs direct access to port 7844.
- Models from Hugging Face for the [history search](history-search.md) take only the variables of the environment
  or the proxy named in the settings of Windows or macOS.
