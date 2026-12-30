---
title: 分享扩展包
summary: 用一个 git 地址把扩展包给别人，发布它的下一个版本，再上架到市场。
tags:
  - tutorials
  - package
  - marketplace
---

# 分享扩展包

**问题：** 你做了一个扩展包，不管是[手写的](first-package.md)还是[在 Studio 里做的](first-package-in-studio.md)，现在想让别人拿到它，以后的新版本也能拿到。

**做完之后：** 任何人都能从它的地址安装 `plant-shop`，能收到你的更新又不丢自己的改动；你愿意的话，在市场里也能搜到它。

**前提：** 上面两篇教程之一做出来的 `plant-shop` 文件夹，以及 Git 和一个 GitHub 账号。第 1 到 4 步换任何别的 git 服务器也一样。

只给一个朋友的话，把文件夹打成 zip 就够了：对方在**资源库** → **从来源安装**里选这个文件。不过这样没有更新。

## 第 1 步：用一个什么都没有的环境试一次

你电脑上什么都现成的。换一个空的 KT，才能看到陌生人拿到的是什么：

```bash
export KT_CONFIG_DIR=/tmp/empty-kt        # PowerShell: $env:KT_CONFIG_DIR = "C:\empty-kt"
kt install ./plant-shop
kt validate @plant-shop
```

`kt install` 会告诉你陌生人会缺什么：你自己项目里的某个文件（`@/…`）、另一个扩展包、装不上的库。`kt validate` 把每个部分都加载一遍，构建每只生物，不需要模型，出错的地方连文件和行号一起报出来。做完把这个终端关掉。

## 第 2 步：说明它是什么

`plant-shop/kohaku.yaml` 的开头几行，是别人安装前看到的内容：

```yaml
name: plant-shop
version: "0.1.0"
description: A clerk that reserves plants.
framework: ">=3.0,<4.0"
```

`framework` 写的是你实际试过的 KohakuTerrarium 版本。在别的版本上照样能装，只是会提示你没在上面试过。

再加一个 `README.md`，和一个说明别人可以怎么用它的 `LICENSE`。文件夹里不放任何密钥：各人用各人的。

## 第 3 步：给它一个地址

在 GitHub 上建一个空的公开仓库，然后：

```bash
cd plant-shop
git init -b main
git add .
git commit -m "First version"
git tag v0.1.0
git remote add origin https://github.com/you/plant-shop.git
git push -u origin main --tags
```

别人需要的就这些，在**资源库** → **从来源安装**里填地址，或者在终端里：

```bash
kt install https://github.com/you/plant-shop.git
kt run @plant-shop/creatures/clerk
```

## 第 4 步：发下一个版本

改点东西，写上 `version: "0.2.0"`，然后：

```bash
git commit -am "Reserve several plants at once"
git tag v0.2.0
git push origin main --tags
```

别人在扩展包上点**更新**，或者运行 `kt update plant-shop`。他们在自己那份里改过的东西（比如换了提示词）会保留；如果你也改了同一个文件，以你的为准，他们的那份另存起来，更新时会告诉他们放在哪儿。

## 第 5 步：上架到市场

上架之后，它会出现在**资源库** → **浏览**里，一条 `kt install @plant-shop` 就能装。市场 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是 GitHub 上的一份清单；你的扩展包仍然放在你自己的仓库里，而且必须是 GitHub 上的公开仓库。

1. Fork TerrariumMarket。
2. 添加 `entries/plant-shop/entry.yaml`：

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

3. 添加 `entries/plant-shop/README.md`，写一段更详细的介绍。
4. 用 Node.js 重新生成清单。它会把你的条目写进 `registry.yaml`，不做这步，第 5 步里的检查会失败：

   ```bash
   npm install
   npm run build-index
   ```

5. 提交这三个文件，开一个 pull request。有一项检查会看条目的格式，其余部分由维护者审过后合并。

条目里要这样写：

| 条目里的项 | 要求 |
|---|---|
| 文件夹名、`name` | 就是你 `kohaku.yaml` 里的 `name`：3 到 40 个小写字母、数字、`-` 和 `_`，以字母开头 |
| `description` | 10 到 200 个字符 |
| `tags` | 1 到 8 个，其中要有 `creatures`、`terrariums`、`plugins`、`tools` 之一 |
| `author` | 你的 GitHub 用户名 |
| `license` | 一个 [SPDX 名称](https://spdx.org/licenses/)，例如 `MIT` |
| `versions` | 实际存在的 tag，最新的排最前；那个 tag 下的 `kohaku.yaml` 里 `version` 和 `framework` 要一致 |

发下一个版本时，再开一个 pull request，在 `versions` 最上面加一个 tag。要撤回某个版本，在它下面写 `yanked: true`：之后除非有人明确指定这个版本，否则不会再有人装到它。

## 接下来看什么

- [扩展包](../guides/packages.md)：你的扩展包依赖的其他扩展包、Python 库，以及自建市场。
- [TerrariumMarket 的规则](https://github.com/Kohaku-Lab/TerrariumMarket/blob/main/CONTRIBUTING.md)。
