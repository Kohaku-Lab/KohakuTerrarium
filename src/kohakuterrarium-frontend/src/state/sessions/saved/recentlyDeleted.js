import { defineStore } from "pinia"
import { computed, ref } from "vue"

import api from "@/platform/api/api"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"

const AT = "/sessions/deleted"

/**
 * The deleted sessions that can still come back, the last one first. `items` are
 * `{ id, name, title, config, deleted_at, until, joined, files, bytes }` with times in seconds, `bytes` what
 * all of them take and `days` how long one is kept; `known` once the server told them.
 */
export const useRecentlyDeletedStore = defineStore("recentlyDeleted", () => {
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
    return data
  }

  async function load() {
    try {
      take((await api.get(AT, { timeout: SLOW_READ_TIMEOUT_MS })).data)
    } catch {
      /* A server without the list shows none. */
    }
  }

  /** Bring back the deletions `ids`; answers with `{ restored, failed }`. */
  async function restore(ids) {
    const { data } = await api.post(`${AT}/restore`, { ids }, { timeout: 0 })
    await load()
    return data
  }

  /** Delete `ids` for good; answers with the titles of those that `failed`. */
  async function end(ids) {
    return take((await api.post(`${AT}/delete`, { ids }, { timeout: 0 })).data).failed
  }

  const keepFor = async (wanted) => void take((await api.put(`${AT}/days`, { days: wanted })).data)

  return { items, bytes, days, known, count, load, restore, end, keepFor }
})
