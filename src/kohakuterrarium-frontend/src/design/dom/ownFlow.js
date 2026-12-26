/**
 * Vue Flow under the size the user gave the page (`platform/device/pageZoom.js`).
 *
 * Vue Flow takes a place on the screen for one of its canvas, so its element stands without
 * the zoom of the page and its own zoom holds both. Here `viewport`, `getViewport` and
 * `setViewport` are in pixels of the page, as everything KT draws around it.
 */

import { computed } from "vue"
import { useVueFlow } from "@vue-flow/core"

import { pageZoom } from "@/platform/device/pageZoom"

const times = ({ x, y, zoom }, by) => ({ x: x * by, y: y * by, zoom: zoom * by })

export function useOwnFlow(id) {
  const flow = useVueFlow(id)
  return {
    ...flow,
    viewport: computed(() => times(flow.viewport.value, 1 / pageZoom.value)),
    getViewport: () => times(flow.getViewport(), 1 / pageZoom.value),
    setViewport: (viewport, how) => flow.setViewport(times(viewport, pageZoom.value), how),
  }
}
