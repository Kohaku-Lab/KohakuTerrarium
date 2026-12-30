# KohakuTerrarium 3.0.2

[English](en.md) · [繁體中文](zh-TW.md)

这一版是 [3.0.1](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.1) 之后的小修复。下载下面的文件，或者用[网站](https://terrarium.kohaku-lab.org)上的那一行命令安装。

## 新功能

- 自己添加的 `codex` 类型供应商，现在也能接别的画图模型，比如 `gemini-nano-banana-3`：在**设置** → **模型** → **画图用的模型**里添加一个，再选调用方式（OpenAI 图片、Gemini 或 Codex）。同一个地址和密钥，对话和画图都能用（#861）。[指南](../../../docs/zh-CN/guides/models-and-keys.md#画图用的模型)
- 生物用 `edit` 和 `multi_edit` 改文件的一部分时，不用先读一遍，省一步。用 `write` 整个替换文件时，还是要先读过。
- KT 出问题时，`kt triage` 会启动你电脑上的 Claude Code、Codex 或 Antigravity，并告诉它你这个 KT 的情况。它会和你一起找原因，要动手修或提交 issue 之前都会先问你。KT 本身启动不了时也能用（#873）。[说明](../../../docs/zh-CN/reference/cli.md#kt-triage)

## 修复

### 页面和桌面应用

- 聊天里的工具调用和思考，从第一个起就折叠成一行。这一行会写出正在跑什么、哪里出错，点开能看到全部。
- KT 一跑起来，托盘菜单就显示运行中，文字跟着应用的语言；太长的对话标题会截短。
- 触摸屏上按过的按钮，不会再一直灰着。
- KT 的简体中文请母语读者读过、润色过了（#874）。

### 团队、扩展包和生物

- 重启后团队的频道顺序不变；改了名的频道也留在原来的位置。
- 卸载用 `-e` 安装的扩展包时，资源库和 `kt uninstall` 会告诉你它的文件夹会保留，以及在哪里。
- Windows 上卸载这类扩展包时，如果别的程序正占着它的链接，KT 会等一下。
- kt-agy 0.1.7 默认改用 `gemini-helium`，感谢 @hulyhulyhuly（[kt-agy#6](https://github.com/Kohaku-Lab/kt-agy/pull/6)）。

### Gems

- **记得以前的事**只在有新的事到了 Gems 那里时才花 token；KT 知道同一个服务有小模型时就用它，设置里也会写用的是哪个模型。

### 终端

- 连接断一下又恢复后，ktui 显示的生物、频道、名称和回答都是最新的；中断的回复接着写时，也不会多出一个空格。

## 感谢

感谢 @172908710 反馈 #861，还润色了简体中文（#874）。感谢 @felix920506 提出 #864，并做出了 `kt triage`（#873）。
