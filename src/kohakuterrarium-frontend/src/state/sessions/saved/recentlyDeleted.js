import { defineStore } from "pinia"
import { computed, ref } from "vue"

import api from "@/platform/api/api"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"

const AT = "/sessions/deleted"
const PAGE = 100

/**
 * The deleted sessions that can still come back, the last one first. `items` are
 * `{ id, name, title, config, deleted_at, until, joined, files, bytes }` with times in seconds, `bytes` what
 * all of them take, `count` how many there are and `days` how long one is kept; `known` once the server
 * told them. `items` has the first ones, and more after `more` or `loadAll`.
 */
export const useRecentlyDeletedStore = defineStore("recentlyDeleted", () => {
  const items = ref([])
  const bytes = ref(0)
  const days = ref(0)
  const known = ref(false)
  const count = ref(0)
  const hasMore = computed(() => items.value.length < count.value)

  function take(data) {
    items.value = data.items
    count.value = data.total ?? data.items.length
    bytes.value = data.bytes
    days.value = data.days
    known.value = true
    return data
  }

  /** Read the first `limit`, else as many as are here. */
  async function load(limit = 0) {
    // It is given to hooks, which pass what they like.
    const wanted = Number.isInteger(limit) && limit > 0 ? limit : items.value.length
    const params = { limit: Math.max(PAGE, wanted) }
    try {
      take((await api.get(AT, { params, timeout: SLOW_READ_TIMEOUT_MS })).data)
    } catch {
      /* A server without the list shows none. */
    }
  }

  const more = () => load(items.value.length + PAGE)
  const loadAll = () => (hasMore.value ? load(count.value) : undefined)

  /** Bring back the deletions `ids`; answers with `{ restored, failed }`. */
  async function restore(ids) {
    const { data } = await api.post(`${AT}/restore`, { ids }, { timeout: 0 })
    await load()
    return data
  }

  /** Delete `ids` for good, or all with null; answers with the titles of those that `failed`. */
  async function end(ids) {
    const { failed } = (await api.post(`${AT}/delete`, { ids }, { timeout: 0 })).data
    await load()
    return failed
  }

  async function keepFor(wanted) {
    take((await api.put(`${AT}/days`, { days: wanted })).data)
  }

  return {
    items,
    bytes,
    days,
    known,
    count,
    hasMore,
    load,
    more,
    loadAll,
    restore,
    end,
    keepFor,
  }
})
