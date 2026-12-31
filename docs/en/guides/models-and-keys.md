---
title: Models and keys
summary: Add a provider, store its key or sign in, choose the default model, and change the model of one session.
tags:
  - guides
  - models
  - keys
---

# Models and keys

KT works with the models you already have: a ChatGPT, Grok, Claude, Antigravity, Kimi or GLM subscription, a
key of one of some twenty companies, or a model server of your own. Connect one here, choose the model that
new creatures use, and change the model of a running creature in the middle of a conversation.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Add the first provider | Settings → **Providers** | `/setup` | `kt setup` |
| Enter a key | Settings → **Providers** | `ctrl+k` → **Providers** | `kt config key set <provider>` |
| Use [several keys](#several-keys-for-one-provider) of one provider | Settings → **Providers** → **Add another key** in the menu of the provider | `ctrl+k` → **Providers** → the provider → **its keys** | `kt config key set <provider> --name <name>` |
| Sign in with a subscription | Settings → **Providers** | `/login <provider>` | `kt login codex` |
| Add a provider or your own model server | Settings → **Providers** | `ctrl+k` → **Providers** | `kt config provider add` |
| Delete a provider; each place asks whether its models go too | Settings → **Providers** | `ctrl+k` → **Providers** | `kt config provider delete <name>` |
| Choose what happens [when a service does not answer](#when-the-model-does-not-answer) | Settings → **Providers** | `ctrl+k` → **Providers** → the provider | `kt config provider outage` |
| Add a model | Settings → **Models** → **Add a model** | `ctrl+k` → **Models** | `kt config llm add` |
| Choose the default model | Settings → **Models** → **Default model** | `ctrl+k` → **Default model** | `kt model default <name>` |
| Change the model of a running creature | The model's name in the chat | `/model` | |
| Choose [the model that draws](#the-model-that-draws) | Settings → **Models** → **Model for pictures**; for one chat **Pictures** in its model picker | `ctrl+k` → **Default model for pictures** | `kt config pictures set model <name>`; in `kt run` `/model pictures` |
| Choose the model that writes down [what you say](voice.md) | Settings → **Models** → **Model for voice input** | | `kt config voice set <name>` |
| Start with another model once | | | `--llm <name>` with `kt ui`, `kt run` or `kt resume` |
| Check that it works | | | `kt doctor`, or `kt doctor --ping` for one real request |

With [accounts](authentication.md) on, only an administrator sees Providers and Models. On a KT with
[several machines](laboratory.md), **Manage on** in Providers chooses whose keys you change.

## What you have

Settings → **Providers** begins with the providers you have, each with its state, what is left of a
subscription and the next step. Below stands everything you can add, by its name: what KT found on this
computer, the subscriptions, the companies, and your own server. What you add there stays in the list;
the default model changes only under **Models**. The first provider is the exception: with it comes the
first default model.

### A subscription

| Subscription | How it is connected |
|---|---|
| ChatGPT | **Log in**, or `kt login codex`; KT can also use the sign-in of the Codex CLI |
| Grok | **Log in**; KT can also use the sign-in of the Grok CLI |
| Claude, Google Antigravity | your own signed-in `claude` or `agy`, through the packages `kt-claude-code` and `kt-agy`, which KT installs when you choose them |
| Kimi Code, GLM Coding Plan, OpenCode Go | a key from their page, entered at their name |

Claude Code, Codex and Antigravity can also be [creatures of a team](connect-agents.md) with their own loop
and tools. When a sign-in has expired, its row says so and has **Log in again**.

The row of the GLM Coding Plan shows how much of the 5-hour and the weekly limit is used, and the reset cards you
have. **Use** takes the card that expires first, after a question, because a used card can't be given back. KT never
uses one by itself. The cards of a team's plan are not shown.

### A key of a company

Choose the company, open its page for keys from there, and paste the key. KT tries it with one short
request, then asks which model you want if you may use several.

| Company | Its models |
|---|---|
| OpenAI, Anthropic, Google Gemini, xAI, Mistral AI | their own |
| DeepSeek, Qwen, Kimi (Moonshot AI), Z.ai (Zhipu GLM), MiniMax, Xiaomi MiMo | their own |
| OpenRouter, SiliconFlow, Together AI, Fireworks AI, DeepInfra, Hugging Face | those of many companies |
| Groq, Cerebras | open models, answered fast |

- **Two sites.** Qwen, Kimi, Z.ai, MiniMax and SiliconFlow have an international site and one for China,
  and a key works only at the site that made it. Paste it all the same: KT tries the sites of that company, uses
  the one that takes it, and says which one it was.
- **Where a key goes.** Only to the company it is for. A key whose beginning tells whose it is goes there also when
  it was pasted at another name; one that could be of several companies goes nowhere until you choose.
- **OpenRouter** also has a sign-in: you allow it on its page, and KT gets a key by itself.
- **No list of models.** Some keys may not read it. Then type the name of the model as the company writes it.

More models of a provider are under Settings → **Models** → **Add a model**.

### Another service with an address and a key

Choose **My own server or another provider** and enter the address its page calls *base URL*, with the key.
KT completes an address that only lacks its end, such as `/v1`, finds out which kind of API it is, and
goes on as above. A search in Settings for the name of a service leads to the same place.

For a name of your own, a type or an environment variable open **Set everything myself** below the address. A
provider added in this form is only looked at: KT reads its list of models and says whether address and key are
right, and no model is asked. When the provider has no model of the name you add, KT names the nearest ones.

Services differ in what they accept. KT learns it from the first refusal, and goes on by itself.

### A model on your own computer

Start the server first; Settings → **Providers** finds it on this computer by itself. KT knows Ollama,
LM Studio, vLLM, llama.cpp, SGLang, MLX LM, Rapid-MLX, oMLX, KoboldCpp and TabbyAPI by name, and takes any
other server that lists its models. It looks at the ports 11434, 1234, 8000, 8080 and 9931; for another port or
another computer enter the address there, such as `http://192.168.1.5:8000/v1`. When Ollama runs and
has no model yet, KT names one that fits the memory of the computer.

- **Room.** KT works best with a context of 32,000 tokens or more. Ollama: `OLLAMA_CONTEXT_LENGTH=32768`.
  llama.cpp: `-c 32768`. LM Studio: the context length when the model is loaded. vLLM: `--max-model-len`.
  KT asks the server how much there really is, which for Ollama is often far less than the model can take,
  and the chat says so. With less than 100,000 tokens a creature gets shorter tool results and shorter
  instructions, and with little room only the tools it needs most: it knows the names of the others and
  fetches one with `info`. There is nothing to set.
- **A message too long for the context.** The chat says so before it is sent. The creature gets the beginning,
  the end and the place of a file with the whole text, which it reads in parts. Should a request still be too
  long, for example because of a very long system prompt, Ollama leaves out a part of it without an error, and
  the chat says that too.
- **Files with less than 100,000 tokens.** What you give in one message takes at most three eighths of the context
  together: the beginning of a text, the first pages of a PDF, the first minutes of a sound, some of the pictures.
  The creature is told what is missing and goes on with `read`. With 8,000 tokens it hears about a minute and a
  half at once. When you change to a model with more context, that one gets more of the same recording and
  all of the pictures.
- **Tools.** When the server takes no tools for a model, KT has it write its calls as text, which works
  less well, and the chat says so. llama.cpp: `--jinja`. vLLM: `--enable-auto-tool-choice`
  with the `--tool-call-parser` of the model. Ollama: a model marked with *tools*.
- **Pictures, sound, video.** llama.cpp says what the model takes. For the others choose it under
  Settings → **Models** → the model → **All settings** → **Takes beside text**; see
  [Sound and video](giving-files.md#sound-and-video).
- **Loading.** While the server still loads the model, the creature waits and the chat says so. It also
  waits up to an hour for the first word of an answer.

## Which model a creature uses

The first of these that is set:

1. the model given with `--llm`, or chosen in the session;
2. `controller.llm` (or `controller.model`) in the creature's [configuration](configuration.md#how-do-i-switch-the-model);
3. the default model.

A choice in a session changes that one creature. The others in the session, and new sessions, keep theirs.

A session you open again goes on with the models chosen in it. A creature for which nobody chose one follows
the default model, but it stays what it is: one that KT runs is not given to another program when the default
model belongs to that program (such as `claude-code/...`), nor the other way round. It then keeps the model it
had. When a chosen model cannot be used any more, the chat says so and names the one it goes on with.

A model is written `provider/name`, for example `codex/gpt-6.2-sol`. `kt model list` shows the
few that KT recommends at the providers you have a key for, `kt model list --all` every one. The lists in the
app and in ktui do the same: the others are behind "more", and a search finds them all. A model that has been
succeeded stays usable and names the newer one. Variations such as the reasoning effort follow an `@`: `anthropic/claude-opus-5.6@reasoning=xhigh`.

## The model that draws

A creature with the tool `image_gen` makes and changes pictures: in the proportions and size you ask for, up to
8K where the model can, several variants at once, a transparent ground, a set that belongs together, a looping
GIF. The model that draws is another one than the model it talks with, and you choose it in the same place:

- **For every creature:** Settings → **Models** → **Model for pictures**.
- **For one conversation:** the model's name in the chat → **Pictures**. The row is there when the
  creature has the tool.

What was chosen in the chat counts first, then what the creature's config says, then the setting.
While nobody chose anything, a service draws that you are signed in to or have a key of.

| Service | Needs | Models | Pictures it can work from |
|---|---|---|---|
| ChatGPT | the sign-in | GPT Image 2.6 and 2.5, each as Sunburst and Flare | 5 |
| OpenAI | a key | the same | 16 |
| Gemini | a key | Nano Banana 3, 2.1, 2, 2 Lite, Pro | 14 |
| Grok, xAI | the sign-in, or a key | Grok Imagine Image 2.0, Grok Imagine Image | 5 |
| OpenRouter | a key | those of OpenAI, Google and xAI | as the model |

**Last pictures that go along** says how many of the newest pictures of the conversation the model sees
with every request. At first the creature decides that for each picture. More of them keep a series
alike, and most services count each one as input.

**A model that is not in the list**, or a service of your own: **Add another model** below the list,
with its provider and its id. A provider of the type `openai` is asked in one of two formats:
*OpenAI images* (`/images/generations` and `/images/edits`), or *Gemini* (Google's own
`generateContent`) at the base URL of that provider. A provider of your own of the type `codex` has both, and
*Codex*, the way its GPT Image models are asked, so one address and key can serve its chat models and
`gemini-nano-banana-3`. KT waits up to ten minutes for a picture, and you can stop it
meanwhile. What is drawn is counted under the costs of the conversation; for a model whose price KT
does not know, the picture is counted without one.

A creature on a ChatGPT or Grok subscription has the tool by itself. For any other, write
`image_gen` under `tools:` [in its config](configuration.md).

**Videos.** A creature on a Grok subscription also has `video_gen`: a clip of 1 to 15 seconds, up to 1080p, from words
or from a picture it made or you gave it.

## Where keys are kept

| What | Where |
|---|---|
| Keys | `~/.kohakuterrarium/api_keys.yaml`, or the [system keychain](desktop-app.md#api-keys-in-the-system-keychain) |
| Codex sign-in | `~/.kohakuterrarium/codex-auth.json` |
| Models, providers, default model | `~/.kohakuterrarium/llm_profiles.yaml` |

A key you stored counts before one in the environment, such as `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`.
`kt config key list` shows which providers have one. A creature that runs takes a changed key at its
next turn.

## Several keys for one provider

A provider can have several keys, each with a name you give it. KT uses the first one of the list
that works:

- A key with no credit or quota left is passed over, and the request goes on with the next one.
- A key that is limited for a moment rests for the time the service names; then it is used again.
- A key the service does not accept is passed over too.
- When every key rests or is used up, KT does [what it does when a service does not answer](#when-the-model-does-not-answer).

The chat says once that KT changed the key, with the name of the one in use. Settings → **Providers** shows
the keys with the last characters of each and how it is, and there you put them in order, rename, change,
test or remove them. **Go on with the next key** turns the change off for a provider: then only the first key is used.

To use one key for a conversation, choose it under **Key** in the model picker of the chat, or with
`/model key <name>`. A creature names its key with `key_name` in [its config](../reference/configuration.md).
Such a key comes before the others; when it is refused, the same rules hold.

- Every creature of this computer knows which keys rest or are used up, and creatures on [other machines](laboratory.md)
  that use the keys of the host do too. Without a time from the service, KT tries a limited key again
  after a minute, a used-up one after an hour and a wrong one after a day; **Test** tries it at once.
- A key in the environment is the first one when you add another, and stays outside KT.
- Model calls, sub-agents, compaction, pictures, voice and the web search with a DeepSeek key all take
  their key from this list. Subscriptions are no keys and are not in it.
- An older KT uses the first key of the list.

## What the provider gets to see: privacy and training

KT runs on your computer and has no server that your conversations go to. The model is what
sits elsewhere: with every request its provider gets the prompt of the creature, the
conversation, and with it each file, picture and command output that the creature has read.
Files it has not read stay with you. The page of the creature in a session says which
provider that is.

Whether the provider keeps this or trains models with it is in its terms, not in KT's hands,
and KT does not know it. It often differs between a key (API) and a subscription, and some
accounts have a switch for it: look at the privacy page of your provider.

- Nothing leaves the computer with [a model of your own](#a-model-on-your-own-computer).
- Other services get what you use them for: a web search its words, an [MCP server](mcp.md)
  its calls, the search by meaning in the history its texts when you chose an API for it.
- To keep a file from a creature, start the session in a folder that does not hold it, and
  have it [ask before changes](asking-before-changes.md).

## When connecting does not work

KT counts a login or a key as connected once a model has answered. Until then it says
what is in the way, what the service answered, and has a button that leads on:

- **KT runs on another computer, in a container or over SSH.** ChatGPT shows a code to enter on its
  page. An account that may not use codes signs in with the browser: it ends on a page that does not
  open, and you paste the address of that page into KT.
- **You are signed in, and the account may not use it.** The plan does not include it, or the
  administrator of the workspace has to allow it. Sign in with another account or workspace.
- **The country, or a web page in place of an answer.** Your browser goes through a proxy and KT does
  not. KT uses the proxy of the system settings; on a server set `HTTPS_PROXY`.
- **The model is not yours.** Choose from the models of your account. You stay signed in.
- **A right key, and no credit.** What an API key uses is paid by itself; ChatGPT Plus or Claude Pro
  does not cover it.
- **An address of your own.** KT adds a missing `/v1` and corrects `http` and `https`. In a container,
  `127.0.0.1` is the container: write `host.docker.internal` for the computer around it.

## When the model does not answer

- **No model set.** Choose a default model, or start with `--llm`.
- **The provider says no.** The message in the chat says to what, what helps, and the provider's own
  words, with a button that leads there: a key, a sign-in or an address in Settings, the page of the
  account when the credit is used up, another model, or `/compact` when the conversation is too long.
  Your message is kept. After the repair, **Continue** goes on with it (write anything in a terminal);
  the creature uses the new key or address at once.
- **Another service says no.** A web search, an MCP server, a picture tool or the model that
  summarizes has its own keys and limits. The line of the call says what is wrong; open it for
  what helps, with a button to the right place in Settings. The creature goes on without it: a line in the chat names
  an MCP server that could not be used, or a picture that the provider refused to it or to a sub-agent.
  A tool without its key does not stop a start, with `kt run --task` neither: KT names it and goes on.
- **The service is down, overloaded or out of reach.** The creature waits and goes on by itself:
  after 30 seconds, then 1, 2, 5 and every 10 minutes, up to 20 times. A line at the end of the
  chat says when it asks again, with **Try now**, **Change model** and **Stop trying** (`alt+t`,
  `/model` and `alt+x` in ktui). A message of yours goes at once, and so does the question to
  another model. A sub-agent waits in the same way. When it has given up,
  **Continue** goes on from there. Whether it waits, how often and how soon is set per provider
  under **When a service does not answer** in Settings → **Providers**, or with
  `kt config provider outage`; for one creature in
  [its config](../reference/configuration.md#while-a-service-does-not-answer). `kt run --task` and input from a
  pipe end with the error at once, unless one of these settings is set.
- **The service says nothing.** After 20 seconds without a word the chat says that the service has
  the request and has not begun to answer, with the time and **Stop** beside it. When the service
  shows that it works, or that the model thinks, it says that instead. This is no fault: a model on
  your own computer reads a long prompt for minutes, and long thinking is normal. Nothing is cut off or
  asked again. When the service fails and is asked again within the same request, by KT or by a program
  such as Claude Code, the chat says so at once, with the number of the try. The row of a sub-agent says the same of its request.
- **No credit or quota left.** Nothing is tried again, unless the provider says that it returns within 6
  hours. When it names a later time, such as that of a weekly limit, the error says so.
- **Not sure what is wrong.** `kt doctor` checks the credentials, `kt doctor --ping` makes one real
  request, which the provider charges.

## See also

- [Configuration](configuration.md): browse a provider's models, GPT-6 through Codex.
- [Cost](cost.md): what a session spends, and how to spend less.
- [Configuration reference](../reference/configuration.md): every field of providers and models.
