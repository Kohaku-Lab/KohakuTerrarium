import { effect, getCurrentScope, onScopeDispose } from "vue"

/**
 * Like `watch`, for a store or a scope that lives on by itself. The `watch` of Vue belongs
 * to the component that was being set up and keeps it, with its page, as long as it runs.
 *
 * `source` is a ref, a getter or an array of them, and only another value counts as a
 * change, not one inside an object; `flush` is "pre" (once, after the code that made the
 * changes) or "sync". It ends with the scope it began in, or when the returned function
 * is called.
 */
export function lastingWatch(source, changed, { immediate = false, flush = "pre" } = {}) {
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

  function stop() {
    ended = true
    runner.effect.stop()
  }

  const runner = effect(() => void (seen = many ? source.map(read) : read(source)), {
    scheduler: flush === "sync" ? look : later,
  })
  if (getCurrentScope()) onScopeDispose(stop)
  if (immediate) changed(seen, undefined)
  return stop
}
