import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { deletedAPI } from "@/features/studio/store/api"

/** What was deleted in Studio and can still come back, the last one first; `days` is how long one is kept. */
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
      take(await deletedAPI.list())
    } catch {
      /* A server without the list shows none. */
    }
  }

  async function restore(ids) {
    const done = await deletedAPI.restore(ids)
    await load()
    return done
  }

  /** Delete `ids` for good, or all with null; the titles of those that are held. */
  async function end(ids) {
    const left = await deletedAPI.end(ids)
    take(left)
    return left.failed
  }

  return { items, bytes, days, known, count, load, restore, end }
})
