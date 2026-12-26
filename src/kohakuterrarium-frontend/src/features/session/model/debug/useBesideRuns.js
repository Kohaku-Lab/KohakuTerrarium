import { onScopeDispose, ref, shallowRef, watch } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { besideRuns } from "@/state/sessions/saved/besideRuns"

const PAGE = 1000
const READ_EVERY_MS = 5000

/**
 * What agents of plugins did beside the creatures of a session, read while `isShown()`:
 * `runs`, newest first, and the recorded `events` of the one that is `chosen` ("" for none).
 */
export function useBesideRuns(sessionId, isShown) {
  const runs = shallowRef([])
  const chosen = ref("")
  const events = shallowRef([])
  const error = ref("")
  let reading = 0
  let timer = null

  async function readEvents(id, agent, isCurrent) {
    for (;;) {
      const cursor = events.value.at(-1)?.event_id ?? null
      const page = await sessionAPI.getEvents(id, { agent, limit: PAGE, cursor })
      if (!isCurrent()) return
      if (page.events.length) events.value = [...events.value, ...page.events]
      if (page.next_cursor == null) return
    }
  }

  async function read() {
    const id = sessionId.value
    if (!id || !isShown()) return
    const mine = ++reading
    const isCurrent = () => mine === reading
    try {
      const tree = await sessionAPI.getTree(id)
      if (!isCurrent()) return
      runs.value = besideRuns(tree).reverse()
      if (chosen.value) await readEvents(id, chosen.value, isCurrent)
      if (!isCurrent()) return
      error.value = ""
    } catch (err) {
      if (!isCurrent()) return
      error.value = apiErrorDetail(err)
    }
    timer = setTimeout(read, READ_EVERY_MS)
  }

  function stop() {
    reading += 1
    clearTimeout(timer)
  }

  watch(sessionId, () => {
    runs.value = []
    chosen.value = ""
  })
  watch(
    [sessionId, isShown, chosen],
    ([, , agent], [, , before] = []) => {
      stop()
      if (agent !== before) events.value = []
      read()
    },
    { immediate: true },
  )
  onScopeDispose(stop)

  return { runs, chosen, events, error }
}
