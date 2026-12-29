"""Unified merge logic for creature config inheritance.

The rules are deliberately small and apply to every field type:

- **Scalars** — child overrides.
- **Dicts** (``controller``, ``input``, ``output``, ``memory``,
  ``compact``, …) — shallow merge; child keys override at the top level.
- **Identity-keyed lists** (see :data:`_LIST_IDENTITY`) — union by the
  identity field (``name``). On identity collision the **child wins**
  and replaces the base entry in place, preserving base order. Items
  without the identity value concatenate. Of an MCP server that the child only
  turns off or on (``enabled``), the rest is that of the base.
- **Other lists** — child replaces base.
- ``reasoning_effort`` of the base is left out when the child names a thinking
  level in its model instead (``llm: <model>@reasoning=max``).
- A model setting that is only the default of a variable stays marked as one
  (:data:`FALLBACKS`) until the child writes that setting itself.

Two directives opt out of defaults:

- ``no_inherit: [field, …]`` — drops the inherited value for each
  listed field entirely. Applies uniformly to scalars, dicts, identity
  lists, and the accumulated prompt chain.
- ``prompt_mode: concat | replace`` — ``concat`` (default) keeps the
  inherited prompt file chain and inline prompt. ``replace`` is sugar
  for ``no_inherit: [system_prompt, system_prompt_file]`` plus a wipe
  of the ``_prompt_chain`` accumulator.
"""

from typing import Any

from kohakuterrarium.core.config.check.creature import (
    TRIGGERS_WITH_NEEDS,
    check_not_inherited,
)
from kohakuterrarium.core.config.creature_servers import (
    added_here,
    completed,
    in_files,
)
from kohakuterrarium.core.config.mcp_shapes import server_entries
from kohakuterrarium.llm.profiles.efforts import REASONING_GROUPS, REASONING_ORDER
from kohakuterrarium.llm.profiles.stated import STATED_KEYS
from kohakuterrarium.utils.wording.config_values import is_name

# Identity-keyed lists: items with the identity value present are merged
# child-wins and replace the base entry in place. Items without an
# identity value concatenate.
_LIST_IDENTITY: dict[str, str] = {
    "tools": "name",
    "subagents": "name",
    "plugins": "name",
    "mcp_servers": "name",
    "triggers": "name",  # optional; triggers without name just append
}


# In the data of a config: which model settings are only the default of a variable that
# nobody set, as ``controller.<setting>`` or ``<setting>``.
FALLBACKS = "_fallbacks"


# Lists whose entries may be a name alone, and the key that this name is.
_NAMED_LISTS = {
    "tools": "name",
    "subagents": "name",
    "plugins": "name",
    "triggers": "type",
}


def with_written_names(config_data: dict[str, Any]) -> dict[str, Any]:
    """``config_data`` where an entry that is only a name is a mapping.

    The name of a trigger that needs more than its name stays as it is written. MCP
    servers may be written as the README of a server gives them for other programs.
    """

    def written(key: str, field: str, entry: Any) -> Any:
        if not isinstance(entry, str):
            return entry
        if key == "triggers" and (not entry or entry in TRIGGERS_WITH_NEEDS):
            return entry
        return {field: entry}

    named = {
        key: [written(key, field, one) for one in config_data[key]]
        for key, field in _NAMED_LISTS.items()
        if isinstance(config_data.get(key), list)
    }
    if servers := config_data.get("mcp_servers"):
        named["mcp_servers"] = server_entries(servers) or servers
    return {**config_data, **named}


def model_settings(data: dict[str, Any]) -> dict[str, Any]:
    """The settings of the model that ``data`` writes, by the names of
    :data:`FALLBACKS`."""
    controller = data.get("controller")
    controller = controller if isinstance(controller, dict) else {}
    return {key: data[key] for key in sorted(STATED_KEYS) if key in data} | {
        f"controller.{key}": controller[key]
        for key in sorted(STATED_KEYS)
        if key in controller
    }


