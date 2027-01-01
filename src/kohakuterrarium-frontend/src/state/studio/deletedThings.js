import { defineStore } from "pinia"
import { computed, ref } from "vue"

import api from "@/platform/api/api"

/**
 * What was deleted in Studio and can still come back, the last one first, for Studio and Settings:
 * `items` of `{id, kind, name, title, place, root, deleted_at, until, bytes}`, and `days`, how long one is kept.
 */
export const useDeletedThingsStore = defineStore("studio-deleted", () => {
  const items = ref([])
  const bytes = ref(0)
  const days = ref(0)
  const known = ref(false)
  const count = computed(() => items.value.length)

  function take(data) {
    items.value = data.items
    bytes.value = data.bytes
    days.value = data.days
    known.value = true
  }

  async function load() {
    try {
      take((await api.get("/studio/deleted")).data)
    } catch {
      /* A server without the list shows none. */
    }
  }

  /** `{restored: [{id, kind, name, was, title, root}], failed: [{title, error, said}]}`. */
  async function restore(ids) {
    const { data: done } = await api.post("/studio/deleted/restore", { ids }, { timeout: 0 })
    await load()
    return done
  }

  /** Delete `ids` for good, or all with null; the titles of those that are held. */
  async function end(ids) {
    const { data: left } = await api.post("/studio/deleted/delete", { ids }, { timeout: 0 })
    take(left)
    return left.failed
  }

  return { items, bytes, days, known, count, load, restore, end }
})
