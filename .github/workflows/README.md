# Workflows

What CI runs, and how to run it on a fork, is in [`CONTRIBUTING.md`](../../CONTRIBUTING.md).

## Machines of our own

Some jobs can run on a computer of ours instead of GitHub's: the macOS jobs (inputs `mac` and
`mac_sign`), in `ci.yml` also the tests on Windows (`windows`) and the jobs of `ubuntu-latest`
(`linux`), and the tests on Linux on ARM (`arm`; alone: `linux-arm.yml`, input `machine`). This repository is public, so
anybody can send a pull request, and nothing of it may ever run there.

**How a run gets there.** Somebody with write access starts a workflow by hand and gives it a
label that was made for this one run. The machine registers one-job runners with that label just
before, and they are gone after their job. Without a label every job runs at GitHub.

**Two halves of one CI.** `mac` without another label runs the macOS jobs alone, and
`without_macos` runs all the others, so that each half starts when its machines are free. With
several labels one run has everything. `auto-patch-release.yml` counts neither half as a CI.

**What stays at GitHub**, whatever the labels say: `plan`, the desktop app on Windows and Linux,
the journeys of several machines, which need the systemd of a user, the package and the page on
ARM, and every release.

**What keeps strangers out**, from the outside to the inside:

1. The label is an input of `workflow_dispatch`, which needs write access. It is random, new for
   each run and written nowhere in this repository. `linux-arm.yml` has no `pull_request` and no
   `push`; the nights of `ci.yml` take GitHub's machine.
2. No runner waits between runs. The number of runners is the number of jobs of the run.
3. A pull request can change its own copy of a workflow and write any label into it, and the label
   of a run can be read while it goes on. So the files here cannot be the last wall. On the machine
   a gate stands in the place of the runner's worker and reads what GitHub's server says of the
   job, before anything of it runs: the event must be `workflow_dispatch`, the repository this one,
   the label the one of this run; for `linux-arm.yml` also this workflow, on `main` or a tag `v*`.
   Anything else ends the runner.
4. The jobs get no secret (the two jobs that sign for macOS are the exception, with their own
   rules) and a token that can only read. On Linux the job runs in a container as a plain user,
   without a folder of the host, without its Docker, and cannot replace the gate; on Windows in a
   copy of a virtual machine, which is thrown away. They leave nothing in the caches of GitHub.

**What would have to change to break it:**

| Change | What notices it |
|---|---|
| `pull_request`, `push` or another event in `linux-arm.yml` | `tests/unit/scripts/ci/test_workflow_files.py`; the gate refuses the job |
| A label from anywhere but the inputs above in a `runs-on` | the same tests |
| A runner that is registered for good, or with a fixed label | nothing here: never do it |
| The gate left out, or its check of the event | nothing here: the trial of the gate, which lies beside it |
| Write access for somebody who should not have it | nothing: who can start a workflow on `main` can use the machines |

**When the machine does not answer**, the run is started without its label and takes GitHub's
machines. The nights of `ci.yml` never ask for ours.
