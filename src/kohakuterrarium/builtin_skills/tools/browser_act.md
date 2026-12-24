---
name: browser_act
description: 'Do a list of actions in the browser. Use it to work on pages: put the steps of one intent in one call; returns what became of each and what changed.'
category: builtin
tags: [browser, web]
---

# browser_act

Does any number of actions on one tab in order and stops at the first failure.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| actions | array | yes | Action objects, e.g. `[{"kind": "click", "ref": "e5"}]`; a JSON string or the call body also works |
| files | array | no | File paths that `upload` actions index into |
| tab | string | no | Tab id; `""` for the active tab |

## Behavior

- Put the steps of one intent in one call: later actions run only if earlier
  ones succeeded.
- The result is a delta (`+` added, `~` changed, `(moved)`), or the text of a
  new page. Read it instead of taking a new snapshot.
- `role` and `name` in place of `ref` find a control on pages not seen yet, with
  `row` for one of many; `repeat` does its `steps` until something holds:

```json
[{"kind": "open", "url": "http://shop.test/orders"},
 {"kind": "repeat", "times": 50,
  "steps": [{"kind": "click", "role": "button", "name": "More"}],
  "until": {"control_gone": {"role": "button", "name": "More"}}},
 {"kind": "click", "name": "Edit", "row": "Anna"},
 {"kind": "wait", "until": {"text": "Ready"}, "timeout": 60}]
```

## Output

- `N. <action>: done | failed — reason | dialog pending | not executed`. Check
  it for the outcome you wanted before you report success.

## Limits

- One call runs for 10 minutes; an action that hangs ends it after 60 s.

## Reference

A page change the delta would hide shows the page text; nothing new shows as
`No change in the page snapshot.`

### Action kinds

| kind | Fields |
| --- | --- |
| open | `url`, as `browser_navigate` does |
| click | target, or `x`/`y`; `button`, `double`, `modifiers` |
| type | target; `text` or `secret` (a configured secret name); `submit`; `slowly` (with `text`) |
| select | target, `values` (option labels) |
| check | target, `checked` (default true): ticks a box |
| press | `key` such as `Enter` or `Control+A`; optional target |
| hover | target, or `x`/`y` |
| scroll | target to scroll into view, or `dx` / `dy` pixels |
| drag | start `ref` or `x`/`y`; end `to` (a ref) or `to_x`/`to_y` |
| upload | target, `files` (indexes into the `files` argument) |
| wait | `until` a condition, `seconds` or `timeout` at most; or only `seconds` (up to 10) |
| repeat | `steps`; `times` (100), `until` a condition |
| dialog | `accept` (default true), `text` for a prompt |

A target is a `ref`, or `role` and `name` as a snapshot shows them. The whole
name counts, upper and lower case do not. The control is waited for as long as
the action timeout. When several are called this, nothing is done and they are
listed: use one of their refs, `row` (words that stand in the same row or part) or
`nth` (1 is the first on the page).

Unused fields may be sent empty (`""`, 0, `[]`, `{}`, false): a `ref` wins over
`role`/`name`, those over `x`/`y` (0, 0 means none), `secret` over `text`
(`text: ""` clears the field). A real value on another kind's field is refused.

### Conditions

| Condition | Holds when |
| --- | --- |
| `{"text": "Saved"}` | the page shows it, frames left out |
| `{"text_gone": "Loading"}` | no longer |
| `{"control": {"role": "button", "name": "Next"}}` | it is there and can be used |
| `{"control_gone": {"role": "button", "name": "Next"}}` | it is gone or disabled |

`until` of a `repeat` is looked at after each round. When all `times` are over
and it does not hold, the action fails. `at 1.3.2` in a status is action 1,
round 3, step 2.

Coordinates are viewport CSS pixels, as in a screenshot or a
`browser_snapshot` with `boxes`, for elements without refs (canvas, hover areas).

### Statuses and what they mean

- **done — found again as eN**: the page was drawn anew; the control with the
  same role, name and row was used.
- **failed — ref eN is no longer on the page**, or is from a page the tab or
  frame has left: none there is surely the same. Use the refs it lists.
- **failed — ref eN now points at a different element**: take a snapshot.
- **failed — something lies over it**: it is named with its buttons.
- **failed — it hung**, or the list reached its limit: check the page and
  send the rest.
- **dialog pending**: an alert, confirm or prompt opened. Only the `dialog`
  action is accepted until you answer it; `alert` dialogs are accepted for you
  and reported. If `not started`, answer it and send the action again.
- **failed — it led to host:port, which the browser network policy
  blocked**: the action's page did not load, the actions after it are not
  executed. Other refused requests are listed under `Blocked N requests`; a
  form that posts to a blocked host does not submit.
- Downloads are saved under `browser-downloads/` in the working directory and
  listed with their path (or as refused, when the sandbox forbids the write); new tabs a click opened become active and are named.

### Secrets

A `type` action with `secret` types the value of a configured secret; the
value never appears in results. Each secret lists the origins it may be typed
into: a field on any other origin, a cross-origin frame included, fails with
`refused: secret <name> may be typed only into ...`. A secret goes only into
an input or textarea field; editable content such as a rich editor is refused.
It is set in one step without key events; `slowly` with a secret is refused.
Screenshots and `browser_eval` still see what a page shows.
