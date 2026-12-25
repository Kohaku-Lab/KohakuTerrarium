import { inject, onScopeDispose, provide, shallowRef } from "vue"

import { whenIdle } from "@/features/chat/transcript/idle"

const KEY = Symbol("laterParts")
// How long the rows stand still (ms) before their later parts are drawn, and how many rows at once.
const REST_MS = 250
const ROWS_AT_ONCE = 6

const byFinger = () => !!window.matchMedia?.("(pointer: coarse)").matches

/**
 * Lets the rows of a transcript draw what only the pointer or the keyboard brings out
 * once they stand still. `moved()` tells that they are scrolled.
 */
export function provideLaterParts() {
  const waiting = new Set()
  let last = 0
  let timer = null

  function arrange(wait = REST_MS) {
    if (timer === null && waiting.size) timer = setTimeout(look, wait)
  }
  function look() {
    timer = null
    const left = last + REST_MS - performance.now()
    if (left > 0) return arrange(left)
    whenIdle(() => {
      if (performance.now() - last >= REST_MS)
        for (const show of [...waiting].slice(-ROWS_AT_ONCE)) show()
      arrange(0)
    })
  }

  provide(KEY, {
    wait(show) {
      waiting.add(show)
      arrange()
    },
    leave: (show) => waiting.delete(show),
  })
  onScopeDispose(() => {
    clearTimeout(timer)
    waiting.clear()
  })
  return { moved: () => (last = performance.now()) }
}

/** `{ shown, show }`: whether this row draws its later parts, and what has it do so at once. Where fingers point they take room and are there from the start. */
export function useLaterParts() {
  const rows = inject(KEY, null)
  const shown = shallowRef(!rows || byFinger())
  function show() {
    if (shown.value) return
    shown.value = true
    rows.leave(show)
  }
  if (!shown.value) {
    rows.wait(show)
    onScopeDispose(() => rows.leave(show))
  }
  return { shown, show }
}