def _thinks_by_itself(data: dict[str, Any]) -> bool:
    """Whether a config names a thinking level as an option of its model."""
    controller = data.get("controller")
    for block in (data, controller if isinstance(controller, dict) else {}):
        selections = block.get("variation_selections")
        named = list(selections) if isinstance(selections, dict) else []
        written = [str(block.get("variation") or "")]
        for key in ("llm", "llm_profile", "model"):
            written += str(block.get(key) or "").partition("@")[2].split(",")
        for word in written:
            group, _, option = word.strip().rpartition("=")
            named.append(group.strip() or option.strip())
        if any(name in REASONING_GROUPS + REASONING_ORDER for name in named):
            return True
    return False


def _without_effort(data: dict[str, Any]) -> dict[str, Any]:
    kept = {k: v for k, v in data.items() if k != "reasoning_effort"}
    if isinstance(kept.get("controller"), dict):
        kept["controller"] = _without_effort(kept["controller"])
    return kept


def merge_configs(base_data: dict[str, Any], child_data: dict[str, Any]) -> dict:
    """Merge child config over base config following the unified rule set.

    See module docstring for the full rule set. This function is pure and
    returns a new dict; it does not mutate its inputs.
    """
    dropped = child_data.get("no_inherit")
    check_not_inherited(dropped)
    no_inherit = {dropped} if isinstance(dropped, str) else set(dropped or ())
    prompt_mode = child_data.get("prompt_mode", "concat")

    if prompt_mode == "replace":
        no_inherit.update({"system_prompt", "system_prompt_file"})

    drop_prompt_chain = "system_prompt_file" in no_inherit or prompt_mode == "replace"
    drop_inline_prompt = "system_prompt" in no_inherit or prompt_mode == "replace"

    if _thinks_by_itself(child_data):
        base_data = _without_effort(base_data)
    result: dict[str, Any] = {}
    for k, v in base_data.items():
        if k in no_inherit:
            continue
        if k == "_prompt_chain" and drop_prompt_chain:
            continue
        if k == "_inline_system_prompt" and drop_inline_prompt:
            continue
        result[k] = v

    # Track inline system_prompt from child (for _load_prompt_chain to append).
    # Note: `drop_inline_prompt` above only strips inherited inline from the
    # base. The child's own inline always goes through if it is set.
    if "system_prompt" in child_data and child_data["system_prompt"] is not None:
        result["_inline_system_prompt"] = child_data["system_prompt"]

    own = model_settings(child_data)
    inherited = [one for one in base_data.get(FALLBACKS, ()) if one not in own]
    if fallbacks := [*inherited, *child_data.get(FALLBACKS, ())]:
        result[FALLBACKS] = fallbacks
    else:
        result.pop(FALLBACKS, None)

    for key, value in child_data.items():
        if key in ("base_config", "no_inherit", "prompt_mode", FALLBACKS):
            # Merge directives control inheritance but are not runtime config.
            continue
        if value is None:
            # None means unspecified rather than an explicit override.
            continue

        identity = _LIST_IDENTITY.get(key)
        if (
            identity
            and isinstance(value, list)
            and key in result
            and isinstance(result[key], list)
        ):
            if key == "mcp_servers":
                value = completed(result[key], value)
            result[key] = _merge_identity_list(result[key], value, identity)
        elif (
            isinstance(value, dict) and key in result and isinstance(result[key], dict)
        ):
            merged_dict = dict(result[key])
            merged_dict.update(value)
            result[key] = merged_dict
        else:
            result[key] = value
    return result


def with_shared_servers(shared: list, own: list) -> list:
    """The MCP servers of a creature: those for every creature, and its ``own``."""
    return [
        *_merge_identity_list(shared, in_files(own), "name"),
        *added_here(own),
    ]


def _merge_identity_list(base_list: list, child_list: list, identity: str) -> list:
    """Union two lists by an identity field, with child-wins on collision.

    Preserves base's positional order: base entries appear first, a child
    entry with a matching identity replaces its base entry in place, and
    new child entries (or entries without the identity value) are
    appended.
    """
    base_index: dict[Any, int] = {}
    for i, item in enumerate(base_list):
        if isinstance(item, dict):
            ident = item.get(identity)
            if ident is not None and is_name(ident):
                base_index[ident] = i

    merged_list = list(base_list)
    for item in child_list:
        ident = item.get(identity) if isinstance(item, dict) else None
        if ident is not None and is_name(ident) and ident in base_index:
            merged_list[base_index[ident]] = item
        else:
            merged_list.append(item)
    return merged_list
