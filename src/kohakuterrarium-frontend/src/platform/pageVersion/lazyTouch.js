/** Views of touch screens: a desktop does not load them ahead. */

import { useShellKind } from "@/platform/device/useShellKind"
import { lazyView } from "@/platform/pageVersion/lazyView"

export const isTouch = () => useShellKind().compact.value

export const lazyTouch = (loader, options = {}) =>
  lazyView(loader, { prefetch: isTouch, ...options })
