import { onScopeDispose, ref } from "vue"

import { sessionAPI } from "@/platform/api/api"

// Seconds a search waits for the history to be read before it answers with what is.
const WAIT_SECONDS = 1
// Seconds of one request to read on; a saved session is opened anew for each.
const READ_SECONDS = 3
// Between two requests to read on: nobody searches yet, or somebody waits.
const IDLE_PAUSE_MS = 1000
const PAUSE_MS = 300
// A model may need minutes: it is asked for less and less often, at least this often.
const MODEL_PAUSE_MS = 8000

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** How much of the history is read, in percent, or null when all of it is. */
function percentOf(left) {
  return left?.total ? Math.min(99, Math.floor((left.done * 100) / left.total)) : null
}

// How the server says that the model for meaning cannot be used (session/search/results.py).
const WORDS_ONLY = "Embedding unavailable; using keyword search: "

/** Why a search went by words only, "" when its `warning` says nothing of it. */
function whyWordsOnly(warning) {
  const [, why = ""] = (warning || "").split(WORDS_ONLY)
  return why.trim()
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
  /** Percent of the history the search by meaning has seen; null when it has all. */
  const meaning = ref(null)
  /** Why the search went by words only; "" when it did not have to. */
  const wordsOnly = ref("")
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
    let modelPause = IDLE_PAUSE_MS
    loading.value = true
    searched.value = true
    error.value = ""
    reading.value = meaning.value = null
    wordsOnly.value = ""
    try {
      for (;;) {
        const data = await ask()
        if (mine !== latest) return
        const waits = meaning.value !== null
        wordsOnly.value = whyWordsOnly(data?.warning)
        meaning.value = percentOf(data?.meaning)
        // What is found by words stays on the screen until the rest is there too.
        if (!waits || meaning.value === null) results.value = data?.results || []
        answered = true
        let left = data?.reading
        reading.value = percentOf(left)
        if (meaning.value !== null) {
          // The search by words is over; another one may start.
          loading.value = false
          await pause(modelPause)
          if (mine !== latest) return
          modelPause = Math.min(modelPause * 2, MODEL_PAUSE_MS)
          continue
        }
        if (reading.value === null) return
        // Rows on the screen stay where they are until all is read.
        do {
          await pause(PAUSE_MS)
          if (mine !== latest) return
          left = await sessionAPI.prepareSearch(name, READ_SECONDS)
          if (mine !== latest) return
          reading.value = percentOf(left) ?? reading.value
        } while (left?.total && results.value.length)
      }
    } catch (err) {
      if (mine !== latest) return
      reading.value = meaning.value = null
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
    error.value = wordsOnly.value = ""
    reading.value = meaning.value = null
  }

  onScopeDispose(() => latest++)

  return { results, loading, error, searched, reading, meaning, wordsOnly, prepare, run, reset }
}
