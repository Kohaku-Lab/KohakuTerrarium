---
title: 应用更新
summary: 桌面应用和一行命令安装版怎么更新 KohakuTerrarium：现成的发布包、多版本并存、回滚、通道和镜像。
tags:
  - guides
  - update
  - desktop
---

# 应用更新

桌面应用和[一行命令安装](terminal-commands.md)版（包括用 winget 装的）自己更新 KohakuTerrarium：启动器下载适合你系统的现成发布包，校验后放在现有版本旁边，下次启动时切过去。用 `pip`、`pipx` 或 `git` 装的，用那个工具更新。用 apt、dnf 或 Homebrew 装的 `kt`，以及用 apt 或 dnf 装的桌面应用，由[对应的包管理器](package-managers.md)更新。winget 上的要等微软审核通过后才有。

更新过程不会在你的机器上运行 `pip`、`venv` 或 `git`。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行 |
|---|---|---|
| 看版本、检查、更新 | 设置 → **版本与更新** → **检查更新**、**更新到 …** | `kt self-update --check-only`、`kt self-update` |
| 回到上一个版本 | 设置 → **版本与更新** → **回滚到 …** | `kt self-update --rollback` |
| 选启动时做什么 | 设置 → **版本与更新** → **自动更新** | |
| 选通道 | 设置 → **版本与更新** → **要哪种版本** | `kt self-update --channel <name>` |
| 固定在某个版本、用镜像 | 设置 → **版本与更新** → **高级** | `--pin <version>`、`--feed-url <url>` |
| 更新窗口程序本身 | 设置 → **桌面应用** → [应用更新](desktop-app.md#更新) | |

## 工作原理

启动器是个只用 Python 标准库的小程序。它记着当前用哪个版本，下载、解压发布包，启动当前版本：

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

每个版本一个目录。切换版本就是一步改写那个小小的 `active` 文件。正在运行的进程不受影响，新版本下次启动时生效。

## 首次启动

桌面应用自带一个发布包。第一次启动时解压到 `versions/` 并设为当前版本，不需要联网。用更新的应用覆盖安装旧的时，如果它带的版本比正在用的新，也会切过去。

没有自带发布包时（比如一行命令安装），第一次启动下载所选通道的最新版本。没有网络就停下，提示首次启动需要联网。

### 新版 Python

每个发布包是针对某个 Python 版本构建的，这个 Python 由桌面应用或一行命令安装带来。KohakuTerrarium 只运行和自己这个 Python 匹配的发布包。当最新版本需要更新的 Python 时，更新会告诉你：把 KohakuTerrarium 覆盖着重装一遍。对话、设置和扩展包都保留，扩展包需要的库在下次启动时重新安装。这期间开着的 `kt` 或服务器，继续用它启动时的那个 Python。用系统包（apt、dnf、brew）装的，Python 随更新一起来。

## 更新

| 入口 | 做什么 |
|---|---|
| **设置 → 版本与更新** | **检查更新**，然后点 **更新到 …** |
| `kt self-update` | 立即更新 |
| `kt self-update --check-only` | 查出并打印最新版本；有更新返回 0，已经是最新返回 1 |
| `kt self-update --dry-run` | 查出并打印将要安装什么 |
| `kt self-update --rollback` | 把指针退回上一个装过的版本 |

更新不改动正在运行的进程。更新成功后退出应用再打开，下次启动时读到新指针。

## 通道

| 通道 | 内容 | 什么时候选它 |
|---|---|---|
| `stable` | 测试过的正式版 | 默认，推荐 |
| `beta` | 候选版（例如 `3.1.0rc1`），以及每个正式版 | 帮我们试用下一个版本 |
| `nightly` | 每天自动构建 | 尝鲜、贡献代码 |

在 **设置 → 版本与更新 → 要哪种版本** 里选，或运行 `kt self-update --channel <name>`；选了会记住。

### 试用候选版

候选版是正式发布前先给大家试用的版本。在设置里选 `beta`，或者直接装在现有的版本上：

```bash
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh -s -- --channel beta
```

```powershell
$env:KT_CHANNEL = "beta"; irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

装了候选版的人（用桌面应用的安装包装的也一样），会收到下一个候选版，然后是正式版；换到正式版以后，就只收到正式版。
想连以后的候选版也收到，就在设置里选 `beta`。`kt self-update --rollback` 可以退回上一个版本。

## 固定版本

固定到某个版本后，通道里的更新一概忽略，直到你取消固定。适合这些情况：

- 新版本把你依赖的某个行为改坏了，你想先不升级，留时间报问题、等修复。
- 统一管理的部署里，所有节点用同一个指定版本。

`kt self-update --pin 3.0.0` 设置固定，`--pin=` 取消。**设置 → 版本与更新 → 高级 → 固定版本** 里列出当前通道的版本供你选。

<a id="自定义-feed镜像--离线服务器"></a>

## 自定义更新源（镜像 / 离线服务器）

公司网络或隔离网络里，可以把发布 tarball 放在自己的 HTTPS 服务器上。启动器需要：

- 在 `<your-base-url>/<channel>.json` 放一个 `<channel>.json` 清单（格式见下）。
- 清单里的 tarball URL 指向你实际放文件的地方（镜像、内网、类似 S3 的存储……）。

在 **设置 → 版本与更新 → 高级 → 发布来源** 里选 **自定义镜像**，填上基础 URL，或者运行：

```
kt self-update --feed-url https://internal.mirror/kt --channel stable
```

启动器原样请求 `<base>/<channel>.json`，然后下载并校验 `(platform, py_abi)` 匹配的那个文件。自定义源在通道和固定版本上的规则，与默认的 GitHub Releases 源完全相同。

### 通道清单格式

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

平台标签：`linux-x64`、`linux-arm64`、`macos-x64`、`macos-arm64`、`win-x64`。ABI 标签：`cp311`、`cp312`、`cp313`、`cp314`、`cp315`。

## 更新模式

| 模式 | 启动时做什么 |
|---|---|
| `manual` | 从不检查；你在界面里手动更新 |
| `notify-on-launch` | 每天最多检查一次；有新版本就显示横幅 |
| `auto-on-launch` | 每天最多检查一次，有新版本就在 KohakuTerrarium 启动前装好 |

在 **设置 → 版本与更新 → 自动更新** 里设置。`manual` 在那里叫**不自动检查**，选了它，每天查一次[扩展包有没有新版本](packages.md#有新版的时候)也会停。

这里的“每天”由[设置文件](#设置文件)里的 `update.check-cache-hours` 决定。网页、ktui 和应用启动时共用一份结果，没过期就不重新查。点**检查更新**、运行 `kt self-update` 或打开**版本与更新**，都会马上检查；选了 `manual` 时，打开这一页不检查。

桌面版的窗口是[单独的一部分](desktop-app.md#更新)，也按这个选择更新。

## 回滚

版本是并存安装的，旧版本还在磁盘上。回滚就是把指针改回最近的那个非当前版本，不用重新下载。在 KT 重启之前，版本那张卡片会写着接下来是哪个版本，旁边有重启的按钮，也可以点一下继续用现在这个版本。

回滚到的版本会一直留着。点 **更新** 或运行 `kt self-update`，离开的那个版本就装回来；更新的版本照常会来。固定了版本时，应用不会装别的版本。

如果桌面版本身还是 3.0.0 以前的，而且 **自动更新** 选的是 **启动时自动安装**，重启之前先改成 **启动时提醒我**（版本那张卡片上就有按钮），旧版才会留着；不改的话，这个桌面版下次启动时又会装上 3.0。

随 KT 附带的 `kt-biome` 也会一起退回：旧版 KT 读不懂现在这份时，KT 会换回之前的那一份；没有之前的就先拿掉，等你回到新版再放回来。你改过的不会动。见[扩展包](packages.md#官方扩展包kt-biome)。

从 3.x 退回 2.x 时，KT 打开的对话停在 2.x 当时的样子：3.0 给每个对话另存了一份新格式的副本。你在 3.x 里说过、做过的内容，回到 3.x 时都还在；在 2.x 里往旧对话中追加的内容，到那时会成为一个独立的对话。在 3.x 里开始的对话，2.x 会列出来但打不开，文件原样不动。设置、密钥和账号都保留。2.x 不认识“只能用某些目录”的账号：这类账号在 2.x 里能用所有目录、能运行命令。有这种账号时，页面和 `kt self-update --rollback` 会告诉你有几个。

```
kt self-update --rollback
```

也可以在 **设置 → 版本与更新** 里点 **回滚到 …**。更新后的版本成功启动过一次后，KT 保留当前版本，外加最近启动过的 `update.keep-versions` 个其他版本（默认 1），更旧的删掉；不管这次更新来自应用、页面还是 `kt self-update`。正在运行的版本、固定的版本，以及还有程序在从里面运行的版本，永远不删。同一处的 **保留几个旧版本** 设置这个数；**设置 → 文件 → KT 的旧版本** 显示它们占多少空间，也可以删掉。

## 设置文件

`~/.kohakuterrarium/app-settings.json`：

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

可以手动改。无效的字段退回默认值并打印一行警告，不会把启动器卡死。

桌面应用里的 **设置 → 桌面应用 → 修复运行环境** 会清空 `runtime/versions/` 然后重新安装。

## 启动器不依赖什么

- `pip`：不打包，也不调用
- `venv` / `ensurepip`：不使用
- `git`：不调用
- PyPI：只查你配置的更新源（github_releases 或 custom）
- 任何第三方 HTTP 客户端：只用 `urllib`

可选的第三方依赖有：支持 `.tar.zst` 的 `zstandard`，以及支持系统证书和 SOCKS 网络代理的 `truststore`、`PySocks`（见[公司与学校网络](company-networks.md)）。`.tar.gz` 是后备格式；只要你的镜像提供 `.tar.gz` 文件，没有 `zstandard` 一切照常。

## 给开发者

如果你是从 git 检出运行框架（在自己的 Python 里 `pip install -e .`），启动器和你无关。`kt self-update` 会发现你不在启动器安装环境里，什么都不改，只打印这类安装该怎么更新：`pip`、`pipx`，或在检出目录里 `git pull`。

## 出错后怎么恢复

| 故障 | 结果 |
|---|---|
| 下载的文件和 sha256 对不上 | 删掉它，当前版本不变 |
| 新版本没通过冒烟测试 | 删掉它，当前版本不变 |
| 磁盘满了，或目录不可写 | 删掉解压到一半的内容；已安装的版本照常启动 |
| 指针文件读不了 | 重新解压自带的发布包，没有就下载最新版 |
| 当前版本的目录不见了 | 启动本机能运行的其他版本里最高的那个；没有就安装自带的或最新的版本 |
| 拿不到清单 | 用上次拿到的清单；没有的话，更新报错结束 |

什么都启动不了时，启动器用你系统的语言（英语、中文、日语、韩语、德语）用一句话说明原因：这里没有能运行的版本、一个版本也下载不到、磁盘满了、目录不可写，或者另一个启动正在进行。这句话显示在终端或桌面应用的加载页上；两者都没有时弹出一个消息框。技术原因记在 `logs/launcher.log`。

## 延伸阅读

- [配置文件参考](../reference/configuration.md)：所有设置字段
- [命令行参考](../reference/cli.md)：`kt self-update` 的全部参数
