# packages

Installing, finding and reading packages: folders with a `kohaku.yaml` that bring
creatures, terrariums, tools, plugins, skills and pages. `import kohakuterrarium.packages`
gives what user code needs; `packages.ensure()` installs a package if it is not there.

| Module | What it holds |
|--------|---------------|
| `install.py`, `sources.py` | install, update and uninstall, from the marketplace, git, a folder or a zip file |
| `git_backend.py` | git, or dulwich where there is no git (Android) |
| `copies.py` | a version of the marketplace by git, or KT's own copy where GitHub is not reached or crawls |
| `manifest.py`, `slots/` | reading `kohaku.yaml` and what each of its lists names |
| `resolve.py`, `walk.py`, `locations.py` | `@<package>/<path>` to a folder, the list of what is installed, where packages lie |
| `words.py` | what a package calls its plugins, tools and sub-agents and their options in other languages (`module_words/`) |
| `installed/` | KT's record in an installed package, what its user changed in it, which other packages it needs, and the sentence about code that was written for another KohakuTerrarium |
| `fingerprint.py` | whether the files are still those the package came with |
| `bundled.py`, `as_installed.py` | packages that ship inside a build, and that follow KT to a newer version and back while nobody changes them; a folder that counts as installed for a while |
| `in_use.py` | which packages and libraries this process still runs in a version that was replaced, what a package runs with now, and forgetting their modules |
| `libraries/` | the Python libraries packages need, put back when the Python that runs KT changes; `fitting.py` says before anything is put in place whether this KT can have them; `left_behind.py` tells which ones an earlier KT brought and nothing needs any more; `place.py` lets a process find what another one installed; `in_use.py` knows the versions this process runs with; `replaced.py` removes what pip leaves of a former version |
| `marketplace/` | the lists of the marketplace: fetch, cache, search |

Whether a package is right is the question of `package_check/`.
