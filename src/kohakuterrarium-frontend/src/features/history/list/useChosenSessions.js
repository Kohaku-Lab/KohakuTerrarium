import { computed, ref, watch } from "vue"

import { knownBy } from "@/features/history/list/historyRows"
import { MARKS, markEntries } from "@/features/history/list/markEntries"
import { loadPart } from "@/platform/pageVersion/lazyView"

/**
 * Several rows of the History list chosen to be deleted, pinned or put away in one go. `choosing`
 * says whether rows are chosen instead of opened. A row stays chosen when the list `rows()` shows
 * another page or search. `read(gone)` reads the list again without the rows that are `gone`;
 * `setMarks(rows, changes)` marks them and resolves to whether that was taken.
 */
export function useChosenSessions(t, rows, read, setMarks) {
  const choosing = ref(false)
  const kept = ref(new Map())
  /** `{ done, total }` while the chosen ones are deleted, else null. */
  const deleting = ref(null)
  const chosen = computed(() => [...kept.value.values()])
  const isChosen = (row) => kept.value.has(row.key)
  const all = computed(() => rows().length > 0 && rows().every(isChosen))
  let last = ""

  watch(choosing, () => {
    kept.value = new Map()
    last = ""
  })

  function mark(some, wanted) {
    const next = new Map(kept.value)
    for (const row of some) wanted ? next.set(row.key, row) : next.delete(row.key)
    kept.value = next
  }

  /** Choose `row` or drop it; with `through` the same for every row since the last one. */
  function toggle(row, through = false) {
    const wanted = !isChosen(row)
    const place = (key) => rows().findIndex((one) => one.key === key)
    const ends = [place(last), place(row.key)].sort((a, b) => a - b)
    mark(through && ends[0] >= 0 ? rows().slice(ends[0], ends[1] + 1) : [row], wanted)
    last = row.key
  }

  /** The marks to set on the chosen ones, or to take off when all have them. */
  const marking = computed(() =>
    markEntries({
      pinned: chosen.value.length > 0 && chosen.value.every((row) => row.pinned),
      hidden: chosen.value.length > 0 && chosen.value.every((row) => row.hidden),
      live: chosen.value.length > 0 && chosen.value.every((row) => row.live),
    }),
  )

  async function setMark(id) {
    if (deleting.value || !chosen.value.length) return
    if (await setMarks(chosen.value, MARKS[id])) choosing.value = false
  }

  const toggleAll = () => mark(rows(), !all.value)

  /** Delete the chosen ones after one question; those that could not be stay chosen. */
  async function remove() {
    if (deleting.value || !chosen.value.length) return
    const { deleteSessions } = await loadPart(
      () => import("@/features/history/list/deletion/deleteSession"),
    )
    const asked = chosen.value
    const left = await deleteSessions(
      t,
      asked.map((row) => ({ name: row.key, label: knownBy(row), live: Boolean(row.live) })),
      (step) => (deleting.value = step),
    )
    if (!left) return
    const gone = asked.filter((row) => !left.includes(row.key))
    mark(gone, false)
    if (!left.length) choosing.value = false
    await read(gone)
  }

  return {
    choosing,
    chosen,
    all,
    deleting,
    isChosen,
    toggle,
    toggleAll,
    marking,
    setMark,
    remove,
  }
}
