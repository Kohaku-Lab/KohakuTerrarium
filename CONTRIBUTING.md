# Contributing to KohakuTerrarium

Thanks for your interest in the project. This document is short on purpose; please read it end-to-end before opening an issue or PR. Following the rules below is what keeps everyone's time well-spent.

**English only.** All issues, PRs, commit messages, and code comments in this repository must be in English. PRs in other languages will be asked to translate before review. Discussion in other languages belongs in the community channels below.

The only exception: **multi-locale documentation files** (e.g. `README.zh.md`, `docs/zh-TW/`, `docs/zh-CN/`, other translated `*.md` under `docs/`). Translations and locale-specific doc content are welcome and expected to be in their target language. Everything else (code, comments, commits, PR titles/descriptions, issue text) stays English.

## Community

Open a thread before you write code. The fastest channels:

- **QQ group**: 1097666427
- **Discord**: https://discord.gg/xWYrkyvJ2s
- **GitHub Issues**: https://github.com/KohakuBlueleaf/KohakuTerrarium/issues

Issue templates live in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/).

---

## Before You Open a PR

We enforce this strictly. The point is not gatekeeping; it is to make sure no one (you included) wastes time on work that conflicts with the team's in-flight direction. PRs closed under this policy can be **reopened immediately** once the discussion-and-alignment step is done; we are happy to do that.

### Feature PRs require prior approval

A "feature PR" is anything that adds new functionality, changes a public API, alters core architecture, introduces a new module/tool/sub-agent shape, or changes user-visible behavior in a non-trivial way.

Before opening a feature PR, you need a **pre-existing public discussion trail** and an explicit maintainer go-ahead.

Accepted paths:

1. An open **GitHub issue** created before the PR, with a maintainer comment giving approval (or an `approved` label).
2. A **discussion in QQ or Discord** with a maintainer who has clearly approved the work.

If the approval happened outside GitHub, the PR description must still link back to the public context as clearly as possible (for example: issue link, message permalink, quoted maintainer approval, date, and maintainer name/handle).

**Submitting an issue and a PR at the same time does not count.**
The issue/discussion must exist first, the proposal must be discussed, and approval must land before the PR is opened. Opening the PR before that approval lands will get the PR closed.

### Feature PR checklist requirement

If your PR is a feature / behavior / API / architecture change, your PR description must explicitly state all of the following:

- the issue or discussion link
- when that issue/discussion was opened
- who approved it
- whether the PR matches the approved scope

If any of that is missing, reviewers will treat the PR as not yet ready for review.

PRs that arrive without traceable approval will be closed with a short pointer to this document. This is firm but not personal: open the issue, get aligned, and reopen. We will help you do that.

### Bug fixes and minor enhancements are looser

These can go straight to PR:

- Bug fixes (clear bug, clear fix, no architectural change)
- UI/UX adjustments that do not change behavior or layout meaningfully
- Documentation fixes, typo fixes, dead-link fixes
- Test additions for existing behavior
- Small refactors confined to a single module that do not change public APIs

We still **strongly recommend** opening an issue or pinging the community channels first, even for these. Reasons:

- Your fix may collide with in-progress work the team has not pushed yet.
- The bug may already be fixed on a private branch.
- The "obvious" fix may conflict with a planned redesign of the same area.

A two-line message in Discord before you start saves hours of rework.

### What "approval" looks like

A maintainer comment like "go ahead", "approved", "please open a PR for this", a thumbs-up reaction on a concrete proposal, or an `approved` label. If you are unsure whether you have approval, you do not. Ask explicitly.

### What to include in the PR description

Use the PR template. Do not delete the checklist sections just because they are inconvenient.

At minimum, every PR description should include:

- a short summary of the change
- the PR type (bug fix / docs / tests / refactor / feature / breaking change)
- exact validation steps or commands you ran
- linked issue(s) / discussion(s)
- any skipped checks with a concrete reason

For feature PRs, the issue/discussion link is not optional.

---

## CI Must Be Green on Your Fork

We do not review PRs with red CI. Before opening a PR:

1. **Enable GitHub Actions on your fork** (Settings → Actions → Allow all actions). Forks have Actions disabled by default.
2. Push your branch to your fork. This starts nothing by itself: CI runs on pushes to `main` and on pull requests to `main`, not on pushes to other branches.
3. Start CI on the fork in one of two ways:
   - **By hand:** on your fork, Actions → CI → Run workflow, and choose your branch; or `gh workflow run ci.yml --repo <you>/KohakuTerrarium --ref <your-branch>`. This runs every job, all macOS versions included. Start it again after each push.
   - **With a pull request inside your fork:** from your branch to your fork's own `main`. GitHub proposes this repository as the base, so change the base repository to your fork. Each new push runs CI again. Close it when you are done.
