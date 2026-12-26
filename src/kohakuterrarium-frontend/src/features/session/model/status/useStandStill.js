/** Lists whose rows end something: while a pointer, a finger or the keyboard's focus is on them, no row moves. */

import { onBeforeUnmount, ref, shallowRef, watch } from "vue"

import { SETTLE_MS } from "@/state/waiting/useSettledTap"

const AFTER_TOUCH_MS = 2000
const NEWCOMERS = 20

const asEnded = (row) =>
  row.ended ? row : { ...row, ended: true, endedAt: Date.now(), cancelling: false }

/**
 * `on` are the listeners of the element that holds the lists, `held` tells
 * whether it is in use. `keep(source)` gives the rows to show: those of
 * `source()`, but while in use every row keeps its place; one that is gone
 * becomes `gone(row)`, and new ones stand at the end, where `free()` says
 * that nothing follows the list, else they wait. `guard(fn)` runs `fn`
 * unless the rows moved just before.
 */
export function useStandStill() {
  const held = ref(false)
  const follows = []
  let pointer = false
  let finger = false
  let focus = false
  let movedAt = 0
  let timer = 0

  function weigh() {
    const inUse = pointer || finger || focus
    if (inUse === held.value) return
    held.value = inUse
    if (!inUse) for (const follow of follows) follow()
  }

  function lifted() {
    clearTimeout(timer)
    timer = setTimeout(() => {
      finger = false
      weigh()
    }, AFTER_TOUCH_MS)
  }

  const on = {
    onPointerenter(event) {
      pointer = event.pointerType !== "touch"
      weigh()
    },
    onPointerleave() {
      pointer = false
      weigh()
    },
    onTouchstartPassive() {
      clearTimeout(timer)
      finger = true
      weigh()
    },
    onTouchend: lifted,
    onTouchcancel: lifted,
    onFocusin(event) {
      focus = event.target.matches(":focus-visible")
      weigh()
    },
    onFocusout(event) {
      if (event.currentTarget.contains(event.relatedTarget)) return
      focus = false
      weigh()
    },
  }

  function keep(source, { gone = asEnded, free = () => true } = {}) {
    const rows = shallowRef(source())
    let most = rows.value.length + NEWCOMERS

    function stay(now) {
      const found = new Map(now.map((row) => [row.id, row]))
      const old = rows.value.map((row) => found.get(row.id) || gone(row))
      const known = new Set(old.map((row) => row.id))
      const fresh = free() ? now.filter((row) => !known.has(row.id)) : []
      return [...old, ...fresh].slice(0, Math.max(most, old.length))
    }

    function follow() {
      const now = source()
      const next = held.value ? stay(now) : now
      if (!held.value) most = now.length + NEWCOMERS
      const pushes = next.length > rows.value.length && !free()
      if (pushes || rows.value.some((row, i) => next[i]?.id !== row.id)) movedAt = Date.now()
      rows.value = next
    }
    watch(source, follow)
    follows.push(follow)
    return rows
  }

  const guard = (fn) => void (Date.now() - movedAt >= SETTLE_MS && fn())

  onBeforeUnmount(() => clearTimeout(timer))
  return { on, held, keep, guard }
}
