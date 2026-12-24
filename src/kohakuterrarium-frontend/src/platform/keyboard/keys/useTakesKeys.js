import { onBeforeUnmount, onMounted, ref } from "vue"

import { letGoOf } from "@/platform/keyboard/keys/letGo"

/**
 * For what takes every key for itself. `frame` is where Tab stops: Enter there calls `take`,
 * which moves the focus to what reads the keys, and Ctrl and Alt bring it back to the frame.
 * `told` is true while the keys were given that way, to say how to get them back.
 */
export function useTakesKeys({ area, frame, take }) {
  const told = ref(false)
  let stop = null

  function onFrameKey(event) {
    if (event.key !== "Enter" && event.key !== " ") return
    event.preventDefault()
    take()
    told.value = true
  }
  const onLeave = () => (told.value = false)

  onMounted(() => {
    const el = area.value
    const end = letGoOf(el, () => frame.value?.focus())
    el.addEventListener("focusout", onLeave)
    stop = () => {
      end()
      el.removeEventListener("focusout", onLeave)
    }
  })
  onBeforeUnmount(() => stop?.())
  return { told, onFrameKey }
}
