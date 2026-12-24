import { onScopeDispose, ref } from "vue"

import { sessionAPI } from "@/platform/api/api"

// Seconds a search waits for the history to be read before it answers with what is.
const WAIT_SECONDS = 1
// Between two requests to read on: nobody searches yet, or somebody waits.
const IDLE_PAUSE_MS = 1000
const PAUSE_MS = 300

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** How much of the history is read, in percent, or null when all of it is. */
function percentOf(left) {
  return left?.total ? Math.min(99, Math.floor((left.done * 100) / left.total)) : null
}

/**
 * Searches one session's history. What a long session has not read yet is read
 * from `prepare()` on; a search until then shows what it finds so far, and again
 * all of it at the end.
 *
 * @param {() => string} sessionName
 */
export function useHistorySearch(sessionName) {
  const results = ref([])
  const loading = ref(false)
  const error = ref("")
  const searched = ref(false)
  /** Percent of the history the shown results are from; null for all of it. */
  const reading = ref(null)
  // The latest search or reset; everything of an earlier one is dropped.
  let latest = 0

  /** Have the history read while the user has not searched yet. */
  async function prepare() {
    const name = sessionName()
    const mine = latest
    while (name && mine === latest) {
      const left = await sessionAPI.prepareSearch(name).catch(() => null)
      if (!left?.total) return
      await pause(IDLE_PAUSE_MS)
    }
  }

  async function run(params) {
    const name = sessionName()
    if (!params.q || !name) return
    const mine = ++latest
    const ask = () => sessionAPI.searchHistory(name, { ...params, wait: WAIT_SECONDS })
    let answered = false
    loading.value = true
    searched.value = true
    error.value = ""
    reading.value = null
    try {
      for (;;) {
        const data = await ask()
        if (mine !== latest) return
        answered = true
        results.value = data?.results || []
        let left = data?.reading
        reading.value = percentOf(left)
        if (reading.value === null) return
        // Rows on the screen stay where they are until all is read.
        do {
          await pause(PAUSE_MS)
          if (mine !== latest) return
          left = await sessionAPI.prepareSearch(name, WAIT_SECONDS)
          if (mine !== latest) return
          reading.value = percentOf(left) ?? reading.value
        } while (left?.total && results.value.length)
      }
    } catch (err) {
      if (mine !== latest) return
      reading.value = null
      error.value = err?.response?.data?.detail || err?.message || String(err)
      if (!answered) results.value = []
    } finally {
      if (mine === latest) loading.value = false
    }
  }

  function reset() {
    latest++
    loading.value = false
    results.value = []
    searched.value = false
    error.value = ""
    reading.value = null
  }

  onScopeDispose(() => latest++)

  return { results, loading, error, searched, reading, prepare, run, reset }
}