4. Wait for CI to finish on the fork. Open the PR here only after it is green.

The CI matrix that must pass is defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml):

- **Guards**: `ruff check`, `black --check`, `pytest tests/unit/test_file_sizes.py`, `pytest tests/unit/test_dep_graph_lint.py` and [`python scripts/check_calls.py`](scripts/check_calls.py) (Python 3.13). The last one needs Node.js and about a minute: it finds calls with wrong arguments, and names and attributes that KT does not have, which is what two branches break together without a conflict. Where the code is right and only its types say less, make the types say it; what is left is in `scripts/check_calls_allowlist.json` with a reason
- **Tests**: `tests/unit/` and `tests/integration/`, shared by several jobs of each system and Python version. Each runs one part of the test files (`2-of-5`), which [`scripts/ci_parts.py`](scripts/ci_parts.py) chooses by their size. Pull requests and pushes to `main` test Linux, Windows and macOS on Python 3.13. The two nightly runs and runs started by hand cover 3.12, 3.13 and 3.14, and Linux on ARM with 3.13, where they also build and install the package `kt` and go through a session with it; a change of the packages in `pyproject.toml` or of how CI works adds the other versions on Linux and Windows ([`scripts/ci_matrix.py`](scripts/ci_matrix.py)). Python 3.10 / 3.11 still install via `requires-python = ">=3.10"` but are supported best-effort; CI does not validate them.
- **End to end**: `tests/e2e/` in three Linux jobs (Python 3.13), two for one machine (with the built frontend, Chromium and WebKit, `KT_TEST_REQUIRE_BROWSER=1`) and one for several machines (`tests/e2e/machines/`).
- **Browser**: `pytest tests/unit/browser/ tests/integration/screen/test_browser.py` with Chromium installed (Linux, Python 3.13)
- **Frontend**: `npm ci`, `npm run format:check`, `npm run test:desktop-dev`, a selection of the vitest suites (desktop, extensions, history and branches, tool and plugin settings) and `npm run build` in `src/kohakuterrarium-frontend/`, plus a check that the build output landed in `src/kohakuterrarium/web_dist/`. The other vitest suites do not run in CI (`npm test` runs them all)
- **Desktop shell**: `cargo fmt --check`, `cargo clippy` and `cargo test` in `packaging/desktop/src-tauri/` on Windows and Linux (x64 and arm64). A pull request adds macOS only when it changes `packaging/desktop/`, `packaging/icons/`, `ci.yml` or `scripts/ci_matrix.py`; every other run includes it
- **VS Code extension**: format check, tests, build and package check in `extensions/vscode/`
- **Website**: the tests in `art/creatures/`, then `npm install` and `npm test` in `site/`: the whole site is built with the docs, every link is followed, no page of the docs may be missing in its sidebar, and the code on the front page runs against this KohakuTerrarium with a scripted model (Linux, Python 3.13). A pull request runs it only when it changes something the site is built from (`SITE_PATHS` in `scripts/ci_matrix.py`)
- **Docs, website and drawings alone**: a commit that changes nothing outside `docs/`, `site/` and `art/` runs the guards, the website job and one Linux job with the tests that read those folders, which [`scripts/ci_parts.py`](scripts/ci_parts.py) finds by what they name. When a newer commit of `main` is there by then, its run reads the same files and this one runs nothing
- **Wheel build**: builds the wheel, installs it into a clean venv, runs `kt --help`, `kt app --help`, `kt-cli --help`, `kt-tui --help` and `kt shims status`

Linux on ARM runs the unit and integration tests every night in [`linux-arm.yml`](.github/workflows/linux-arm.yml), apart from the matrix of a pull request.

The files of a part, to run them on your computer: `python scripts/ci_parts.py 2-of-5 tests/unit tests/integration --without tests/unit/test_file_sizes.py tests/unit/test_dep_graph_lint.py --to part.txt`, then `pytest @part.txt`.

A new push to a pull request cancels the run of the previous one. A macOS job can end as cancelled because GitHub had no runner for it; [`rerun-lost-jobs.yml`](.github/workflows/rerun-lost-jobs.yml) re-runs such jobs, up to three times, when nothing else in the run failed.

