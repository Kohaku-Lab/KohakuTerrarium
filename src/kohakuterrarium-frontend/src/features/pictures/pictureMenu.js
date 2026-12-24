/**
 * The right-click menu of a picture in a desktop shell. A browser has its own menu for
 * pictures, and so has the long press on a phone.
 */

import { h, render } from "vue"

import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { loadPart } from "@/platform/pageVersion/lazyView"

/** The picture at `target`: an image that is no part of KT's own look, or a canvas marked as one. */
function pictureAt(target) {
  const element = target?.closest?.("img, canvas[data-kt-picture]")
  if (!element || element.closest("[data-kt-decor]")) return null
  return element.tagName === "CANVAS" || element.currentSrc || element.src ? element : null
}

let host = null

function close() {
  if (!host) return
  render(null, host)
  host.remove()
  host = null
}

async function open(picture, anchor) {
  const { default: PictureMenu } = await loadPart(() => import("./PictureMenu.vue"))
  close()
  host = document.body.appendChild(document.createElement("div"))
  render(h(PictureMenu, { picture, anchor, onClose: close }), host)
}

/** Offer the menu on every picture below `root`. Returns the function that takes it away. */
export function installPictureMenu(root = document) {
  const onContextMenu = (event) => {
    const picture = hasDesktopHost() && pictureAt(event.target)
    if (!picture) return
    event.preventDefault()
    event.stopPropagation()
    void open(picture, { x: event.clientX, y: event.clientY }).catch(() => {})
  }
  root.addEventListener("contextmenu", onContextMenu, true)
  return () => {
    root.removeEventListener("contextmenu", onContextMenu, true)
    close()
  }
}
