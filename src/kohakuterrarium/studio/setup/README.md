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
| `installs.py` | what KT installs for the user: it goes on without a screen and after a restart, until it is connected |
| `offers.py` | the packages KT recommends: which are missing here, installing one, putting it away for an account |
| `state.py` | `setup.json`: what setup remembers |
| `detect/` | what is on this computer |
| `connect/` | one attempt, which goes on when its page is gone and is told again from its beginning (`kept`): find the place that answers (`locate`), reach, ask, save; `ways` says what leads on from a failure for the way the user came; `look` checks a saved provider without asking a model |
| `programs.py` | programs with their own login, through a package |
| `kept.py` | the same programs where KT installs them itself, in its app on a phone |
| `sign_in_window.py` | the terminal in which such a program itself asks for its login; what is typed there is neither read nor kept |
| `as_creature.py` | Claude Code, Codex and Antigravity as creatures of a team: their state, and what a creature of one is started with |
| `problems.py` | a failure as title, cause and actions |
| `llm/profiles/companies.py` | the companies by name, their sites and key pages, known key shapes; `company_names.json` has what they are called in Chinese |
| `memory.py` | a local model that fits this computer |
| `texts/` | every sentence in English, Traditional and Simplified Chinese, Japanese, Korean and German |
| `tutorial/` | the practice folder, its two creatures and the five lessons |

## What holds

- Detection opens no login file, reads no variable value and sends nothing
  outside this computer. It asks local model servers for their list, and a
  program with a status command whether it is signed in.
- The login of another application is read when the user chooses it
  (`llm/profiles/login_consent.py`).
- A model counts as connected after it has answered one short request, a creature of its own
  (`agy`) after it has answered one question. The request is announced before it is sent and is
  not repeated. An allowance that is used up for now is saved and told as such.
- A key goes to the company it is for and to no other address. A company with a site for each
  region is asked at each of them until one takes the key, and that one is saved.
- The model of new sessions is set with the first provider; later ones leave it (`stays`).
- The check runs with the configuration that would be saved, held only in
  memory. Key, provider, preset and default are stored together after the
  answer; a failed or cancelled attempt leaves every file as it was. A sign-in
  the user completed is kept: the next request goes on with it (`signed_in`), and
  `setup.json` remembers in `unanswered` that no model has answered with it yet. The key of
  an OpenRouter sign-in waits in memory only.
- A problem says what happened in one sentence, `said` is what the service wrote, and each
  action carries in `set` the fields of the request that comes next.
- An installation and an attempt belong to KT. A screen shows them, asks for them and stops them;
  closing it stops nothing. `setup.json` keeps what was asked for (`asked`) and which attempt ran
  (`trying`): installations go on when KT starts again, an attempt is told as broken off.
- Nothing a program lacks is a failure while a step is left to do: a missing sign-in is a problem
  with `step`.
- The first steps stand in place of the lab until a model is connected or setup was put off
  (`needed`, `fresh`). How to begin is an offer (`beginning`), gone for good once it was closed or
  there was any conversation besides the lessons.
- No key or token is in an event, a problem, a log line or `setup.json`.
- A key in the environment works without setup, but setup still offers itself
  until something was chosen. A saved session means setup never opens by itself.
- Who may set up is decided by the API layer, not here.

## The tutorial

`Tutorial(service)` leads one practice session. A screen draws `view()`; for the
button of a lesson it calls `act()`, sends the returned message as the user would,
or shows what is named in `open`. Whether a lesson happened is read from the
session: its messages and who spoke in the channel. `setup.json` keeps only the
lesson and what is done, so closing any screen loses nothing.

Without a model the two creatures use the selector `demo/demo-<language>`
(`llm/demo/`). It plays a script for the last message, or for all that arrived together with
it; everything around it is real. It is in no model list, cannot be the default, and its answer does not count
as the first answer.

## Events of an attempt

`notice`, `check`, `sign_in`, `note`, and one of `models`, `problem`, `done` at
the end. `models` means: ask the user which one, then send the request again
with `model`.