The test suite has three tiers; see [`tests/README.md`](tests/README.md) for what each tier is and how to write them.

Local pre-flight (run all of these before pushing):

```bash
# Python
ruff check src/ tests/
black --check src/ tests/
pytest tests/unit/ -q --ignore=tests/unit/test_file_sizes.py
pytest tests/unit/test_file_sizes.py -q
pytest tests/integration/ -q
# The e2e files of what you changed; the whole tier before shipping
# multi-node / Studio / serving changes (see tests/README.md).
pytest tests/e2e/ -q

# Frontend
cd src/kohakuterrarium-frontend
npm ci
npm run format:check
npm run build
```

If you cannot run a piece locally (e.g. no Windows machine for the matrix), that is what your fork's CI is for. Push, start it as described above, and watch it.

---

## Setup

```bash
git clone --recurse-submodules https://github.com/KohakuBlueleaf/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"

# Frontend (optional; only if you'll touch the web UI)
cd src/kohakuterrarium-frontend
npm install
```

Submodules are needed for some tests; if you forgot `--recurse-submodules`, run `git submodule update --init --recursive` after cloning.

---

## Code Conventions

The full conventions live in **[CLAUDE.md](CLAUDE.md)**. Read it before submitting code. The non-negotiables:

### Python

- **Python 3.10+ minimum.** Use modern type hints: `list`, `dict`, `tuple`, `X | None`. Never `List`, `Dict`, `Tuple`, `Optional`, `Union` from `typing`.
- **Import grouping** (in this order, blank line between groups):
  1. Built-in modules
  2. Third-party packages
  3. `kohakuterrarium.*` modules
- **Within each group**: `import` statements before `from` imports, shorter dotted paths first, then alphabetical.
- **No imports inside functions.** The only exceptions are optional dependencies and lazy imports specifically used to avoid long startup time. Circular-import workarounds are not an excuse; restructure instead.
- **No naive `print()` in library code.** Use the structured logger (built on `stdlib logging`, not loguru). Format `[HH:MM:SS] [module.name] [LEVEL] message`. Avoid reserved `LogRecord` attribute names in `extra=` kwargs (`name`, `msg`, `args`, `levelname`, `module`, `lineno`, etc.; full list in CLAUDE.md).
- **At most 500 statements per file** (imports and docstrings not counted). Above that needs one large coherent unit as its reason; above 1000 `tests/unit/test_file_sizes.py` fails. Split modules before they grow.
- **Full asyncio.** Mark sync modules as "requires blocking" or "can be `to_thread`".
- **Prefer `match-case`** over deeply nested `if-elif-else`.
- **Never use `sys.path` hacks** in examples or tests. Always import from the installed package.

### Frontend

The Vue 3 frontend lives in [`src/kohakuterrarium-frontend/`](src/kohakuterrarium-frontend/). It is JavaScript only, **no TypeScript**. Run `npm run format:check` and `npm run build` before pushing. Its [README](src/kohakuterrarium-frontend/README.md) says where a new file goes.

### Architecture rules

These are the rules that get most-violated by drive-by PRs. Read CLAUDE.md "Core Architecture Concepts" in full before touching anything in `core/`, `terrarium/`, or `modules/subagent/`.

- **Creature**: a self-contained agent. Has its own LLM, tools, sub-agents, memory, I/O. Does **not** know it is in a terrarium.
- **Terrarium**: pure wiring. **No LLM, no intelligence, no decisions.** Loads creatures, creates channels, manages lifecycle. Graphs are connected components: connect merges, disconnect/remove may split. That bookkeeping is load-bearing; never remove it.
- **Privileged node**: every creature has the `group_*` tools and acts with them on the creatures it spawned; a privileged one acts on the whole graph. A creature the user adds is privileged, one spawned by a creature is not. `root:` in a recipe makes a privileged node, nothing more.
- **Channels are broadcast-only**: every listener receives every send. No queue kind exists at the graph layer.
- **Sub-agents inside a creature** are vertical (private internal delegation). **Creatures connected by a terrarium** are horizontal (peer, opaque). Never mix the two compositions.
- **Controller is an orchestrator.** Its outputs should be short: tool calls, sub-agent dispatches, status updates.
- **Tool execution is async, non-blocking, parallel.** A tool starts the moment its call is complete in the stream; the model writes on meanwhile. Never collect calls until the model has finished.

### Post-implementation checklist

