# llm/codex

Codex provider for ChatGPT-subscription accounts. The prefix `codex_` is
dropped from file names because the folder carries it.

```
codex/
├── provider.py        CodexOAuthProvider (BaseLLMProvider + CodexWSMixin)
├── ws.py              CodexWSMixin: WebSocket turn transport for the provider
├── stream.py          Responses event processing and WebSocket turn streaming
├── format.py          Responses-API message shapes, tool-call pairing fixes
├── auth.py            keeps and renews the login: token cache, worker lookup
├── sign_in/           gets a login: flow (which way), browser, code, exchange
├── cli_login.py       the Codex CLI's login file: renewed logins go back into it
├── claims.py          account id and end of a token, read from the token
├── rate_limits.py     rate-limit / credit / usage snapshots and cache
├── web_search.py      subscription-backed web search backend
├── presets.py         model presets (pure data)
└── image/
    ├── budget.py      outbound image limits, image-count rejection recognition
    └── client.py      standalone Images endpoints (generate / edit) with the Codex login
```

Shared Responses-API transport (`responses_ws.py`, `responses_reasoning.py`,
`responses_tools.py`) stays in `llm/` because the OpenAI provider uses it too.

Tests mirror the tree under `tests/unit/llm/codex/`.
