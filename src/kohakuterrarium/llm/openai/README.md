# llm/openai/

The client for Chat Completions, of OpenAI and of everybody who calls their API
"OpenAI-compatible".

| File | What it holds |
|---|---|
| `provider.py` | `OpenAIProvider`: requests, streams, retry and recovery |
| `manners.py` | `Manners`: what one model at one address refuses, learnt from its refusals |
| `reshape.py` | Other shapes of the same conversation, for services that refuse the usual one |
| `thinking.py` | Thinking within the content: Mistral's parts, `<think>` tags |
| `text_calls.py` | Tools, calls and results as text, for a model whose server takes no tools |
| `tool_calls.py` | Puts the pieces of tool calls together |
| `outcome.py` | How an answer ended, and whether it may be used |
| `helpers.py`, `sanitize.py` | Reasoning fields, usage, message fields, request logging |
| `ws.py` | The Responses WebSocket of OpenAI |

## What services do differently

A request goes out in the usual shape. When a service refuses it for its shape, `Manners`
learns that from the words of the refusal, the request goes out again at once, and every
later request of this process to that model has the shape from the start. Credentials,
limits and overflow are never learnt from.

| Service | What it does | What KT does |
|---|---|---|
| DeepSeek | Refuses an answer without its `reasoning_content` | Sends it back; an answer of another model gets a blank |
| | Refuses `max_tokens` above `[1, N]` | Asks for N |
| | Cached tokens as `prompt_cache_hit_tokens`; takes no pictures | Counts them; the conversation goes on with a note |
| Kimi | Takes no temperature but its own | Leaves it out |
| | Usage inside `choices[0]`, `cached_tokens` beside it | Reads both |
| Qwen | A system message only at the beginning | Later ones become messages of the user |
| | Some models only stream; usage comes in a last piece without choices | Collects a stream |
| GLM | Address ends in `/api/paas/v4`; arguments may be an object | Completes the address; writes the object as text |
| | Ends with `sensitive`, `model_context_window_exceeded`, `network_error` | Declined, compaction, another try |
| Mistral | Refuses every unknown field (422 with a list) | Leaves out `stream_options`, the reasoning fields and what else it names |
| | Thinking and text as parts of the content | Reads them, and sends the parts back there |
| | Ids of calls have nine letters or digits; no user after a tool | Short ids; a line of the assistant between |
| SiliconFlow | Errors as `{code, message}` or plain text | Reads both |
| vLLM | Thinking as `reasoning`; `max_model_len` in the list | Reads both |
| | Refuses `max_tokens` that does not fit beside the prompt | Leaves it out |
| | Templates want user and assistant in turns, or no system message | Joins neighbours; puts the system text into the first message |
| | No tools without `--enable-auto-tool-choice` | Puts them into the text; says so |
| llama.cpp | 503 "Loading model" while it starts | Waits, and shows it |
| | Templates that take one call at a time; no tools without `--jinja` | One call per answer; puts the tools into the text and says so |
| | The real context only in `/props` | Asks for it before each turn (`llm/served.py`) |
| Ollama | Thinking as `reasoning`; cuts old messages without a word | Reads it; asks `/api/ps` for the real context before each turn, so that nothing is cut |
| LM Studio | Every call with index 0; errors as a mere text | Tells whole calls apart; reads it |
| | Unknown paths answered with 200 | Setup says that nobody answers there |
| Any | Thinking between `<think>` tags in the text | Shown as thinking, never sent back |
| Any | No usage at all | Compaction goes by an estimate |
| Any | Its own words for a full context, with its size | Compacts, and from then on earlier |
| Any | `x-ratelimit-reset-*` instead of `retry-after` | Waits that long |

`tests/helpers/models/model_manners.py` holds these services as stand-ins, and
`tests/integration/models/test_their_manners.py` runs a creature through each.
