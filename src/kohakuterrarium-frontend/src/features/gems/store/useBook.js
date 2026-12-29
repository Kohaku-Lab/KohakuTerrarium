/** The shared book about the user, asked for again while something shows it. */

import { onBeforeUnmount, onMounted, ref } from "vue"

import { bookAPI } from "@/state/gems/book"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 15000

export function useBook() {
  const pages = ref([])
  // Whether this server has the book.
  const there = ref(false)
  const error = ref("")

  async function load() {
    try {
      pages.value = (await bookAPI.read()).pages
      there.value = true
    } catch (err) {
      if ([404, 405].includes(err?.response?.status)) there.value = false
      return false
    }
    return true
  }

  /** Do `request`; its answer, or null when it failed. `{newer}` is the line as it stands now when somebody else changed it. */
  async function act(request) {
    error.value = ""
    try {
      const answer = (await request) ?? {}
      await load()
      return answer
    } catch (err) {
      const newer = err?.response?.status === 409 && err.response.data?.detail
      if (newer?.text) return { newer }
      error.value = apiErrorDetail(err)
      return null
    }
  }

  const poll = createChangePoller("book", load, LOOK_MS, { immediate: true })
  onMounted(() => poll.start())
  onBeforeUnmount(() => poll.stop())
  return { pages, there, error, act }
}
