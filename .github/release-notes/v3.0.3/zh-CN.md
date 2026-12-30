# KohakuTerrarium 3.0.3

[English](en.md) · [繁體中文](zh-TW.md)

这一版是 [3.0.2](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.2) 之后的小修复。下载下面的文件，或者用[网站](https://terrarium.kohaku-lab.org)上的那一行命令安装。

## 新功能

- **设置** → **供应商**现在能看到你的 Claude Code 订阅用了多少，和 Codex 一样。需要 kt-claude-code 0.4.17；别的扩展包也能做到同样的事。
- 供应商的模型列表上方，会写着这份列表是哪个程序给的，比如 Claude Code 2.1.358。

## 修复

### 页面和桌面应用

- 连接供应商之后，设置页下面不会再把它列成还没安装的东西。
- 更新或重启后，开着的页面会自己换上新的模型列表，不用刷新。
- Android 应用的 Studio 里，接着试用、接着和饲育员聊、重新开始，不会再因为“Session is open in this process”而失败。
- 对话因为别处正在使用而打不开时，页面会用你的语言说明，不附进程号和文件路径。

### 对话和团队

- macOS 上打开对话，不会再偶尔卡住。
- Windows 上，团队还在启动时就停掉，不会再留下它的 Drive 文件。
