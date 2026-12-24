/**
 * When a section of settings loads.
 *
 * - `useSectionLoad(load, deps)`: runs `load(isCurrent)` on mount, when
 *   `deps` change, and when the (kept-alive) section is shown again;
 *   `isCurrent()` turns false once a newer load started, so stale responses
 *   are dropped.
 * - `onShownAgain(fn)`: runs `fn` when a kept-alive section is shown after
 *   being hidden (never on first mount, which may come after activation).
 */

import { onActivated, onDeactivated, watch } from "vue"

export function onShownAgain(fn) {
  let hidden = false
  onDeactivated(() => (hidden = true))
  onActivated(() => {
    if (!hidden) return
    hidden = false
    fn()
  })
}

export function useSectionLoad(load, deps) {
  let seq = 0
  const run = () => {
    const id = ++seq
    return load(() => id === seq)
  }
  watch(deps, run, { immediate: true })
  onShownAgain(run)
  return run
}
