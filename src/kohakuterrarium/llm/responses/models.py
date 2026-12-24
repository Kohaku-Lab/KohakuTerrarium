"""What a GPT model takes in a request, read from its model id."""

import re

_GPT_RE = re.compile(r"^gpt-(\d+)(?:\.(\d+))?")


def gpt_version(model: str | None) -> tuple[int, int] | None:
    """The version of a GPT id, with or without its maker's name before it."""
    match = _GPT_RE.match((model or "").lower().rpartition("/")[2])
    return (int(match[1]), int(match[2] or 0)) if match else None


def model_takes_added_tools(model: str | None) -> bool:
    """Whether an OpenAI model takes tools within its input: GPT-5.4 and later."""
    version = gpt_version(model)
    return version is not None and version >= (5, 4)


def model_caches_only_input(model: str | None) -> bool:
    """Whether top-level ``instructions`` stay out of the cache: GPT-6.2 and later.

    Such a model reads them behind the input, at the full price of every request.
    """
    version = gpt_version(model)
    return version is not None and version >= (6, 2)
