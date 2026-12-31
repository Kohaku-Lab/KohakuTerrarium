# KohakuTerrarium 3.0.6

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.5](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.5). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

Many thanks to @hulyhulyhuly, who repaired the push notifications for creatures run by another program (#887, #890).

## What is new

### Agents from outside

- An agent such as Claude Code that you invite into KT gets the pictures and files you give it, in its own chat and in a channel.
- When it runs on another computer, `kt-link get ID` fetches a picture or file for it.
- The page of an agent that manages the whole KT takes pictures and files too.

### Asking before changes

- The button that ends all asking says how far it reaches: **Never ask again, in any conversation**. With accounts on, an ordinary user reads **Never ask again, in any of my conversations**.
- After you press it, the chat says so in one line, and **Ask as before** in that line takes the answer back.

### Keeping creatures and Studio

- **Make a creature of this** and **Save this team…** keep what you switched and set in the conversation: tools, plugins, their options, timers, MCP servers. A message names what a config cannot hold.
- Studio opens and saves a creature that names a tool, sub-agent or plugin that is not there any more. It marks the part, and you can take it out. For a part that comes from the base creature, a button opens it there.

## Fixes

- A push notification comes when a creature run by another program, such as Claude Code or agy, has finished what you asked (thanks to @hulyhulyhuly, #887, #890).
- The number of tools is the same everywhere: the tools the creature can use now.
