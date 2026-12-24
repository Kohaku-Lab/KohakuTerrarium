---
title: 在 Studio 做第一个包
summary: 在网页上做一只有自己工具的生物，试用，再带到另一台电脑。
tags:
  - tutorials
  - package
  - studio
---

# 在 Studio 做第一个包

**问题：** 你想要一只有自己工具的生物，平常用的是网页，之后还想让它在另一台电脑上运行。

**完成状态：** 一只会调用你的工具 `reserve` 的生物 `clerk`，和一个把两者都带走的包 `plant-shop`。

**前置条件：** 已经连接模型（`kt setup`，或 KT 的第一个画面）。

## 第 1 步：生物

1. 在左栏上方选 **Studio**。它会打开你的**本地项目**，那是 KT 里放你自己作品的文件夹。
2. 在**创建**下面选**只聊天**。
3. 名称写 `clerk`，在**它是做什么的？**写 *You are the clerk of a plant shop.* 右边会显示要写出的文件。
4. 按**创建生物**。

## 第 2 步：自己的工具

1. 在这只生物左边的列表里，**这个工作区**下面选**自己做一个…**，再选**它能调用的工具**。
2. 从**返回一个值**开始，名称写 `reserve`，**它是做什么的？**写 *Reserve plants for a customer.*：模型决定要不要调用它时读的就是这一句。`clerk` 旁边已经打勾：工具会接到它身上。
3. 按**创建工具**。这时工具已经能用：它会把收到的文字原样交回。
4. 在**表单**里可以改描述、参数和代码。代码的最后一行改成：

   <!-- kt-docs: not run: one line of a function -->
   ```python
   return ToolResult(output=f"Reserved: {args['text']}", exit_code=0)
   ```

5. 在右边的**试一下**，`text` 填 *three ferns*，按**运行**。KT 会先保存，再调用这个工具一次：那里会写出它的回答，或是哪一行出了什么错。

## 第 3 步：试用

回到左边的 `clerk`，按**运行**，再按**启动**。输入 *Please reserve three ferns.* KT 会先问“允许工具 reserve？”，按**允许一次**。对话里会出现 `reserve` 的调用，以及工具交回的内容。

在 Studio 改过之后，再按**运行**会用新的内容开始另一个会话。已经在运行的会话保持开始时的样子。

## 第 4 步：文件在哪里

Studio 的总览上方写着文件夹，点一下就会复制。里面有：

```text
creatures/clerk/config.yaml
creatures/clerk/prompts/system.md
modules/tools/reserve.py
```

用任何编辑器都能改。配置文件里把这个文件夹叫做 `@`，所以你的生物是 `@/creatures/clerk`，在终端也一样：`kt ui @/creatures/clerk`。

## 第 5 步：做成包

`@` 在每台电脑上都是不同的文件夹，所以直接把这些文件复制到别处不能用。包则有自己的名称：

1. 在总览最下面选**做成包…**。
2. 名称写 `plant-shop`，选好文件夹要放在哪里。`clerk` 已经勾选，`reserve` 会一起放进去。
3. 按**创建**。KT 写出文件夹，把 `@/…` 改成 `@plant-shop/…`，并直接从那里安装这个包。

包是一份副本：之后在本地项目改东西，不会改到它。要继续改包，选**在 Studio 打开**；它也列在工作区列表的**包**下面。

## 第 6 步：在另一台电脑上

把 `plant-shop` 用文件夹或 zip 文件带过去，或推到一个 git 地址。然后在那个 KT 的网页上用**资源库** → **从来源安装**，填入文件夹、zip 文件或地址，或在终端运行：

```bash
kt install ./plant-shop
kt ui @plant-shop/creatures/clerk
```

生物用到别的包（例如 `kt-biome`）吗？KT 会写进 `kohaku.yaml`，安装时就一起装好。只存在你电脑上的包没办法一起带走：做成包时网页会告诉你，`README.md` 里也有写。工具会导入的 Python 库，写进 `kohaku.yaml`：

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## 接下来

- [第一个包](first-package.md)：自己动手写同样的东西，还有一个有设置的插件和一个测试。
- [分享包](sharing-a-package.md)：版本、更新和市场。
- [包](../guides/packages.md)：包还能放什么，以及怎么发布。
- [生物](../guides/creatures.md)：生物的配置文件能写的一切。
