# studio/setup

Setup and tutorial, defined once. Import from the modules, not from the package. The terminal, `kt setup`, the web page and
the phone draw what this package returns; none of them decides anything.

```python
flow = studio.setup
view = await flow.view("zh-TW", here=Path.cwd(), search=True)
async for event in flow.connect(ConnectRequest("key", key=typed), "zh-TW").events():
    ...
```

| Part | Holds |
|---|---|
| `flow.py` | `SetupFlow`, the actions |
| `view.py` | the plain data a screen draws |
| `readiness.py` | whether something answers, whether setup opens by itself |
| `start.py` | first creature and folder, ready-made or own |
| `state.py` | `setup.json`: what setup remembers |
| `detect/` | what is on this computer |
| `connect/` | one attempt: reach, ask, save |
| `programs.py` | programs with their own login, through a package |
| `problems.py` | a failure as title, cause and actions |
| `providers.py` | names, key pages, known key shapes |
| `memory.py` | a local model that fits this computer |
| `texts/` | every sentence in English, Traditional and Simplified Chinese |

## What holds

- Detection opens no login file, reads no variable value and sends nothing
  outside this computer. It asks local model servers for their list, and a
  program with a status command whether it is signed in.
- The login of another application is read after consent. The consent is stored
  once the login has worked (`llm/profiles/login_consent.py`).
- A model counts as connected after it has answered one short request. The
  request is announced before it is sent and is not repeated.
- The check runs with the configuration that would be saved, held only in
  memory. Key, provider, preset and default are stored together after the
  answer; a failed or cancelled attempt leaves every file as it was. A sign-in
  the user completed is kept.
- No key or token is in an event, a problem, a log line or `setup.json`.
- A key in the environment works without setup, but setup still offers itself
  until something was chosen. A saved session means setup never opens by itself.
- Who may set up is decided by the API layer, not here.

## Events of an attempt

`notice`, `check`, `sign_in`, `note`, and one of `models`, `problem`, `done` at
the end. `models` means: ask the user which one, then send the request again
with `model`.
