# KohakuTerrarium 3.0.0rc1

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

A candidate for 3.0, for everybody who wants to use it before the release or make something for it. It has run on few computers so far.
If your work depends on KT and you have no time for a surprise, stay with
[2.2.7](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v2.2.7) and wait for 3.0.

- [What is new in 3.0](../v3.0.0/en.md), and what to know when you come from 2.2
- [What nobody has tried on the real thing yet](../v3.0.0/en.md#not-tried-on-the-real-thing-yet)

## Get it

**First a copy:** stop KT and copy the folder `~/.kohakuterrarium`. [Back up](../../../docs/en/guides/back-up-and-move.md)

- **Desktop app and one-line install:** take a file from below, or the one line of the [download page](https://terrarium.kohaku-lab.org/en/download), and
  install it over your 2.2.7. Sessions, settings and packages stay. KT offers you the next candidate and then 3.0.0; after that you get releases only.
- **pip:** `pip install "kohakuterrarium[ktui]==3.0.0rc1"`, in a virtual environment.
- **Docker:** the tag `3.0.0rc1`. `latest` stays at 2.2.7.
- **VS Code:** the `.vsix` file below, with `Extensions: Install from VSIX...`.
- **Android:** the `.apk` below. Nobody has tried it on a real phone yet.

apt, dnf, Homebrew, winget and the VS Code stores come with 3.0.0 or later. The desktop installers are named and numbered 3.0.0, because Windows and
macOS know no candidates; Settings → Version and updates says which one you have.

If you chose the channel `beta` in 2.2.7, you are offered rc1 there too, but you stay on `beta` and will also get the candidates after 3.0.

## Go back to 2.2.7

- **Desktop app and one-line install:** Settings → Version and updates → **Roll back to …**, or `kt self-update --rollback`. If you had chosen
  `beta` yourself, run `kt self-update --channel stable` first, or 2.2.7 offers you rc1 again.
- **Without a 2.2.7 before it:** `kt self-update --pin 2.2.7`. KT then stays at that version until you run `kt self-update --pin=`.
- **pip:** `pip install "kohakuterrarium[ktui]==2.2.7"`.

2.2.7 opens your old sessions as it left them: 3.0 writes a new file beside each one that you go on with. What you did in 3.0 does not open in
2.2.7. It is there again when you update.

## What we ask for

1. **Go on with a real session of 2.2.7**, best a long one or one with a team. Is everything there?
2. **Work with it for some days** as you always do, and update from inside KT when the next candidate comes.
3. **Try something from the list of what nobody has tried**, if you have what it needs.
4. **In mainland China:** tell us whether the installation, an update and a package come through, and how fast. KT takes another place by itself when GitHub or
   PyPI does not answer, but nobody in China has tried it yet. The desktop installers still come from GitHub, so take the one line. `kt doctor` measures the places.
5. **Make something:** a creature, a tool, a plugin, a package. [Share a package](../../../docs/en/tutorials/sharing-a-package.md).
   If you wrote one for 2.2, see [From 2.2 to 3.0](../../../docs/en/guides/from-2-to-3.md).

**Something wrong, or not to be understood?** Tell us on [Discord](https://discord.gg/xWYrkyvJ2s), in the QQ group `1097666427`, or with the
[bug form](https://github.com/Kohaku-Lab/KohakuTerrarium/issues/new?template=bug_report.yml): what you did, what you saw, and from `kt doctor` the first line and
those with a cross. Do not post all of it: it holds your user name and the list of your packages. Look for keys and private things in a picture or a session file before you send it.
