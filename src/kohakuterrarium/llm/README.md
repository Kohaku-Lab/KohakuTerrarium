# llm/

LLM provider abstraction layer. Defines the `LLMProvider` protocol and
concrete implementations for OpenAI-compatible APIs, native Anthropic
(Messages API), Codex OAuth (ChatGPT subscription), and LiteLLM. All
providers support streaming chat, non-streaming completion, multimodal
messages, and native function calling via `ToolSchema`. The message module
provides typed message structures compatible with the OpenAI API format.

## Files

Top-level files are the provider contracts; every family lives in its own
package, with the family prefix dropped from file names.

| Path                     | Description                                                                                                               |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`            | Lazy facade: provider classes, message types, tool schema utilities                                                       |
| `base.py`                | `LLMProvider` protocol, `BaseLLMProvider` ABC, `LLMConfig`, `ChatChunk`, `ChatResponse`, `ToolSchema`, `NativeToolCall`   |
| `message.py`             | Typed message classes (`SystemMessage`, `UserMessage`, `AssistantMessage`, `ToolMessage`) with multimodal content support |
| `cost.py`                | What tokens cost: one shape for a call, a turn, a sub-agent and a session, with the part a subscription pays and the tokens without a known price |
| `cache_lifetime.py`      | How long each provider keeps the beginning of a request in its cache, by the setting KT sends: one table |
| `plan_windows.py`        | The limits of a subscription as windows, and what the last answers of a provider told of them, kept in the KT folder; for packages too |
| `litellm_provider.py`    | LiteLLM provider (optional dep)                                                                                           |
| `discovery/discovery.py`, `discovery/words.py` | The model list of a provider (`discover_models`), and why it was not read, in the six languages |
| `deferred_provider.py`   | Placeholder provider for the "no model configured yet" state                                                              |
| `openai/`                | `provider.py` (`OpenAIProvider`: OpenAI/OpenRouter/compatible), `manners` (what a service refuses), `reshape`, `thinking`, `helpers`, `sanitize`, `tool_calls`, `ws` (Responses WebSocket driver); see [openai/README.md](openai/README.md) |
| `anthropic/`             | `provider.py` (native Messages API, official SDK), `format`, `pairing`, `cache`, `images` (outgoing image dimension limits) |
| `sign_in/`               | Browser sign-ins of any service: the local address it returns to, the code in an address that the person brings back, the result page and its words; loaded on first use |
| `codex/`                 | Codex (ChatGPT subscription) provider: OAuth, Responses format, rate limits, image limits, web search; see `codex/README.md` |
| `grok/`                  | Grok subscription provider: `provider`, `auth`, `catalog` (the rows of xAI's model lists), and the xAI `image_gen`, `video`, `media` clients                         |
| `responses/`             | Responses-API transport shared by the OpenAI and Codex providers: `ws` (persistent WebSocket, `previous_response_id` continuation), `ws_options`, `ws_recovery`, `reasoning`, `tools`, `models` (what a GPT model takes, by its version) |
| `stream/`                | `segments` (ordered reasoning/text/tool-call segments), `tool_progress`, `signs` (what a service shows before its first word), `replay`, `closing`                              |
| `recovery/`              | `errors` (error classes, retry policy, tool-round drop), `context_repair`, `request_budget` (`fit_request`, `RequestCeiling`), `status`, `outage` (which faults pass, how long to wait, turns of those who wait for one service) |
| `pictures/`              | Which model draws and how it is asked: `models` (shipped lists, formats, abilities), `choice` (the setting, own models, resolving), `order` (a request and its answer), `images_api` (OpenAI, OpenRouter, xAI), `gemini` (generateContent), `draw` |
| `voice/` | Speech to text, and the voices of packages: see [`voice/README.md`](voice/README.md) |
| `media/`                 | `preparation` (cached image compression), `reference` (local image references), `artifacts` (session/Studio artifact resolution) |
| `tools/`                 | `build` (`build_tool_schemas`), `schemas` (builtin tool parameter schemas)                                                |
| `presets/`               | `shipped/` (the models KT ships, pure data), `catalog` (with those of packages), `names` (what a saved name means now), `prices` (what tokens of a model cost, from the makers' price pages), `aliases`, `groups`, `packages`, `store`                                         |
| `profiles/`              | `resolve` (profile resolution + management), `types` (`LLMBackend`/`LLMPreset`/`LLMProfile`), `variations`, `efforts` (thinking levels and the nearest one), `backends`, `backend_registry`, `api_keys` (the one way to ask for a key, and the reading of a list of them), `secret_store` (where they lie: the key file or the keychain, and the names and order of several), `compaction/length` (how long a conversation gets that is kept to one length with every model), `outage` (the setting per provider for a silent service), `service_name` (what every sentence calls the service of a model) |
| `keys/`                  | Several keys of one provider: `editing` (add, name, order, remove), `choosing` (which key is asked, and which after a refusal), `states` (which rest, are spent or wrong, for every process of the computer), `using` (`ProviderKeys` of a model and its forks, `ask_with_keys` for tools) |

## Codex image limits

The known Codex OAuth endpoint uses a 50-image request budget. Custom and
API-key Responses endpoints have no assumed image limit. When one rejects a
request with HTTP 400 and an explicit maximum image count, the provider learns
that limit for its current instance and retries once before any output. A new
model instance learns its own limit. WebSocket retries also respect submission
budgets and never replay after output or an uncertain transport failure.

Projection retains the newest permitted user/tool image references and replaces
omitted images with a count and a notice that they were not seen in this request.
This also applies when one message exceeds the limit; the notice requests smaller
batches if the omitted images are needed. Projection runs before artifact reads,
preserves text and tool pairing, and does not edit saved history. A changed image
projection invalidates WebSocket prefix matching and causes a full resend;
unchanged projections retain ordinary continuation and prompt-cache routing.

## One provider per conversation

`BaseLLMProvider.fork()` returns a sibling for an independent conversation:
same model, credentials and SDK client; its own Responses WebSocket session,
per-turn result state (tool calls, usage, reasoning) and host hooks. Sub-agents
that inherit or override the parent model and the compaction fallback run on a
fork, so a sub-agent never breaks the parent's continuation, never forces it
onto HTTP while busy, and never reports recovery to the parent's conversation.
Closing a fork closes its WebSocket session only; the borrowed client stays
with the origin.

## Several keys

A provider made from a profile has `keys`, a `ProviderKeys` that its forks and siblings share.
Before each request `_key_ready` takes the key that comes first now. `keys.using.key_fault` says what a
refusal means for the key: limited, spent or wrong. Then the same request is asked with the next one:

- before any output in `_recover_context`, or in `_chat_chunks` and `_complete` for a provider without it;
- after an answer that broke off, where the turn goes on, in `Tries.again` of `core/recovery/outage.py`.

When every key rests, a request waits as long as it would for a single key, and then the wait for a
silent service begins, until the first key is back. `hide_secret` takes the key out of what a service says.

## Request size and frame ceiling

Codex, OpenAI (Chat Completions and Responses WebSocket) and Anthropic
requests compress inline images toward a whole-request byte target,
`extra_body.request_max_bytes` (default 15 MiB; 28 MB for Anthropic, whose
documented limit is 32 MB; `0` disables it). Every request is measured; saved
history is unchanged.

A request the server or a proxy refuses for its byte size is
`ErrorClass.OVERSIZE`: any HTTP 413 (JSON or an HTML proxy page) and the
wordings `payload too large`, `entity too large`, `content too large`,
`request_too_large`, `message too big`, OpenRouter's
`metadata.error_type: payload_too_large`. Token wording on a 413 keeps it
`OVERFLOW`. Before any output the provider answers it in order, each stage
bounded:

1. Lower the learned `RequestCeiling` to 3/4 of the refused request and refit
   the images under it (at most 3 times, and only while the request carries
   images and each refit came out smaller). The ceiling is shared by the
   provider, its forks and its `with_model` siblings and applies from then on,
   also when `request_max_bytes` is `0`; the target is the tighter of the two.
2. The content-repair ladder below.
3. Overflow recovery: host compaction, then an emergency tool-round drop.

A Responses WebSocket server that closes with 1009 (message too big) refused
the frame unread: the request was not submitted, the turn goes over HTTP, and
the session remembers the refused size as its frame ceiling. Later events over
the ceiling go straight to HTTP without touching the socket, until the
conversation fits again. `extra_body.websocket_max_message_bytes` presets the
ceiling. `extra_body.websocket_fallback_after` (default 3, `0` = never) is the
number of consecutive WS turns abandoned for HTTP after which that
conversation stays on HTTP; a completed WS turn resets the count.

## Content rejection recovery

`ErrorClass.CONTENT` covers rejections of request content that are neither
token overflow nor body size: invalid, unsupported, too small, too large or too
many images, image dimensions, a field over its length limit
(`string_above_max_length`, `string_too_long`), and the matching OpenRouter
`metadata.error_type` values. Codex, OpenAI-compatible and Anthropic
providers answer it, before any output, with a ladder of `ContextRepair`
edits, each tried once per request: strip the newest media-bearing message,
strip all media, drop the newest tool round. Removed content is replaced by a
note carrying the provider's error, so the model learns what happened and can
read the file again smaller. Each applied edit is reported through
`on_context_repair`; `Agent` and `SubAgent` replay it on their conversation,
keeping message identity, so the next turn does not resend the refused
content. WebSocket transport failures and failures after output began never
take this path, since the request may already have run.

## Anthropic image dimensions

The [Anthropic vision limits](https://platform.claude.com/docs/en/build-with-claude/vision)
apply to the complete request, including prior turns and image blocks inside
tool results. Up to 20 images can have dimensions up to 8000 pixels. For larger
batches, each dimension is limited to 2000 pixels. Document blocks also count
toward the stricter threshold for compatibility with partner platforms.

The provider resizes oversized base64 images in outgoing requests while
preserving aspect ratio. Images already within the limit keep their original
encoded bytes. Stored conversation references and source files are unchanged.
Remote URLs and Files API references count toward the threshold but are not
fetched or resized locally. Request preparation runs off the event loop so
image resizing does not block other creatures.

## Dependencies

- `kohakuterrarium.core.registry` (Registry, for building tool schemas)
- `kohakuterrarium.utils.logging`
- Third-party: `httpx`, `openai` (optional), `anthropic` (optional), `litellm` (optional)
