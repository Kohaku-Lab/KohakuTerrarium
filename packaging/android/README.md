# Android packaging

The Android APK ships:

- Python 3.13 + the framework wheel + its deps (via Briefcase Android)
- The Vue web frontend (`src/kohakuterrarium/web_dist/`)
- The programs of `programs/`: a loader that runs Claude Code and Antigravity once the
  user has installed them, bash and git; **not committed**, built by CI.
  Settings, Software shows their licences, and their sources lie beside the
  APK in the release
- A foreground service that boots `kt serve` on loopback; a WebView
  loads the frontend pointed at the embedded host, or the page of
  a computer at the computer's own address

This directory holds the packaging metadata + helper scripts.  The
generated APK / AAB / Briefcase build outputs live under
`build/kohakuterrarium/android/` (gitignored).

## Files

| File | Purpose |
|---|---|
| `sandbox_manifest.toml` | Pinned versions + SHA256 of static binaries that others built, per ABI.  Empty: none is shipped. |
| `fetch_sandbox.py` | CI script: downloads each artifact, verifies SHA256, extracts (tarballs) or copies (direct), lays out `bin/<abi>/<name>`.  Emits `bin/manifest.json` for the runtime extraction helper. |
| `programs/` | How the loader, bash and git are built, and why a phone needs them: `programs/README.md`. |
| `bin/` (gitignored) | CI-populated.  Do not commit. |
| `template/` | The Java of the app and the resources it needs: the WebView activity with what a WebView leaves to its app (choosing and saving files, Back, the colour of the bars), which KohakuTerrarium it shows (the one on the phone, or the page of a computer), the foreground service, the one that makes the phone a machine of a computer in a process of its own (`Member*.java`), what happens at the phone (`Happenings.java`, `ChargeJob.java`, `Tag*.java`), and `CodeHost` with `CodeService`: eight processes of their own for the code of the tool `python`, which the manifest names (`pyproject.toml`) and KT starts and ends (`utils/process/in_app`).  KohakuTerrarium outside of its page (notifications, sharing, home screen, quick settings) is there too: `template/README.md`.  `postcreate.py` copies them in. |
| `libraries/` | The licences of the Java libraries of others, which the app shows. |
| `trial.py` | Makes the app "KT 測試": an id, a name and a version code of its own, so that it stands beside an installed KT, and an icon on green instead of blue. |
| `registration.py` | Makes the empty app that proves to Google who holds the key of a package name; see "CI". |
| `device-checks.md` | What to try on a real phone before an APK is released. |

## Bumping a binary version

For the loader, bash and git: `programs/README.md`.  For a binary of
`sandbox_manifest.toml`:

1. Edit `sandbox_manifest.toml` — change the version + URL.
2. Run the fetcher in **refresh** mode locally:

   ```bash
   python packaging/android/fetch_sandbox.py --refresh
   ```

   It downloads the new artifacts and prints their actual SHA256
   hashes.  Paste those into `sandbox_manifest.toml` (replacing
   the `REPLACE_ME_*` or previous hash values).

3. Run again in normal mode to verify everything passes:

   ```bash
   python packaging/android/fetch_sandbox.py
   ```

4. Commit only `sandbox_manifest.toml`.  CI re-fetches on the
   next build.

## Building the APK locally

Requires:

- Python 3.13
- JDK 17 (Briefcase Android currently breaks on newer JDKs)
- Android SDK + NDK (Briefcase will offer to download if missing)

```bash
# Once, per repo clone:
python -m pip install briefcase

# Fetch + verify sandbox (~6MB total, cached after first run)
python packaging/android/fetch_sandbox.py

# Build the loader, bash and git (needs Docker, about two minutes)
python packaging/android/programs/build.py

# Build the frontend (once or when frontend changes)
( cd src/kohakuterrarium-frontend && npm ci && npm run build )

# Put kt-biome and the documentation into the app
python scripts/bundle_packages.py
python scripts/bundle_docs.py

# Build the APK.  ``postcreate.py`` between create + update is
# mandatory — Briefcase has no native way to merge our custom
# Java into the generated tree; that script does the merge.
briefcase create android
python packaging/android/postcreate.py
briefcase update android
briefcase build android

# Output:
ls build/kohakuterrarium/android/gradle/app/build/outputs/apk/
```

For a signed AAB ready for Play Store:

