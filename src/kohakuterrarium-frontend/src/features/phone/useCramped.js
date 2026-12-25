import { computed } from "vue"

import { useShellKind } from "@/platform/device/useShellKind"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"

const UPRIGHT_MAX = 480

/**
 * Whether the keyboard leaves so little height that all of it goes to the page and
 * none to its header: a phone on its side has about 170 px above it.
 */
export function useCramped() {
  const { compact, width } = useShellKind()
  const { isOpen } = useSoftKeyboard()
  return computed(() => compact.value && isOpen.value && width.value > UPRIGHT_MAX)
}
