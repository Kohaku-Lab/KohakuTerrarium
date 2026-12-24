import { nextTick, onMounted, watch } from "vue"

import { useLayer } from "@/design/layer/useLayer"

export function contextMenuAnchor(event) {
  const { clientX: x, clientY: y, detail, pointerType } = event ?? {}
  if (Number.isFinite(x) && Number.isFinite(y) && (x !== 0 || y !== 0 || detail || pointerType)) {
    return { x, y }
  }
  const rect = event?.currentTarget?.getBoundingClientRect?.()
  if (rect?.width > 0 && rect.height > 0)
    return { x: rect.left + Math.min(24, rect.width / 2), y: rect.bottom }
  return { x: 0, y: 0 }
}

export function buttonMenuAnchor(event, { align = "end", offset = 4 } = {}) {
  const rect = event?.currentTarget?.getBoundingClientRect?.()
  if (rect && (rect.width > 0 || rect.height > 0)) {
    return {
      x: align === "end" ? rect.right : rect.left,
      y: rect.bottom + offset,
      flipY: rect.top - offset,
      align,
    }
  }
  return { ...contextMenuAnchor(event), align }
}

function backdropScale(rendered, layout, zoom) {
  if (rendered > 0 && layout > 0 && Math.abs(rendered / zoom - layout) > 1) return rendered / layout
  return zoom
}

const isMenu = (el) => el.getAttribute("role") === "menu"

/** Keeps the element `menuEl` in view at `anchor()`, and the keys in it (`useLayer`). */
export function useFloatingMenu({
  backdropEl,
  menuEl,
  anchor,
  onClose,
  gap = 4,
  active = () => Boolean(anchor()),
}) {
  function updatePosition() {
    const a = anchor()
    const backdrop = backdropEl.value
    const menu = menuEl.value
    if (!active() || !a || !backdrop || !menu) return
    const bounds = backdrop.getBoundingClientRect()
    const zoom =
      [backdrop.currentCSSZoom, Number.parseFloat(document.documentElement.style.zoom)].find(
        (value) => Number.isFinite(value) && value > 0,
      ) ?? 1
    const scaleX = backdropScale(bounds.width, backdrop.offsetWidth, zoom)
    const scaleY = backdropScale(bounds.height, backdrop.offsetHeight, zoom)
    const viewportW = backdrop.clientWidth || window.innerWidth / scaleX
    const viewportH = backdrop.clientHeight || window.innerHeight / scaleY
    const menuRect = menu.getBoundingClientRect()
    const menuW = menuRect.width / scaleX || menu.offsetWidth
    const menuH = menuRect.height / scaleY || menu.offsetHeight
    const x = (a.x - bounds.left) / scaleX
    const y = (a.y - bounds.top) / scaleY
    const flipY = ((a.flipY ?? a.y) - bounds.top) / scaleY
    const left = Math.max(gap, Math.min(a.align === "end" ? x - menuW : x, viewportW - menuW - gap))
    const top = Math.max(
      gap,
      Math.min(y + menuH > viewportH - gap ? flipY - menuH : y, viewportH - menuH - gap),
    )
    menu.style.left = `${left}px`
    menu.style.top = `${top}px`
  }

  watch(
    () => {
      const a = anchor()
      return [a?.x, a?.y, a?.flipY, a?.align]
    },
    updatePosition,
    { flush: "post" },
  )

  function trackMenu([open, menu, backdrop], _, onCleanup) {
    if (!open || !menu || !backdrop) return
    updatePosition()
    nextTick(updatePosition)
    window.addEventListener("resize", updatePosition)
    const observer =
      typeof ResizeObserver !== "undefined" ? new ResizeObserver(updatePosition) : null
    observer?.observe(menu, { box: "border-box" })
    observer?.observe(backdrop)
    onCleanup(() => {
      observer?.disconnect()
      window.removeEventListener("resize", updatePosition)
    })
  }

  useLayer(menuEl, { close: onClose, menu: isMenu, active })
  onMounted(() =>
    watch([active, menuEl, backdropEl], trackMenu, { flush: "sync", immediate: true }),
  )

  return { updatePosition }
}
