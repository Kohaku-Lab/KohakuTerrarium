import { computed } from "vue"

const same = (one, other) => Object.keys(other).every((name) => one[name] === other[name])

/**
 * The drawn rows of one list. `row(key, message, context)` gives the vnode of a row and
 * gives the same one, which Vue passes over, until the message, the context or something
 * reactive that `draw` read changes. `drawn()` ends a drawing: rows not asked for in it
 * are forgotten.
 */
export function keptRows(draw) {
  let kept = new Map()
  let next = new Map()

  function row(key, message, context) {
    const from = { message, ...context }
    let one = kept.get(key)
    if (!one || !same(one.from, from)) {
      const vnode = computed(() => {
        const made = draw(key, message, context)
        // What `v-memo` marks its vnodes with: it is mounted itself, not a copy of it.
        made.memo = []
        return made
      })
      one = { from, vnode }
    }
    next.set(key, one)
    return one.vnode.value
  }

  function drawn() {
    kept = next
    next = new Map()
  }

  return { row, drawn }
}
