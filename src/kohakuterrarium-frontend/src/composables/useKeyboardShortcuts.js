/**
 * Global keyboard shortcut composable. Called once at app root.
 *
 * Shortcuts:
 *   Ctrl+K                   open the command palette
 *   Ctrl+Shift+> / < / 0     zoom in, out, reset
 *   Ctrl+1..6                switch to the corresponding preset (v1 shell)
 *   Ctrl+Shift+L             edit the layout (v1 shell)
 *
 * The preset keys are ignored while an editable element is focused. The v2
 * session shell handles the keys of its own tabs.
 */

import { onMounted, onUnmounted } from "vue"

import { useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { activeLayoutStore } from "@/composables/useActiveLayout"
import { useLayoutStore } from "@/stores/layout"
import { DEFAULT_DESKTOP_ZOOM, DEFAULT_MOBILE_ZOOM, useThemeStore } from "@/stores/theme"
import { fireLayoutEditRequested, firePaletteOpen } from "@/utils/layoutEvents"

const PRESET_ORDER = ["chat-focus", "workspace", "multi-creature", "canvas", "debug", "settings"]

function _isEditable(el) {
  if (!el) return false
  if (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT") {
    return true
  }
  if (el.isContentEditable) return true
  return false
}

export function useKeyboardShortcuts() {
  const layout = useLayoutStore()
  const theme = useThemeStore()
  const { isV2 } = useUiVersion()

  function onKeyDown(e) {
    const ctrl = e.ctrlKey || e.metaKey
    if (!ctrl) return

    const editable = _isEditable(e.target)

    if (e.key === "k" || e.key === "K") {
      e.preventDefault()
      firePaletteOpen()
      return
    }

    if (!isV2.value && e.shiftKey && (e.key === "l" || e.key === "L")) {
      e.preventDefault()
      fireLayoutEditRequested()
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

    if (!isV2.value && !e.shiftKey && !editable && !e.defaultPrevented) {
      const idx = Number(e.key) - 1
      if (idx >= 0 && idx < PRESET_ORDER.length) {
        const id = PRESET_ORDER[idx]
        if (layout.allPresets[id]) {
          e.preventDefault()
          activeLayoutStore().switchPreset(id)
        }
      }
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
