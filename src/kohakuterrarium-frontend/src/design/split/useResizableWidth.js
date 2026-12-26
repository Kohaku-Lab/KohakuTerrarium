/**
 * A panel width the user drags with a grip, kept within [min, max] and
 * remembered under `key`. `edge` is the side of the panel the grip sits on:
 * "right" grows the panel as the pointer moves right, "left" as it moves
 * left. `reset` restores `initial`. `grip` holds the attributes and listeners of the grip.
 */

import { computed, onBeforeUnmount, ref } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import { sideGrip } from "@/design/split/gripKeys"
import { ownPx } from "@/platform/device/pageZoom"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

export function useResizableWidth({ key, min, max, initial, edge = "right" }) {
  const clamp = (v) => Math.max(min, Math.min(max, v))
  const width = ref(clamp(Number(getHybridPrefSync(key)) || initial))
  const dragging = ref(false)
  let letGo = () => {}

  function save() {
    setHybridPref(key, String(Math.round(width.value)))
  }

  function reset() {
    width.value = clamp(initial)
    save()
  }

  /** Pointer-down handler for a grip whose parent element is the panel. */
  function startDrag(e) {
    const rect = e.currentTarget.parentElement.getBoundingClientRect()
    e.preventDefault()
    dragging.value = true
    letGo = holdPointer(e, {
      move(ev) {
        width.value = clamp(
          ownPx(edge === "left" ? rect.right - ev.clientX : ev.clientX - rect.left),
        )
      },
      end() {
        dragging.value = false
        save()
      },
    })
  }

  onBeforeUnmount(() => letGo())

  function set(size) {
    width.value = clamp(size)
    save()
  }
  const grip = computed(() => ({
    ...sideGrip({ now: width.value, min, max, grows: edge, set, reset }),
    onPointerdown: startDrag,
    onDblclick: reset,
  }))

  return { width, dragging, startDrag, reset, grip }
}
