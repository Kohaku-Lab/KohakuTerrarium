import { effect } from "vue"

/**
 * Like `watch`, for a store. The `watch` of Vue belongs to the component that used the
 * store first and keeps it, with its page, for as long as the store lives.
 *
 * `source` is a ref, a getter or an array of them, and only another value counts as a
 * change, not one inside an object; `flush` is "pre" (once, after the code
 * that made the changes) or "sync".
 */
export function storeWatch(source, changed, { immediate = false, flush = "pre" } = {}) {
  const many = Array.isArray(source)
  const read = (one) => (typeof one === "function" ? one() : one.value)
  let seen
  let queued = false
  let ended = false

  function look() {
    queued = false
    if (ended || !runner.effect.dirty) return
    const before = seen
    runner()
    const same = many ? seen.every((one, i) => Object.is(one, before[i])) : Object.is(seen, before)
    if (!same) changed(seen, before)
  }

  function later() {
    if (!queued) queueMicrotask(look)
    queued = true
  }

  const runner = effect(() => void (seen = many ? source.map(read) : read(source)), {
    scheduler: flush === "sync" ? look : later,
  })
  if (immediate) changed(seen, undefined)
  return () => {
    ended = true
    runner.effect.stop()
  }
}
