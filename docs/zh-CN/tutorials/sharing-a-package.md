---
title: 分享包
summary: 用 git 地址把包给别人、发布下一个版本，并上架到市场。
tags:
  - tutorials
  - package
  - marketplace
---

# 分享包

**问题：** 你已经[自己动手](first-package.md)或[在 Studio](first-package-in-studio.md) 做好了一个包，想让别人也拿得到，之后的新版本也一样。

**结果：** 任何人都能用地址安装 `plant-shop`，更新时不会弄丢自己的修改；你愿意的话，也能在市场里找到它。

**先备条件：** 上面任一篇教程做出来的文件夹 `plant-shop`，还有 Git 和 GitHub 账号。第 1 到 4 步用其他 git 服务器也可以。

只给一个朋友的话，把文件夹压成 zip 文件就够了：对方在**资源库** → **从来源安装**选这个文件。不过这样没有更新。

## 第 1 步：当一次什么都没有的人

你的电脑上什么都已经有了。用一个空的 KT，就知道陌生人会拿到什么：

```bash
export KT_CONFIG_DIR=/tmp/empty-kt        # PowerShell：$env:KT_CONFIG_DIR = "C:\empty-kt"
kt install ./plant-shop
kt validate @plant-shop
```

`kt install` 会说陌生人缺了什么：你自己项目里的文件（`@/…`）、别的包，或装不上的库。`kt validate` 会加载每个部分、组装每只生物，不需要模型，并说明哪个文件的哪一行有问题。做完就把这个终端关掉。

## 第 2 步：说明它是什么

`plant-shop/kohaku.yaml` 的开头，是别人安装之前会看到的：

```yaml
name: plant-shop
version: "0.1.0"
description: A clerk that reserves plants.
framework: ">=3.0,<4.0"
```

`framework` 写的是你试过的 KohakuTerrarium 版本。用其他版本也装得上，只是会提醒你还没试过。

再加一份 `README.md`，以及说明别人能怎么使用的 `LICENSE`。文件夹里不要放任何密钥：每个人用自己的。

## 第 3 步：给它一个地址

在 GitHub 上建立一个空的公开仓库，然后：

```bash
cd plant-shop
git init -b main
git add .
git commit -m "First version"
git tag v0.1.0
git remote add origin https://github.com/you/plant-shop.git
git push -u origin main --tags
```

别人需要的就只有这个地址，填在**资源库** → **从来源安装**，或在终端运行：

```bash
kt install https://github.com/you/plant-shop.git
kt run @plant-shop/creatures/clerk
```

## 第 4 步：下一个版本

改好之后，把版本写成 `version: "0.2.0"`，然后：

```bash
git commit -am "Reserve several plants at once"
git tag v0.2.0
git push origin main --tags
```

别人在包上按**更新**，或运行 `kt update plant-shop`。他们在自己那份里改过的东西（例如另一段提示词）会留着；你也改了同一个文件时，用你的，他们的会另外收好，更新时会说放在哪里。

## 第 5 步：上架到市场

上架之后，它会出现在**资源库** → **浏览**，只要 `kt install @plant-shop` 就能安装。市场 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是 GitHub 上的一份清单；包还是放在你自己的仓库，而且必须是 GitHub 上公开的仓库。

1. Fork TerrariumMarket。
2. 加上 `entries/plant-shop/entry.yaml`：

   ```yaml
   name: plant-shop
   repo: https://github.com/you/plant-shop
   description: A clerk that reserves plants.
   tags: [creatures, tools]
   author: you
   license: MIT
   framework: ">=3.0,<4.0"
   versions:
     - tag: v0.2.0
       released: "2027-01-15"
   ```

3. 加上 `entries/plant-shop/README.md`，写长一点的介绍。
4. 用 Node.js 重新生成清单。它会把你的条目写进 `registry.yaml`，没有做的话，第 5 步的检查不会通过：

   ```bash
   npm install
   npm run build-index
   ```

5. 提交这三个文件，开一个 pull request。检查会自动看条目的格式，其他的由维护者看过再合并。

条目要这样写：

| 条目里的 | 必须是 |
|---|---|
| 文件夹名称、`name` | 你的 `kohaku.yaml` 里的 `name`：3 到 40 个小写字母、数字、`-`、`_`，字母开头 |
| `description` | 10 到 200 个字符 |
| `tags` | 1 到 8 个，其中一个是 `creatures`、`terrariums`、`plugins` 或 `tools` |
| `author` | 你的 GitHub 名称 |
| `license` | [SPDX 名称](https://spdx.org/licenses/)，例如 `MIT` |
| `versions` | 已经存在的 tag，最新的放最前面；那个 tag 的 `kohaku.yaml` 要有相同的 `version` 和 `framework` |

出下一个版本时，再开一个 pull request，把新的 tag 加在 `versions` 最上面。要收回某个版本，就在它下面写 `yanked: true`：除非有人指名要那个版本，否则不会再装到它。

## 接下来

- [包](../guides/packages.md)：需要的其他包、Python 库，以及自己的市场。
- [TerrariumMarket 的规则](https://github.com/Kohaku-Lab/TerrariumMarket/blob/main/CONTRIBUTING.md)。
