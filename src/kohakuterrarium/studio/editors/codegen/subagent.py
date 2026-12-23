"""Codegen for sub-agent modules (Python form).

Sub-agent modules use a module-level ``SubAgentConfig`` call:

    SYSTEM_PROMPT = \"\"\"...\"\"\"

    EXPLORE_CONFIG = SubAgentConfig(
        name="explore",
        description="...",
        tools=[...],
        system_prompt=SYSTEM_PROMPT,
        can_modify=False,
        stateless=True,
    )

The editor maps managed keyword arguments to form state and rewrites only those
arguments. An optional nearby ``SYSTEM_PROMPT`` assignment remains editable.
"""

import re

import libcst as cst

from kohakuterrarium.studio.editors.codegen.common import parse, string_node
from kohakuterrarium.studio.editors.codegen.contract import RoundTripError
from kohakuterrarium.studio.editors.codegen.edits import form_edits
from kohakuterrarium.studio.editors.templates import render

_FORM_FIELDS = (
    "name",
    "description",
    "tools",
    "system_prompt",
    "can_modify",
    "stateless",
    "model",
)


def render_new(form: dict) -> str:
    """Scaffold a new sub-agent module."""
    name = form.get("name", "my_subagent")
    config_var = re.sub(r"\W", "_", name).upper() + "_CONFIG"
    system_prompt_var = "SYSTEM_PROMPT"
    return render(
        "subagent.py.j2",
        name=name,
        description=form.get("description", f"TODO: describe the {name} sub-agent"),
        tools=form.get("tools") or [],
        system_prompt=form.get("system_prompt") or f"You are the {name} sub-agent.",
        config_var=config_var,
        system_prompt_var=system_prompt_var,
        can_modify=bool(form.get("can_modify", False)),
        stateless=bool(form.get("stateless", True)),
        model=form.get("model") or "",
    )


def update_existing(
    source: str, form: dict, execute_body: str | None, class_name: str = ""
) -> str:
    """Write what the form changed into the source, leaving the rest of it.

    A prompt kept in a module-level constant is written there.
    A sub-agent has neither an execute method nor a class.
    """
    del execute_body, class_name

    tree = parse(source)
    call = _find_subagent_config_call(tree)
    if call is None:
        raise RoundTripError("no module-level SubAgentConfig(...) call found")

    edits = form_edits(parse_back(source)["form"], form)
    constant = _prompt_constant(tree, call) if "system_prompt" in edits else None
    prompt = edits.pop("system_prompt") if constant is not None else None
    new_call = _rewrite_call_kwargs(call, edits)

    class _Replacer(cst.CSTTransformer):
        def leave_Call(self, original_node, updated_node):
            return new_call if original_node is call else updated_node

        def leave_Assign(self, original_node, updated_node):
            if original_node is not constant:
                return updated_node
            return updated_node.with_changes(value=string_node(prompt))

    return tree.visit(_Replacer()).code


def _prompt_constant(tree: cst.Module, call: cst.Call) -> cst.Assign | None:
    """The module-level string assignment ``system_prompt=NAME`` refers to."""
    name = next(
        (
            a.value.value
            for a in call.args
            if a.keyword is not None
            and a.keyword.value == "system_prompt"
            and isinstance(a.value, cst.Name)
        ),
        None,
    )
    found = None
    for node in tree.body:
        for stmt in node.body if isinstance(node, cst.SimpleStatementLine) else ():
            if (
                isinstance(stmt, cst.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0].target, cst.Name)
                and stmt.targets[0].target.value == name
                and isinstance(stmt.value, (cst.SimpleString, cst.ConcatenatedString))
            ):
                found = stmt
    return found


def parse_back(source: str, class_name: str = "") -> dict:
    """Extract the sub-agent form state."""
    del class_name
    try:
        tree = parse(source)
    except Exception as e:
        return _raw_envelope(f"parse failed: {e}")

    call = _find_subagent_config_call(tree)
    if call is None:
        return _raw_envelope("no SubAgentConfig(...) call found")

    form: dict = {
        "name": "",
        "description": "",
        "tools": [],
        "system_prompt": "",
        "can_modify": False,
        "stateless": True,
        "model": "",
    }

    # Resolve named string assignments so prompt constants remain editable.
    sys_prompts = _collect_string_assignments(tree)

    for arg in call.args:
        if arg.keyword is None:
            continue
        key = arg.keyword.value
        if key not in _FORM_FIELDS:
            continue
        form[key] = _eval_simple(arg.value, sys_prompts)

    return {
        "mode": "simple",
        "form": form,
        "execute_body": "",
        "warnings": [],
    }


