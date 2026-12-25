# package_check

Tells by file and line whether a package, a creature or a recipe can be used. Nothing is
started and no model is asked.

| Module | What it holds |
|--------|---------------|
| `check.py` | the check of one folder: a package with all it lists, one creature, or one recipe |
| `manifest.py` | what is wrong with a `kohaku.yaml` and the parts it lists |
| `words.py` | texts in the `module_words/` of a package that fit none of its modules |
| `configs.py` | what is wrong with a creature or a recipe, found by building it without a model |
| `fault.py`, `places.py` | one fault, and where in a file it stands |
