# KT in scripts

Scripts that give a creature one task and go by its answer and exit code. The page
[KT in scripts](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/guides/scripts.md)
explains each of them, and what a script gets without a key, offline or after a timeout.

Copy what you need into your repository, with the folder of the creature it uses.
`.kt/writer` has no tools, `.kt/reviewer` can only read; the others use
`@kt-biome/creatures/general` (`kt install @kt-biome`).

| File | What it does |
|---|---|
| `commit-message.sh` | Commits what is staged, with a message made from the change that you see first |
| `ci/review.sh`, `.github/workflows/review.yml` | Review a pull request; the verdict is the exit code |
| `bin/nightly.sh`, `bin/nightly.ps1` | A report every night, from cron or the Task Scheduler; they go into your home folder |
| `translate.sh`, `translate-four.sh`, `translate.ps1` | A folder of files, one after the other or four at a time |
| `label_feedback.py` | Python that reads the answer as JSON, tries a slow one again and adds up the cost |
| `release.sh` | One creature after the other in a pipe |
| `diary.sh` | One session that goes on with every run |
| `review.ps1` | The review in PowerShell |
