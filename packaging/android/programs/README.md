# The programs of the app

Android 10 and later let an app start only files that were installed with it. A program that
the app downloads can be mapped into memory as code, but not started. So the app brings what
starts it, and the user downloads the program.

`build.py` builds four files into `packaging/android/bin/<abi>/`, in Docker:

| File | What it is | arm64, unpacked |
| --- | --- | --- |
| `libktmusl.so` | musl, as loader and libc of Claude Code | 0.7 MB |
| `libbash.so` | bash | 1.4 MB |
| `libgit.so` | git | 4.1 MB |
| `libgitremote.so` | git over https, with curl and Mbed TLS | 3.8 MB |

Beside them it writes `bin/licences.json`, the texts of the licences as each maker ships them.
The app shows it in Settings, Software; `postcreate.py` refuses to build an app without it.

They add 5.6 MB to the APK. The names are as they are because Android unpacks only `lib*.so`,
into the one folder from which an app may start files. `pyproject.toml` asks for them unpacked
(`useLegacyPackaging`).

Claude Code and Antigravity are never in the APK. `hosting/on_phone` fetches each from its
maker when the user presses **Install here**, and checks it.

## How a program starts

`<KT folder>/programs/bin` is the first folder on PATH. `claude` there is a link to the loader,
and `.claude` beside it leads to the program. The loader looks at the name it was started by:

- a program for musl (Claude Code) it loads itself;
- a program for Android (Antigravity) it hands to `/system/bin/linker64`;
- a script goes to its interpreter.

The program is not changed on the disk nor in memory.

## What is changed in musl

`libc/apply.py` edits musl, `libc/android/` adds three files:

| File | What it does |
| --- | --- |
| `app_start.c` | Finds the program by the name; answers system calls that Android ends a process for with "not known", whatever signals the program handles itself |
| `app_execve.c` | Starts children the same way: a file that Android does not start by itself goes through the loader, and `/bin/x` or `/usr/bin/x` that Android does not have is `x` on PATH |
| `app_lookup.c` | Asks the name service of Android; an app has no `/etc/resolv.conf` |

`KT_APP_LOADER` names the loader for the children.

## Another version

Change the version, the addresses and the SHA-256 in `sources.toml` (the maker first, then
at least one mirror; `packaging/fetching.py` asks them in turn), run `build.py --abi x86_64` for an
emulator or `build.py` for phones, and go through section 0a of `../device-checks.md`.

## Licences

bash is GPL-3.0-or-later, git GPL-2.0-only, curl, musl and zlib have licences like MIT, Mbed TLS
may be used under GPL-2.0-or-later. Who gets the APK may ask for the sources: the workflow puts
`...-android-programs-sources.tar` beside it, written by `build.py --offer`, with the archives,
our changes and this build.