For anything larger than a one-file change, run the **audit loop** from CLAUDE.md until it converges: implement → extend the journey that uses it → run the affected tests + lint → audit the diff (clear / integrity / behavior bugs) → if a bug slipped past the tests, fix the test first, then the bug → loop. "Tests pass" is not the same as "done".

Before opening the PR:

1. Re-read your diff against CLAUDE.md rules. Especially in-function imports, `print()` calls, and the import order.
2. Run `black src/ tests/` and `ruff check src/ tests/`.
3. Add tests in the right tier. Extend the `tests/e2e/` journey or the `tests/integration/` workflow that uses what you changed; add a `tests/unit/` test only for cases they cannot reach, and name the fault it catches. See [`tests/README.md`](tests/README.md) for the tier conventions. Test suites can use simpler output than library code.
4. Split commits along logical boundaries: one concept per commit, working on each commit.
5. Fill out the PR template completely.
6. If this is a feature PR, verify that the linked issue/discussion existed before the PR and that the approval is explicit.
7. If you skipped any local check, explain that in the PR body instead of leaving reviewers guessing.

---

## Project Structure

| Folder | What is in it |
| --- | --- |
| [`src/kohakuterrarium/`](src/kohakuterrarium/README.md) | the Python package; its README says what each package is for, and each has a README of its own |
| [`src/kohakuterrarium-frontend/`](src/kohakuterrarium-frontend/README.md) | the web page (Vue 3) |
| `packaging/`, `extensions/` | desktop app and installers; VS Code extension |
| `examples/` | agents, terrariums, plugins and Python code to copy from |
| `docs/` | documentation in English, Traditional and Simplified Chinese |
| [`tests/`](tests/README.md) | the three test tiers |

---

## Adding Things

We removed the inline code snippets from this document on purpose; they drift from reality every release. Use the existing implementations as the source of truth:

- **A built-in tool**: read [`src/kohakuterrarium/builtins/tools/README.md`](src/kohakuterrarium/builtins/tools/README.md) and copy the pattern from a small existing tool such as `src/kohakuterrarium/builtins/tools/files/glob.py` or `src/kohakuterrarium/builtins/tools/files/grep.py`. Add the matching skill doc under [`src/kohakuterrarium/builtin_skills/tools/`](src/kohakuterrarium/builtin_skills/tools/).
- **A built-in sub-agent**: read [`src/kohakuterrarium/builtins/subagents/README.md`](src/kohakuterrarium/builtins/subagents/README.md) and use an existing config such as `explore.py` or `summarize.py` as the template. Add the matching skill doc under [`src/kohakuterrarium/builtin_skills/subagents/`](src/kohakuterrarium/builtin_skills/subagents/).
- **An LLM preset**: see `src/kohakuterrarium/llm/presets/README.md`, or use `kt config llm add` to register a user preset.
- **An example agent or terrarium**: copy an existing folder under `examples/agent-apps/` or `examples/terrariums/` and adapt the config + system prompt.
- **A package (shareable creature/terrarium bundle)**: see the package system documented under `kt install --help` and `kt info`.

Any of these still counts as a feature contribution and falls under the **Feature PRs require prior approval** rule above. Open the issue first.

---

## Before a Release (Maintainers)

1. `python scripts/http_routes.py` writes the tables of all server routes, `docs/*/reference/http-routes.md`, from the server's own schema. Commit what changed. Nothing else keeps these pages current, and no check asks contributors for it.
2. `python scripts/bump_version.py <version>` stamps the version.
3. Go through [`packaging/desktop/MANUAL-CHECKS.md`](packaging/desktop/MANUAL-CHECKS.md) on a nightly installer.

---

## Reporting Issues

Use the templates in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/). Include:

- Python version, OS, install method (`uv pip install -e .` vs wheel vs other)
- For agent-behavior issues: the exact creature/terrarium config and a minimal reproducible scenario
- Relevant logs (the structured logger output, not just stdout)
- For frontend issues: browser, console errors, and what the API/WS traffic looked like

Search existing issues first; the duplicate rate is high.

---

## License

This project is licensed under the **[KohakuTerrarium License 1.0](LICENSE)**, based on Apache-2.0 with two extra requirements:

- Derivative works must include `Kohaku` or `Terrarium` in their name.
- Derivative works must provide visible attribution with a link to this project.

By contributing, you agree that your contributions are licensed under the same terms.

Copyright 2024-2026 Shih-Ying Yeh (KohakuBlueLeaf) and contributors.
