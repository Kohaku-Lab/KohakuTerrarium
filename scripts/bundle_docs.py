"""Put the guides, concepts, reference and tutorials into the source tree.

Run before the wheel is built: the pages go to ``src/kohakuterrarium/bundled_docs/``
in every language, so that an installed KT can read the documentation of its own
version. A source checkout reads ``docs/`` itself.
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
TARGET = ROOT / "src" / "kohakuterrarium" / "bundled_docs"
PARTS = ("guides", "concepts", "reference", "tutorials")


def bundle(docs: Path, target: Path) -> list[Path]:
    """Replace ``target`` with the pages of ``docs`` and return them."""
    if target.exists():
        shutil.rmtree(target)
    pages = []
    for guides in sorted(docs.glob("*/guides")):
        for part in PARTS:
            for page in sorted((guides.parent / part).rglob("*.md")):
                copy = target / page.relative_to(docs)
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(page, copy)
                pages.append(copy)
    return pages


def main() -> None:
    pages = bundle(DOCS, TARGET)
    size = sum(page.stat().st_size for page in pages)
    print(f"bundled {len(pages)} pages, {size / 1e6:.1f} MB, into {TARGET}")


if __name__ == "__main__":
    main()