```bash
briefcase package android \
    --keystore /path/to/release.jks \
    --keystore-pass "${ANDROID_KEYSTORE_PASSWORD}" \
    --key-alias "${ANDROID_KEY_ALIAS}" \
    --key-pass "${ANDROID_KEY_PASSWORD}"
```

## CI

`.github/workflows/android.yml` runs the full build when `release.yml`
calls it, once the GitHub release exists, and on workflow_dispatch.
Dispatched on a tag it adds the signed files to that release.  Sandbox-fetch results are cached between
runs keyed by the manifest hash, so version-bump triggers a fresh
fetch and a stable manifest is a cache hit.

Dispatched with `trial`, it builds "KT 測試" with `trial.py` and offers the
APK itself for 30 days.  The summary of the run names its address; a phone
whose browser is signed in to GitHub downloads and opens it there.

From `main` of our repository a trial is signed with the key of the release.
It goes over the trial before it, and the programs, sign-ins and sessions in
it stay.  Its version code is the minute in which it was built, so a later
one is always higher.  From any other ref the job has no environment and none
of its secrets: the key is made in the run and gone after it, and such a trial
is installed only after the one on the phone is removed.

```bash
gh workflow run android.yml --ref main -f trial=true
```

`.github/workflows/android-registration.yml` makes the APK that the Android Developer
Console asks for when a package name is registered: an empty app, not KT, with that
name, the snippet the console shows and the key of the release.  It is started by hand
from `main` only, fails unless the name, the certificate and the snippet in the APK are
right, and offers the APK for three days:

```bash
gh workflow run android-registration.yml --ref main \
  -f package=com.kohaku.terrarium.kohakuterrarium -f snippet=THE_SNIPPET
```

A separate fast `validate-manifest` job runs the fetcher's unit
tests on every PR to catch schema regressions without waiting for
the full Briefcase build.

## Python dependency posture for Android

Briefcase Android uses Chaquopy to ship Python + the framework
wheel + every transitive dep.  Chaquopy maintains a curated index
of Android-built wheels for packages with native code; pure-Python
wheels just install via pip.  Packages that have neither hit the
build with a wheel-not-found error.

Our `[project] dependencies` is the source of truth for what
ships.  As of 1.5.0 the Android-relevant cuts are:

- **Pure-Python deps**: fastapi, anyio, sniffio, segno, pyyaml,
  ruamel.yaml, jinja2, aiofiles, python-dotenv, mcp, html2text,
  ddgs, model2vec, kohakuvault, openai, anthropic, httpx,
  starlette, prompt_toolkit, rich, textual → all should install
  cleanly via pip.
- **Has Android wheel in Chaquopy's index**: Pillow, numpy
  (transitive via model2vec), bcrypt, pydantic + pydantic-core,
  uvicorn (without `[standard]` extras), websockets, libcst
  (Chaquopy added Rust-backed wheel support in late 2024).
- **Desktop-only — moved to `[project.optional-dependencies].desktop`**:
  pywebview.  Desktop briefcase builds opt in via
  ``KohakuTerrarium[desktop]`` in their per-platform `requires`;
  the Android bundle doesn't pull it.
- **Heavy / uncertain**: pymupdf (PDF reading — only used by the
  `read_pdf` tool which is lazy-imported), gitpython (unused by
  source today).  If the Android build fails
  on either, drop them to optional and lazy-import remaining
  callers.

If the first real `briefcase build android` surfaces a missing
wheel, the fix path is:

1. Check whether the package is genuinely Android-incompatible
   (native deps that don't cross-compile) or whether Chaquopy
   simply lacks a wheel for that version.
2. For incompatible packages: move to an extras group, lazy-import
   the consumers, document the feature gap on mobile.
3. For "wheel just missing": pin to a version Chaquopy has, or
   contribute a wheel upstream to Chaquopy.

We can't preempt every wheel-resolution issue without running the
build; this README documents the strategy for when the first
build runs.

## What runs commands

The `bash` tool runs the bash of `programs/`, else the shell of Android
(`/system/bin/sh`).  `grep`, `find`, `sed` and `awk` are those of Android, in
`/system/bin`; the framework's own `grep` and `glob` tools are Python.
`kt install` works via pip without git for PyPI + tarball URLs, and with the
git of `programs/` for git URLs.
