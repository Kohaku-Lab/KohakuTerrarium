/**
 * Whether the open columns of the Workspace fit side by side at their smallest
 * widths. `open()` gives `{files, chat}`; a closed one keeps only its strip.
 */

import { computed, onBeforeUnmount, onMounted, ref } from "vue"

// In rem, as the classes of the columns have them.
const FILES = 10
const EDITOR = 18
const CHAT = 20
const STRIP = 2

export function useColumnRoom(host, open) {
  // Nothing measured yet counts as room.
  const room = ref(Infinity)
  let observer = null

  function measure() {
    const width = host.value?.clientWidth
    if (!width) return
    room.value = width / (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16)
  }

  onMounted(() => {
    measure()
    if (typeof ResizeObserver === "undefined") return
    observer = new ResizeObserver(measure)
    observer.observe(host.value)
  })
  onBeforeUnmount(() => observer?.disconnect())

  return computed(() => {
    const { files, chat } = open()
    return room.value >= EDITOR + (files ? FILES : STRIP) + (chat ? CHAT : STRIP)
  })
}
