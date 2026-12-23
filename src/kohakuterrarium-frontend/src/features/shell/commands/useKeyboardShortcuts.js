/**
 * Global keyboard shortcut composable. Called once at app root.
 *
 * Shortcuts:
 *   Ctrl+K                   open the command palette
 *   Ctrl+Shift+> / < / 0     zoom in, out, reset
 *
 * A session handles the keys of its own tabs.
 */

import { onMounted, onUnmounted } from "vue"

import { DEFAULT_DESKTOP_ZOOM, DEFAULT_MOBILE_ZOOM, useThemeStore } from "@/platform/theme/theme"
import { firePaletteOpen } from "@/features/shell/palette/layoutEvents"

export function useKeyboardShortcuts() {
  const theme = useThemeStore()

  function onKeyDown(e) {
    const ctrl = e.ctrlKey || e.metaKey
    if (!ctrl) return

    if (e.key === "k" || e.key === "K") {
      e.preventDefault()
      firePaletteOpen()
      return
    }

    if (e.shiftKey && (e.key === ">" || e.key === ".")) {
      e.preventDefault()
      theme.setZoom(theme.uiZoom + 0.05)
      return
    }

    if (e.shiftKey && (e.key === "<" || e.key === ",")) {
      e.preventDefault()
      theme.setZoom(theme.uiZoom - 0.05)
      return
    }

    if (e.shiftKey && (e.key === ")" || e.key === "0")) {
      e.preventDefault()
      theme.setZoom(theme._isMobile ? DEFAULT_MOBILE_ZOOM : DEFAULT_DESKTOP_ZOOM)
      return
    }
  }

  onMounted(() => {
    if (typeof window === "undefined") return
    window.addEventListener("keydown", onKeyDown)
  })

  onUnmounted(() => {
    if (typeof window === "undefined") return
    window.removeEventListener("keydown", onKeyDown)
  })
}
