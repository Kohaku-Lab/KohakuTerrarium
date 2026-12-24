/**
 * The arrow keys, Home and End along the tabs of a tablist, the choices of a radiogroup and
 * the rows of a menu. Only the focus moves; Enter or Space takes what it stands on.
 */

import { isShown } from "@/platform/keyboard/focus/stops"

const SETS = [
  { set: '[role="menu"]', items: '[role^="menuitem"]', along: ["ArrowUp", "ArrowDown"] },
  { set: '[role="tablist"]', items: '[role="tab"]' },
  { set: '[role="radiogroup"]', items: '[role="radio"]' },
]
const ANY_WAY = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]
const FIELDS = "input, select, textarea"

/** The element of `items` that `key` goes to from the one at `at`, or undefined. */
function nextOf(items, at, key, along) {
  if (key === "Home") return items[0]
  if (key === "End") return items.at(-1)
  if (!along.includes(key)) return undefined
  if (key === "ArrowUp" || key === "ArrowLeft") return items.at(at < 0 ? -1 : at - 1)
  return items[(at + 1) % items.length]
}

function onKeydown(event) {
  if (event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey) return
  const { target, key } = event
  if (!target.closest || target.matches(FIELDS)) return
  for (const { set, items, along = ANY_WAY } of SETS) {
    const box = target.closest(set)
    const at = target.closest(items)
    if (!box || (!at && target !== box)) continue
    const row = [...box.querySelectorAll(items)].filter(
      (one) => one.closest(set) === box && !one.disabled && isShown(one),
    )
    const next = nextOf(row, row.indexOf(at), key, along)
    if (!next) return
    event.preventDefault()
    next.focus()
    return
  }
}

/** Returns the function that ends it. */
export function installArrowKeys(root = window) {
  root.addEventListener("keydown", onKeydown)
  return () => root.removeEventListener("keydown", onKeydown)
}
