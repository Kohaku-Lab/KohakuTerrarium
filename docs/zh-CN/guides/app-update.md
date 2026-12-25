---
title: 应用更新
summary: 桌面应用与一行安装怎么更新 KohakuTerrarium：做好的发布版、并列的版本、回到前一版、通道与镜像。
tags:
  - guides
  - update
  - desktop
---

# 应用更新

桌面应用与[一行安装](terminal-commands.md)会自己更新 KohakuTerrarium：启动器下载适合你系统的现成发布版，检查后放在现有版本旁边，下次启动时切换过去。用 `pip`、`pipx` 或 `git` 安装的，请用该工具更新；用 apt、dnf、winget 或 Homebrew 安装的 `kt`，以及用 apt 或 dnf 安装的桌面应用，由[该包管理器](package-managers.md)更新。

更新时不会在你的电脑上运行 `pip`、`venv` 或 `git`。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行 |
|---|---|---|
| 看版本、检查、更新 | 设置 → **版本与更新** → **检查更新**、**更新到 …** | `kt self-update --check-only`、`kt self-update` |
| 回到前一个版本 | 设置 → **版本与更新** → **回滚到 …** | `kt self-update --rollback` |
| 选择启动时怎么做 | 设置 → **版本与更新** → **自动更新** | |
| 选择通道 | 设置 → **版本与更新** → **要哪种版本** | `kt self-update --channel <name>` |
| 停在某个版本、使用镜像 | 设置 → **版本与更新** → **高级** | `--pin <version>`、`--feed-url <url>` |
| 更新窗口本身 | 设置 → **桌面应用** → [应用更新](desktop-app.md#更新) | |

## 工作方式

启动器是一个只用 Python 标准库的小程序。它知道当前用哪个版本，负责下载与解压发布版，并启动当前版本：

```
~/.kohakuterrarium/
├── app-settings.json
└── runtime/
    ├── active                      ← 当前用哪个版本
    ├── versions/
    │   ├── 3.0.0/                  ← 一份解压好的发布版
    │   │   ├── site-packages/
    │   │   ├── scripts/kt
    │   │   └── manifest.json
    │   └── 3.0.1/
    └── manifest-cache/             ← 各通道最近一次的清单
```

每个版本都有自己的目录。切换版本就是一次改写小小的 `active` 文件。运行中的进程不受影响，新版本在下次启动时生效。

## 首次启动

桌面应用自带一份发布版。第一次启动时会把它解压到 `versions/` 并设为当前版本，不需要网络。用较新的应用盖过旧的安装时，如果自带的发布版比使用中的新，也会改用它。

没有自带发布版时（例如一行安装），第一次启动会下载该通道最新的发布版。没有网络时会停下，并说明首次启动需要网络。

### 新版 Python

每个版本是为某一版 Python 构建的，这个 Python 由桌面应用或一行安装带来。KohakuTerrarium
只运行适合自己那版 Python 的版本。最新版本需要更新的 Python 时，更新会告诉你：直接在原来的安装上
重新安装 KohakuTerrarium。会话、设置和包都会保留，包需要的库会在下次启动时重新安装。用系统包管理器
（apt、dnf、brew、winget）安装时，Python 随更新一起到来。

## 更新

| 入口 | 怎么用 |
|---|---|
| **设置 → 版本与更新** | **检查更新**，再按 **更新到 …** |
| `kt self-update` | 立刻更新 |
| `kt self-update --check-only` | 解析并打印出最新版；有更新返回 0，已是最新返回 1 |
| `kt self-update --dry-run` | 解析并打印出将要安装的内容 |
| `kt self-update --rollback` | 指针回退到上一个已安装版本 |

更新不会修改当前运行的进程。更新成功后，离开并重启应用，新指针
会在下次启动时读取。

## 发布通道

| 通道 | 内容 | 何时选 |
|---|---|---|
| `stable` | 经过测试的发布 | 默认、推荐 |
| `beta` | 预发布候选 | 帮我们验证下个大版本 |
| `nightly` | 每日自动构建 | 追前缘 / 贡献者 |

在 **设置 → 版本与更新 → 要哪种版本** 选择，或用 `kt self-update --channel <name>`；选择会保留。

## 版本固定

固定到某个版本，忽略通道更新直到取消固定。适用于：

- 新版本破坏了你依赖的行为，你想留时间报告 + 等修复。
- 受管部署在多节点上统一一个已知版本。

`kt self-update --pin 3.0.0` 设置；`--pin ""` 清除。**设置 → 版本与更新 → 高级 → 固定版本** 列出该通道的版本。

## 自定义 feed（镜像 / 离线服务器）

公司 / 内网用户可以把发布 tarball 托管到自己的 HTTPS 服务器。
启动器需要：

- `<channel>.json` 清单放在 `<your-base-url>/<channel>.json`。
- 清单里的 tarball URL 指向你放工件的位置（你的镜像、内网、对象存储…）。

在 **设置 → 版本与更新 → 高级 → 发布来源** 选 **自定义镜像** 并粘贴 base URL，或运行：

```
kt self-update --feed-url https://internal.mirror/kt --channel stable
```

启动器会原样抓取 `<base>/<channel>.json`，再下载并验证
`(platform, py_abi)` 相符的工件。自定义 feed 支持与默认 GitHub Releases
feed 完全相同的通道 + 固定语义。

### 通道清单结构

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

平台标签：`linux-x64`、`linux-arm64`、`macos-x64`、`macos-arm64`、
`win-x64`。ABI 标签：`cp311`、`cp312`、`cp313`、`cp314`。

## 更新模式

| 模式 | 启动时行为 |
|---|---|
| `manual` | 不检查；你从 UI 显式更新 |
| `notify-on-launch` | 每天检查；有新版本就跳横幅 |
| `auto-on-launch` | 在 KohakuTerrarium 启动前先检查并安装 |

在 **设置 → 版本与更新 → 自动更新** 设置。

## 回滚

并列安装在磁盘上保留旧版本。回滚就是把指针改写回最近的非活动版本。
不需要重新下载。

退回之后不会又变回来。应用不会自己再装回你离开的那个版本，不论是用随附的版本，还是用 `auto-on-launch`；更新的版本照常会来，而你按 **更新** 或执行 `kt self-update` 时，也会装回那个版本。固定了版本时，应用不会装别的版本。

从 3.x 退回 2.x 时，KT 会照 2.x 当时留下的样子打开对话：3.0 用较新的格式为每个对话另存一份。在 3.x 里说过和做过的，回到 3.x 就会再出现；在 2.x 里给旧对话添加的内容，到时会成为单独的对话。在 3.x 里开始的对话，2.x 会列出来，但打不开；文件不会被改动。设置、密钥和账号都会保留。2.x 不认识「只能使用某些文件夹」的账号，这些账号在 2.x 里可以使用所有文件夹并运行命令。有这样的账号时，页面和 `kt self-update --rollback` 会说有几个。

```
kt self-update --rollback
```

或在 **设置 → 版本与更新** 按 **回滚到 …**。更新后的版本成功启动一次之后，KT 会保留当前版本，以及最近启动过的 `update.keep-versions` 个其他版本（默认 1），更旧的会删除；不论更新是随应用而来、从页面下载，还是用 `kt self-update`。正在运行的、固定的，以及还有程序在使用的版本不会删除。同一处的 **保留几个旧版本** 可以改这个数字；**设置 → 文件 → KT 的旧版本** 会显示它们占用的空间，并可以删除。

## 配置文件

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

手动编辑没问题；无效字段会退回默认值并打印一行警告，而不会卡住启动器。

桌面应用的 **设置 → 桌面应用 → 修复运行环境** 会清空 `runtime/versions/` 并重新安装。

## 启动器**不**依赖的

- `pip`：没打包、也不调用
- `venv` / `ensurepip`：不使用
- `git`：不调用
- PyPI：只查询配置的 feed（github_releases 或 custom）
- 任何第三方 HTTP 客户端：只用 `urllib`

可选的第三方依赖是 `zstandard`（用于 `.tar.zst`），以及用于系统证书与 SOCKS 代理的 `truststore`、`PySocks`（见[公司与学校网络](company-networks.md)）。`.tar.gz` 是
fallback 路径；如果你的镜像供应 `.tar.gz` 工件，没有 `zstandard` 一切
照常运作。

## 开发者提示

如果你从 git 工作树运行框架（在你自己的 Python 里 `pip install -e .`），
启动器与你无关。`kt self-update` 会发现你不在启动器安装里，什么都不改，
只列出更新的方法：`pip`、`pipx`，或在工作树里 `git pull`。

## 失败恢复

| 失败 | 表现 |
|---|---|
| 下载的文件与 sha256 不相符 | 删掉该文件，活动版本不动 |
| 新版本冒烟测试失败 | 删掉新版本，活动版本不动 |
| 磁盘已满，或文件夹无法写入 | 删掉解压到一半的内容；已安装的版本照常启动 |
| 指针文件无法读取 | 重新解压附带的发布，没有附带时下载最新版 |
| 活动版本的文件夹不见了 | 启动这里能运行的最高版本；没有时安装附带的或最新的发布 |
| 无法取得清单 | 用上次取得的清单；没有时更新以错误结束 |

什么都无法启动时，启动器会用你系统的语言（英文、中文、日文、韩文、德文）以一句话说明原因：
没有能运行的版本、无法下载、磁盘已满、文件夹无法写入，或另一个启动正在进行。这句话会出现在
终端或桌面应用的加载页；两者都没有时会跳出消息框。技术细节在 `logs/launcher.log`。

## 参见

- [设置参考](../reference/configuration.md)：所有设置字段
- [命令行参考](../reference/cli.md)：全部 `kt self-update` 标志
