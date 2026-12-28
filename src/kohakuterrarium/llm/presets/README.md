# llm/presets/

The models KT ships and what a saved model name means.

A service that lists its models is asked for them (`../discovery.py`), and `drafts.py` makes a preset
of what it says. A preset is written here only when it says something such a list does not: that KT
recommends the model, how it thinks, its cache, speed or smaller working context.

| File | What |
| --- | --- |
| `shipped/build.py` | `shipped()` and `routed()`: how one model is written |
| `shipped/subscriptions.py`, `direct.py`, `router.py` | the models of a plan, of a maker's own API, of OpenRouter |
| `shipped/retired.py` | names of models that are gone, by successor |
| `shipped/shelf.py` | all of them by provider, `recommended()` |
| `groups.py` | the option groups (thinking, speed, mode, cache), each once |
| `aliases.py` | short names and names with a route (`-or`, `-api`, `-direct`) |
| `catalog.py` | the shipped presets with those of installed packages; which ones a list shows first |
| `names.py` | `renewed()`: a saved selector with the name its model has now |
| `usable.py` | `usable_models()`: what can be named now, with its options; `model_refusal()`: what is wrong with another name, and what comes closest |
| `store.py`, `changes.py` | the user's presets in `llm_profiles.yaml` |
| `prices.py` | what tokens cost, with the page beside each maker |
| `own_prices.py` | `known_price()`: the price that the user gave a preset, else that of `prices.py` |

## Three states

- **Offered.** The order within a provider is the order of recommendation: its first model is the
  default of the provider, the first five are shown at once (`FRONT`), the others behind "more".
- **Kept** (`instead=` in the shelf, key `successor` in the preset). The service still has the model.
  A config that names it runs exactly this model; lists show it last with the newer one beside it.
- **Retired** (`shipped/retired.py`). The service no longer has the model. The name runs its successor,
  with a warning in the log. A level the successor lacks becomes the nearest one it has.

A name is never taken away: when a model leaves a shelf, its name goes to `_GONE`.
Successors and aliases point at offered models, except short names of a family that has none.

## Where a fresh start leads

| Way in | First model | Why |
| --- | --- | --- |
| ChatGPT sign-in | `gpt-6.2-sol` | OpenAI's model for everyday work; a Free or Go plan has only `gpt-6-luna`, which `first_model()` takes when the account lists no other |
| OpenRouter | `deepseek-v4.1-flash-1214` | $0.02 / $0.10, takes pictures, and the best coding result of the cheap models listed there |
| Anthropic | `claude-sonnet-5.6` | half the price of Opus 5.6; Anthropic's page says Opus 5.6 for who is unsure |
| OpenAI API | `gpt-6.2-sol` | as with the sign-in |
| Gemini | `gemini-helium` | works on the free tier; Carbon and Neon need a paid one |
| Kimi Code | `kimi-for-coding` | the one model on every plan |
| GLM Coding Plan | `glm-5.4` | the flagship, on every plan |
| own server, OpenCode Go | none | one model is taken, of several the user chooses |

## Sources

All pages were read on 2026-12-25. "Not confirmed" means that no public page could be read for it.

| Group | Pages | What was taken |
| --- | --- | --- |
| ChatGPT sign-in | learn.chatgpt.com/docs/models | the offered four; GPT-5.6 is off since 2026-12-23, GPT-5.4 and 5.5 before that; `max` for all, no `ultra`. GPT-5.6 Luna is not named there and counts as gone. The client's own 272K and 500K are not imposed: the window is 872K input and 128K output |
| OpenAI API | developers.openai.com/api/docs/models and the page of each model, .../deprecations, .../guides/reasoning | 1,050,000 context, 128,000 output; levels; `pro` on GPT-5.6 and GPT-6 but not on 6.3 Astra. `gpt-5.4-nano` ends on 2027-04-01. GPT-5.5 keeps 272,000 as its working context, above which input costs twice |
| Anthropic | platform.claude.com/docs/en/models/overview, .../about-claude/model-deprecations, .../build-with-claude/effort, .../prompt-caching | 1M context, 128,000 output, default efforts, cache of 5 minutes or 1 hour. Opus 4.6 and Sonnet 4.6 names go to 5.6 |
| Gemini | aistudio.google.com/docs/models, .../deprecations, .../thinking, .../choosing-a-model, .../pricing | levels of each model; Argon is answered by Carbon since 2026-12-15; 3.7 and older Flash models end |
| Grok subscription | docs.grok.com/developers/models | windows. Which models a subscription has: not confirmed |
| Kimi Code | www.kimi.com/code/docs/en/kimi-code/models.html, platform.kimi.ai/docs/api/messages.md | `output_config.effort` low, high, max; thinking cannot be switched off; 1M only on higher plans, so the working context is 262,144 |
| GLM Coding Plan | docs.z.ai (model guides, devpack) | GLM-5.4, 5.3, 5.3-Flash. Whether its Anthropic endpoint takes an effort: not confirmed, so there is no group |
| MiMo | OpenRouter's list | limits. The page of MiMo could not be read: not confirmed |
| DeepSeek | api-docs.deepseek.com/quick_start/pricing, .../guides/thinking_mode | `deepseek-flash` (takes pictures) and `deepseek-v4-pro`; low, high, max |
| Qwen | www.alibabacloud.com/help/en/model-studio: models, deep-thinking, model-pricing, context-cache | low, high, xhigh of Qwen4 Max |
| MiniMax | platform.minimax.io/docs: guides/text-models-matrix, guides/pricing-paygo | M4 and M3.1 Flash: low to max, starts at max |
| OpenRouter | openrouter.ai/api/v1/models | id, context, output, levels, default level and whether thinking can be switched off, for every model there |
| Mistral, Meta, xAI by the token | docs.mistral.ai/models, dev.meta.ai/products/meta-model-api, docs.grok.com/developers/models | which model is current; offered through OpenRouter |

To renew the shelves: read these pages, move what is gone to `retired.py`, change the date here and in
`prices.py`, and run `tests/unit/llm/presets/`.
