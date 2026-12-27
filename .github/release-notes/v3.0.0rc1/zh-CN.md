# KohakuTerrarium 3.0.0rc1

[English](en.md) · [繁體中文](zh-TW.md)

3.0 的候选版，给想在正式发布前先用，或想为它做点东西的人。到目前为止，它只在少数几台电脑上运行过。
如果你的工作离不开 KT，又没有时间处理突发状况，请先留在
[2.2.7](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v2.2.7)，等 3.0 发布。

- [3.0 有什么新东西](../v3.0.0/zh-CN.md)，以及从 2.2 更新前要知道的事
- [还没有在真实环境试过的](../v3.0.0/zh-CN.md#还没有在真实环境试过的)

## 安装

**先备份：** 关掉 KT，复制 `~/.kohakuterrarium` 文件夹。[备份](../../../docs/zh-CN/guides/back-up-and-move.md)

- **桌面应用和一行命令的安装：** 下载下面的文件，或用[下载页](https://terrarium.kohaku-lab.org/zh-CN/download)的一行命令，直接装在 2.2.7 上面。对话、设置和包都会保留。KT 会提醒你下一个候选版，然后是 3.0.0；换到 3.0.0 以后，就只收到正式版。
- **pip：** 在虚拟环境里运行 `pip install "kohakuterrarium[ktui]==3.0.0rc1"`。
- **Docker：** 标签是 `3.0.0rc1`。`latest` 还是 2.2.7。
- **VS Code：** 下面的 `.vsix` 文件，用 `Extensions: Install from VSIX...` 安装。
- **Android：** 下面的 `.apk` 文件。还没有人在真的手机上试过。

apt、dnf、Homebrew、winget 和 VS Code 商店，要等 3.0.0 或更晚。桌面应用的安装包写的是 3.0.0，因为 Windows 和 macOS 没有候选版这种编号；“设置 → 版本与更新”会写你装的是哪一个。

在 2.2.7 里选了 `beta` 频道的话，那里也会提醒你更新到 rc1；不过你会一直留在 `beta`，3.0 之后的候选版也会收到。

## 退回 2.2.7

- **桌面应用和一行命令的安装：** “设置 → 版本与更新 → **回滚到 …**”，或运行 `kt self-update --rollback`。如果 `beta` 是你自己选的，先运行 `kt self-update --channel stable`，不然 2.2.7 又会提醒你更新到 rc1。
- **之前没有装过 2.2.7：** `kt self-update --pin 2.2.7`。KT 会一直停在这一版，直到你运行 `kt self-update --pin=`。
- **pip：** `pip install "kohakuterrarium[ktui]==2.2.7"`。

2.2.7 打开的旧对话，是你更新前的样子：你在 3.0 继续的每一个，都写在旁边的新文件里。在 3.0 做的内容，2.2.7 打不开；再更新之后就会回来。

## 想请你帮忙的事

1. **继续一个 2.2.7 的真实对话**，最好是很长的，或有团队的。东西都还在吗？
2. **照平常的方式用几天**，有下一个候选版时，从 KT 里面更新。
3. **从还没有人试过的清单里挑一项试试**，如果你刚好有需要的东西。
4. **如果你在中国大陆：** 告诉我们安装、更新和下载包顺不顺利、快不快。GitHub 或 PyPI 连不上时，KT 会自己换一个地方下载，但还没有人在中国大陆试过。桌面应用的安装包仍然从 GitHub 下载，所以请用一行命令安装。`kt doctor` 会测量各个来源有多快。
5. **做点东西：** 生物、工具、插件或包都好。[分享包](../../../docs/zh-CN/tutorials/sharing-a-package.md)。为 2.2 写过包的话，请看[从 2.2 到 3.0](../../../docs/zh-CN/guides/from-2-to-3.md)。

**哪里坏了，或看不懂？** 到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 告诉我们，或填[问题反馈](https://github.com/Kohaku-Lab/KohakuTerrarium/issues/new?template=bug_report.yml)：你做了什么、看到了什么，再附上 `kt doctor` 的第一行和打叉的那几行。不要整份贴出来，里面有你的用户名和包的列表。发出截图或记录文件之前，先看看里面有没有密钥或私人内容。
