/**
 * Tell creatures the script errors of their pages while the user has them open.
 * A creature reads them with its next request, each once. One reporter serves
 * all places of a session that show a page.
 */

import { ref } from "vue"

import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

const GATHER_MS = 400
const MAX_ERRORS = 5

export function createPageErrors() {
  // Page id -> the document whose errors its creature knows.
  const known = ref({})
  // Page id -> {at, seen, gathered, timer} of the document that fails.
  const pages = new Map()

  async function send(id) {
    const page = pages.get(id)
    clearTimeout(page.timer)
    page.timer = null
    const { at, seen } = page
    const errors = page.gathered.splice(0)
    try {
      if (await pearlsAPI.failed(at.scope, id, at.versionId, errors))
        known.value = { ...known.value, [id]: at.document }
    } catch {
      // The same error is sent again when the page meets it once more.
      seen.clear()
    }
  }

  function failed(id, at, { message, line, sent }) {
    let page = pages.get(id)
    if (page?.at.document !== at.document) {
      if (page?.timer) send(id)
      page = { at, seen: new Set(), gathered: [], timer: null }
      pages.set(id, page)
    }
    const key = `${line}:${message}`
    if (page.seen.has(key) || page.seen.size >= MAX_ERRORS) return
    page.seen.add(key)
    if (sent) {
      known.value = { ...known.value, [id]: at.document }
      return
    }
    page.gathered.push({ message, line })
    page.timer ||= setTimeout(send, GATHER_MS, id)
  }

  return {
    /**
     * The errors of the page `id`. `running()` is what runs in its place now:
     * `{scope, versionId, document}`, or null when nothing is to be told.
     */
    of: (id, running) => ({
      failed(error) {
        const at = running()
        if (at) failed(id, at, error)
      },
      told() {
        const at = running()
        return !!at && known.value[id] === at.document
      },
    }),
    /** Send what is gathered now. */
    flush() {
      for (const [id, page] of pages) if (page.timer) send(id)
    },
  }
}
