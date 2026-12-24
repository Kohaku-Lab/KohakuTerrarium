import { computed, ref } from "vue"

/**
 * Rows of the History that are picked to do one thing with all of them. `shown` gives
 * the rows on the screen in their order; a row stays picked when another page or
 * search is shown. `start` begins, with a row or without one, and `stop` ends it.
 */
export function useChosenRows(shown) {
  const choosing = ref(false)
  const chosen = ref(new Map())
  let last = ""

  const isChosen = (row) => chosen.value.has(row.key)
  const allShown = computed(() => shown().length > 0 && shown().every(isChosen))

  function mark(rows, wanted) {
    const next = new Map(chosen.value)
    for (const row of rows) wanted ? next.set(row.key, row) : next.delete(row.key)
    chosen.value = next
  }

  function start(row = null) {
    chosen.value = new Map(row ? [[row.key, row]] : [])
    last = row?.key || ""
    choosing.value = true
  }

  function stop() {
    choosing.value = false
    chosen.value = new Map()
  }

  /** Pick `row` or drop it; with `through` the same for every row since the last one. */
  function toggle(row, through = false) {
    const wanted = !isChosen(row)
    const rows = shown()
    const from = through ? rows.findIndex((one) => one.key === last) : -1
    const to = rows.findIndex((one) => one.key === row.key)
    mark(from < 0 ? [row] : rows.slice(Math.min(from, to), Math.max(from, to) + 1), wanted)
    last = row.key
  }

  const toggleAll = () => mark(shown(), !allShown.value)

  /** Keep only the rows with these keys. */
  function keep(keys) {
    chosen.value = new Map([...chosen.value].filter(([key]) => keys.includes(key)))
    if (!chosen.value.size) stop()
  }

  return { choosing, chosen, isChosen, allShown, start, stop, toggle, toggleAll, keep }
}
