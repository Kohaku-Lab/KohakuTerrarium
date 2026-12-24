/**
 * Reads a list of saved sessions again every few seconds as long as one of its `rows`
 * is a session that the server is still bringing back after a restart.
 */

import { computed, onBeforeUnmount, watch } from "vue"

const AGAIN_MS = 2500

export function useComingBack(rows, read) {
  const waits = computed(() => rows.value.some((row) => row.status === "coming"))
  let timer = null
  let gone = false

  function next() {
    clearTimeout(timer)
    if (gone || !waits.value) return
    timer = setTimeout(async () => {
      await read()
      next()
    }, AGAIN_MS)
  }

  watch(waits, next)
  onBeforeUnmount(() => {
    gone = true
    clearTimeout(timer)
  })
}