def _find_subagent_config_call(tree: cst.Module) -> cst.Call | None:
    """Find the first module-level ``SubAgentConfig(...)`` call."""
    for node in tree.body:
        if not isinstance(node, cst.SimpleStatementLine):
            continue
        for stmt in node.body:
            if isinstance(stmt, cst.Assign):
                value = stmt.value
                if isinstance(value, cst.Call):
                    target = value.func
                    if (
                        isinstance(target, cst.Name)
                        and target.value == "SubAgentConfig"
                    ):
                        return value
                    if (
                        isinstance(target, cst.Attribute)
                        and isinstance(target.attr, cst.Name)
                        and target.attr.value == "SubAgentConfig"
                    ):
                        return value
    return None


def _rewrite_call_kwargs(call: cst.Call, form: dict) -> cst.Call:
    """Return a call with managed form keywords updated or appended.

    Positional and unmanaged keyword arguments are preserved.
    """
    new_args: list[cst.Arg] = []
    consumed: set[str] = set()

    for arg in call.args:
        if arg.keyword is None:
            new_args.append(arg)
            continue
        key = arg.keyword.value
        if key in _FORM_FIELDS and key in form:
            value_node = _literal_to_cst(form[key])
            new_args.append(arg.with_changes(value=value_node))
            consumed.add(key)
        else:
            new_args.append(arg)

    # Append missing managed fields in canonical form order.
    for key in _FORM_FIELDS:
        if key in form and key not in consumed:
            value_node = _literal_to_cst(form[key])
            new_args.append(
                cst.Arg(
                    keyword=cst.Name(key),
                    value=value_node,
                    equal=cst.AssignEqual(
                        whitespace_before=cst.SimpleWhitespace(""),
                        whitespace_after=cst.SimpleWhitespace(""),
                    ),
                )
            )
    return call.with_changes(args=new_args)


def _literal_to_cst(value) -> cst.BaseExpression:
    """Convert a supported form value into a LibCST expression."""
    if isinstance(value, bool):
        return cst.Name(value="True" if value else "False")
    if isinstance(value, int):
        return cst.Integer(value=str(value))
    if isinstance(value, float):
        return cst.Float(value=repr(value))
    if isinstance(value, str):
        return string_node(value)
    if isinstance(value, list):
        return cst.List(elements=[cst.Element(value=_literal_to_cst(v)) for v in value])
    if value is None:
        return cst.Name(value="None")
    raise ValueError(f"cannot serialize {type(value).__name__}")


def _eval_simple(node: cst.BaseExpression, string_bindings: dict[str, str]):
    """Interpret a small subset of expressions as Python literals."""
    if isinstance(node, cst.SimpleString):
        try:
            return node.evaluated_value
        except Exception:
            return node.value
    if isinstance(node, cst.ConcatenatedString):
        # Concatenated literals are editable only when LibCST can evaluate them.
        try:
            return node.evaluated_value
        except Exception:
            return ""
    if isinstance(node, cst.Name):
        if node.value == "True":
            return True
        if node.value == "False":
            return False
        if node.value == "None":
            return None
        # Named references resolve only through collected module string constants.
        return string_bindings.get(node.value, "")
    if isinstance(node, cst.Integer):
        try:
            return int(node.value)
        except ValueError:
            return 0
    if isinstance(node, cst.List):
        return [_eval_simple(e.value, string_bindings) for e in node.elements]
    if isinstance(node, cst.Tuple):
        return [_eval_simple(e.value, string_bindings) for e in node.elements]
    return None


def _collect_string_assignments(tree: cst.Module) -> dict[str, str]:
    """Return evaluable module-level string assignments by name."""
    out: dict[str, str] = {}
    for node in tree.body:
        if not isinstance(node, cst.SimpleStatementLine):
            continue
        for stmt in node.body:
            if not isinstance(stmt, cst.Assign) or len(stmt.targets) != 1:
                continue
            tgt = stmt.targets[0].target
            if not isinstance(tgt, cst.Name):
                continue
            value = stmt.value
            if isinstance(value, cst.SimpleString):
                try:
                    out[tgt.value] = value.evaluated_value
                except Exception:
                    pass
            elif isinstance(value, cst.ConcatenatedString):
                try:
                    out[tgt.value] = value.evaluated_value
                except Exception:
                    pass
    return out


def _raw_envelope(reason: str) -> dict:
    return {
        "mode": "raw",
        "form": {
            "name": "",
            "description": "",
            "tools": [],
            "system_prompt": "",
            "can_modify": False,
            "stateless": True,
            "model": "",
        },
        "execute_body": "",
        "warnings": [{"code": "ast_roundtrip_unsafe", "message": reason}],
    }
