/**
 * Reads a list of saved sessions again now and then as long as one of its `rows` is a
 * session that the server is still bringing back after a restart. One that is back is in
 * the open list at once; this finds those that did not come back.
 */

import { computed, onBeforeUnmount, watch } from "vue"

const AGAIN_MS = 15000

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
