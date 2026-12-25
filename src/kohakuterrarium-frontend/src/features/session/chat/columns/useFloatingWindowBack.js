import { computed, ref, watch } from "vue"

import { useWindowBack } from "@/platform/navigation/windowBack"

/**
 * Let Back close the window that floats over the conversation before it leaves the page. A window
 * left open on a page that Back returns to is no step any more, so Forward still leads on from there.
 */
export function useFloatingWindowBack(ctx) {
  const left = ref(false)
  watch(ctx.widget, () => (left.value = false))
  watch(ctx.focused, (here) => {
    if (!here) left.value = true
  })
  useWindowBack(
    ctx.closeWidget,
    computed(() => !!ctx.widget.value && !left.value && !ctx.phone.value),
  )
}
