# KohakuTerrarium 3.0.10

[English](en.md) · [繁體中文](zh-TW.md)

这是一个小版本，在 [3.0.9](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.9) 之后修复了七个问题。下载下面的文件，或者用[网站](https://terrarium.kohaku-lab.org)上的那一行命令安装。

感谢 @wfjsw 把桌面应用的问题反馈得很清楚（#911）。

## 修复

- 朝目标工作的生物（`/goal` 或 Drive），以前每次运行只会拿到目标的前 240 个字符、最多六项完成条件，设下的限制则一条也拿不到。现在每次都会拿到完整的目标。
- 在桌面应用里按鼠标侧键，或在 Windows 上按 `Alt+←`，会退回“正在启动 KohakuTerrarium…”那一页，窗口就停在那里。现在会留在 KT 里（#911）。
- 在 Windows 上，用到 KT 的 Python 脚本如果从另一个程序接收输入，第一轮可能会卡住。现在能正常跑完。
- 桌面和手机应用自带的 kt-biome 更新到 4.2.3。团队 `adaptive_team` 会按带头那只的需要增加成员，以前到五只就停了。
- 模型放在回答下面的按钮，点下去会发出模型写好的一段话，内容可能比按钮上的字还多。现在把鼠标移到按钮上，就能先看到整段。
- 用 Grok 账号登录时，xAI 提供的模型列表少了思考强度，还会列出 xAI 隐藏的模型，有些写法甚至整份读不了。现在会完整读取，Grok 出了新模型会自己出现，也能选思考强度。KT 内置的 Grok 模型也可以选思考强度了。
- Google 的 Antigravity CLI 换了新的登录方式 `agy login`。用它登录之后，再运行 KT 以前让你运行的那条命令，会被 agy 拒绝。现在 KT 给出的是新命令，手机应用用的也是它。配合 kt-agy 0.1.9，在没有系统密钥环（keyring）的地方，比如 Android、WSL、容器里或通过 SSH 连接时，生物也能找到这份登录。
