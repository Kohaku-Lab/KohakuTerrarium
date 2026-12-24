# utils/gitview/

What changed in a working tree compared with its last commit, for clients that
show files read-only. The repository is treated as hostile: an agent may have
cloned it from anywhere.

| File | Role |
| --- | --- |
| `repo.py` | Finds the repository of a folder by reading files, without starting Git |
| `head.py` | Resolves `HEAD` (loose refs, `packed-refs`, reftable) |
| `isolated.py` | Builds the temporary Git directory every command runs in |
| `process.py` | Finds the Git program and runs it with limits on time and output |
| `patch.py` | Parses `--raw --numstat -z` and patches |
| `related.py` | Linked worktrees, submodules and nested repositories |
| `changes.py` | `list_changes`, `file_diff` |
| `whole.py` | `whole_diff`: a branch against another one as one patch; `what_became`: whether a branch holds such a patch by now |

## Isolation

`git status` and `git diff` run programs named by the repository's own
configuration: `core.fsmonitor`, `filter.*.clean`, `diff.external`, `textconv`,
hooks, and the transport of a partial clone's remote. Switching them off one by
one needs a complete list, so none of that configuration is loaded. Commands get
`GIT_DIR` set to a temporary folder with:

- a `config` written here, plus a few checked values copied from the repository
  and the user (`autocrlf`, `eol`, `filemode`, `symlinks`, `ignorecase`,
  `precomposeunicode`, `extensions.objectFormat`);
- the resolved `HEAD`;
- a copy of the index, so nothing is written to the repository;
- `info/exclude` from the repository and the user's `core.excludesFile`.

Only the object store is shared (`GIT_OBJECT_DIRECTORY`). System and global
configuration, every inherited `GIT_*` variable, replacement objects, optional
locks and lazy fetches are off. `.gitattributes` still applies, but without a
configuration its drivers have no command. The current directory is the
temporary folder and the program comes from an absolute `PATH` entry, so a
`git.exe` planted in the working tree is not found.

On Windows a path in `.git`, `commondir` or `objects/info/alternates` that names
another machine is refused before it is touched, because opening it would send
the user's credentials there.

Consequence: Git LFS files compare by content with their pointer once their
timestamp changes.

## Untracked files

They are added to the index copy with the empty blob, so one `git diff` reports
tracked and untracked files, finds renames, and applies the same line-ending
rules. Large untracked files are listed without being read.

## Limits

Time, output, file count, lines, line length and file size are bounded;
anything cut is marked `truncated` or `cut`. A repository that cannot be read in
time gives `base: null` with a `reason`.
