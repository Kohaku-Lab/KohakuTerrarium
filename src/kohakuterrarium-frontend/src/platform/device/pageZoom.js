/**
 * How much larger or smaller the user made the whole page, and the screen in its terms.
 *
 * The zoom stands on `<html>`, so that dialogs and menus beside `#app` follow it too. The
 * browser tells `innerWidth`, `clientX` and `getBoundingClientRect` in pixels of the
 * screen; what is set as a style counts in pixels of the page. Styles need no thought:
 * the build measures `vh`, `vw`, safe areas and `@media` by the page
 * (`scripts/postcss-page-screen.mjs`).
 */

import { readonly, ref } from "vue"

const zoom = ref(1)
export const pageZoom = readonly(zoom)

export function setPageZoom(value) {
  zoom.value = value
  const { style } = document.documentElement
  style.zoom = value === 1 ? "" : String(value)
  if (value === 1) style.removeProperty("--kt-zoom")
  else style.setProperty("--kt-zoom", String(value))
}

/** Pixels of the screen as pixels of the page. */
export const ownPx = (px) => px / zoom.value

/** The size of the window in pixels of the page. */
export const ownScreen = () => ({
  width: ownPx(window.innerWidth),
  height: ownPx(window.innerHeight),
})

/** What `getBoundingClientRect` gave, in pixels of the page. */
export const ownRect = ({ left, top, right, bottom, width, height }) => ({
  left: ownPx(left),
  top: ownPx(top),
  right: ownPx(right),
  bottom: ownPx(bottom),
  width: ownPx(width),
  height: ownPx(height),
})
