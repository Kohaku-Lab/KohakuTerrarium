import { computed } from "vue"

import { ownPx } from "@/platform/device/pageZoom"
import { useShellKind } from "@/platform/device/useShellKind"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"

const HEADER_MIN = 260

/**
 * Whether the keyboard leaves so little height that all of it goes to the page and
 * none to its header: a phone on its side has about 170 px above it, and one with a page
 * twice as large not much more.
 */
export function useCramped() {
  const { compact } = useShellKind()
  const { isOpen, visible } = useSoftKeyboard()
  return computed(() => compact.value && isOpen.value && ownPx(visible.value) < HEADER_MIN)
}
