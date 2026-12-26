import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { ownPx } from "@/platform/device/pageZoom"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"

const SIDEWAYS_MIN = 560
const FLAT_MAX = 480
const STRIP_MIN = 400
const HEAD_MIN = 320

/**
 * How much room a phone session has: `sideways` when the phone lies
 * on its side, `strip` whether there is height for the strip over the
 * composer, `tight` when a question may take only one line, and `low`
 * when the keyboard leaves no height for a head, as on an enlarged page.
 */
export function useSessionRoom() {
  const keyboard = useSoftKeyboard()
  const size = ref({ width: window.innerWidth, height: window.innerHeight })
  const measure = () => (size.value = { width: window.innerWidth, height: window.innerHeight })
  onMounted(() => window.addEventListener("resize", measure))
  onBeforeUnmount(() => window.removeEventListener("resize", measure))

  const visible = computed(() => ownPx(size.value.height - keyboard.covered.value))
  const sideways = computed(
    () => ownPx(size.value.width) >= SIDEWAYS_MIN && visible.value <= FLAT_MAX,
  )
  return {
    keyboard: keyboard.isOpen,
    sideways,
    strip: computed(() => !sideways.value && visible.value >= STRIP_MIN),
    low: computed(() => keyboard.isOpen.value && visible.value < HEAD_MIN),
    tight: computed(() => keyboard.isOpen.value || visible.value <= FLAT_MAX),
  }
}
