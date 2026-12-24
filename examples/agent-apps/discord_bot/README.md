# Discord group chat bot

A character that takes part in Discord channels: it reads along, decides whether it has
something to say, remembers people and uses the emojis of the server.

Two ways to run the same bot:

| Start | What the model sees |
| --- | --- |
| `kt run examples/agent-apps/discord_bot` (`terrarium.yaml`) | one creature per channel that keeps its context: earlier messages once, then only what is new, edited or deleted |
| `kt run examples/agent-apps/discord_bot/config.yaml` | one creature for all channels that starts empty every time, with a snapshot of the chat |

For talking to your creatures from Discord you do not need this: `kt-biome` has Discord
as a chat app of KohakuTerrarium. This example shows how such a thing is built, with a
custom input and output, a plugin that owns a trigger, and custom tools.

## Set it up

1. Install the library in the environment KohakuTerrarium runs in:
   `pip install discord.py`
2. Make a bot in the [Discord developer portal](https://discord.com/developers/applications).
   Turn on **Server Members Intent** and **Message Content Intent** under **Bot**, and invite it to your server with the
   permissions to view channels, read the history and send messages.
3. Set two environment variables: `DISCORD_BOT_TOKEN`, the token of the bot, and
   `DISCORD_CHANNEL_ID`, the id of a channel (**Copy Channel ID** in Discord, with its
   developer mode on).
4. Copy `prompts/character-example.md` to `prompts/character.md` and write your
   character. Git ignores the copy.

For more channels, copy the entry under `creatures:` in `terrarium.yaml` and give each one
a name and an id of its own, or add ids to `channel_ids` in `config.yaml`.

## Emojis of your server

`custom/emoji_builder.py` collects the emojis of the servers the bot is in and has a model
describe them, so that the emoji tools can find one by its mood:

```bash
python examples/agent-apps/discord_bot/custom/emoji_builder.py
```

It takes your default model, or the one of `--llm`, which must be able to see images.
`--skip-captions` works without a model.

## Files

| File | What it is |
| --- | --- |
| `prompts/rules.md` | what the character may talk about and when it speaks |
| `filtered_keywords.txt` | words that are replaced before a message is sent |
| `memory/` | what it noted; appears when it first writes something |
| `custom/` | the modules the two configs name, with the code in `custom/botcore/` |
