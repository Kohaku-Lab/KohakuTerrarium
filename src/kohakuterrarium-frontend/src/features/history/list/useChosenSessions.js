import { computed, ref, watch } from "vue"

import { MARKS, markEntries } from "@/features/history/list/markEntries"
import { loadPart } from "@/platform/pageVersion/lazyView"

/**
 * Several rows of the History list chosen to be deleted, pinned or put away in one go. `choosing` says whether
 * rows are chosen instead of opened; those that leave the list `rows()` are no longer chosen.
 * `read(gone)` reads the list again without the rows that are `gone`; `mark(rows, changes)`
 * sets their marks and resolves to whether that was taken.
 */
export function useChosenSessions(t, rows, read, mark) {
  const choosing = ref(false)
  const keys = ref(new Set())
  /** `{ done, total }` while the chosen ones are deleted, else null. */
  const deleting = ref(null)
  const chosen = computed(() => rows().filter((row) => keys.value.has(row.key)))
  const all = computed(() => rows().length > 0 && chosen.value.length === rows().length)

  watch(choosing, () => (keys.value = new Set()))
  watch(
    () => rows().map((row) => row.key),
    (now) => {
      keys.value = new Set(now.filter((key) => keys.value.has(key)))
    },
  )

  function toggle(row) {
    const next = new Set(keys.value)
    if (!next.delete(row.key)) next.add(row.key)
    keys.value = next
  }

  function toggleAll() {
    keys.value = new Set(all.value ? [] : rows().map((row) => row.key))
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
    if (await mark(chosen.value, MARKS[id])) choosing.value = false
  }

  async function remove() {
    if (deleting.value || !chosen.value.length) return
    const { deleteSessions } = await loadPart(
      () => import("@/features/history/list/deletion/deleteSessions"),
    )
    // Each deleted one leaves the list at once.
    const asked = chosen.value
    try {
      const left = await deleteSessions(t, asked, (step) => (deleting.value = step))
      if (left === null) return
      await read(asked.filter((row) => !left.includes(row)))
      if (!left.length) choosing.value = false
    } finally {
      deleting.value = null
    }
  }

  return {
    choosing,
    chosen,
    all,
    deleting,
    isChosen: (row) => keys.value.has(row.key),
    toggle,
    toggleAll,
    marking,
    setMark,
    remove,
  }
}
