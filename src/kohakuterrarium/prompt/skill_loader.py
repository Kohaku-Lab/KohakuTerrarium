"""The skill documentation loader under the name packages import it by.

The loader itself is :mod:`kohakuterrarium.skill_docs`.
"""

from kohakuterrarium.skill_docs import (
    SkillDoc,
    load_skill_doc,
    load_skill_docs_from_dir,
    parse_frontmatter,
    read_skill_text,
)

__all__ = [
    "SkillDoc",
    "load_skill_doc",
    "load_skill_docs_from_dir",
    "parse_frontmatter",
    "read_skill_text",
]
