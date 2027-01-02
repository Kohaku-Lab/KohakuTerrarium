# KohakuTerrarium 3.0.10

[English](en.md) · [繁體中文](zh-TW.md)

这是一个小版本，在 [3.0.9](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.9) 之后修复了五个问题。下载下面的文件，或者用[网站](https://terrarium.kohaku-lab.org)上的那一行命令安装。

感谢 @wfjsw 把桌面应用的问题反馈得很清楚（#911）。

## 修复

- 朝目标工作的生物（`/goal` 或 Drive），以前每次运行只会拿到目标的前 240 个字符、最多六项完成条件，设下的限制则一条也拿不到。现在每次都会拿到完整的目标。
- 在桌面应用里按鼠标侧键，或在 Windows 上按 `Alt+←`，会退回“正在启动 KohakuTerrarium…”那一页，窗口就停在那里。现在会留在 KT 里（#911）。
- 在 Windows 上，用到 KT 的 Python 脚本如果从另一个程序接收输入，第一轮可能会卡住。现在能正常跑完。
- 桌面和手机应用自带的 kt-biome 更新到 4.2.3。团队 `adaptive_team` 会按带头那只的需要增加成员，以前到五只就停了。
- 模型放在回答下面的按钮，点下去会发出模型写好的一段话，内容可能比按钮上的字还多。现在把鼠标移到按钮上，就能先看到整段。
