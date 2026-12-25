import { openLayer } from "@/platform/keyboard/focus/layers"
import { wholePicture } from "@/platform/links/smallPicture"
import { windowOpened } from "@/platform/navigation/windowBack"
import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"
import { ownSizeOf, pictureZoom } from "@/platform/links/pictureZoom"

const LIGHTBOX_ATTR = "data-kt-image-lightbox"
const DRAWING_PAD = 16

function label(key) {
  let locale = "en"
  try {
    locale = useLocaleStore().locale || "en"
  } catch {
    locale = "en"
  }
  return translate(locale, key)
}

const isDrawing = (url) => /^data:image\/svg|\.svg$/i.test(url.split(/[?#]/)[0])

function fileName(url) {
  if (/^(?:data|blob):/i.test(url)) return "image"
  try {
    const path = new URL(url, window.location.href).pathname
    return decodeURIComponent(path.split("/").pop() || "") || "image"
  } catch {
    return "image"
  }
}

function button(text, style) {
  const el = document.createElement("button")
  el.type = "button"
  el.textContent = text
  el.style.cssText =
    "min-height:44px;padding:6px 18px;border-radius:6px;border:1px solid rgba(255,255,255,.35);" +
    "background:rgba(0,0,0,.55);color:#fff;font:inherit;font-size:var(--kt-fs-body);cursor:pointer;" +
    (style || "")
  return el
}

/** Download `url` through the page itself, with `<a download>` semantics. */
export function downloadUrl(url, name = fileName(url)) {
  const anchor = document.createElement("a")
  anchor.href = wholePicture(url)
  anchor.download = name
  anchor.rel = "noopener"
  anchor.style.display = "none"
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}

/** Close the open image lightbox, if any. */
export function closeImageLightbox() {
  for (const el of document.querySelectorAll(`[${LIGHTBOX_ATTR}]`)) el.__ktClose?.()
}

/** The buttons that change the size, and `show(shown)` to tell them how the picture is shown. */
function sizeButtons(zoom) {
  const quiet = "padding:6px 12px;border-color:transparent;"
  const smaller = button("−", quiet)
  const percent = document.createElement("span")
  const larger = button("+", quiet)
  const other = button(label("picture.original"), "min-width:7em;")
  smaller.setAttribute("aria-label", label("picture.smaller"))
  larger.setAttribute("aria-label", label("picture.larger"))
  percent.style.cssText =
    "min-width:3.5em;align-self:center;text-align:center;color:#fff;" +
    "font-size:var(--kt-fs-caption);font-variant-numeric:tabular-nums;"
  // Two fingers do this on a screen one touches.
  if (window.matchMedia?.("(pointer: coarse)").matches)
    smaller.style.display = larger.style.display = "none"
  let fits = true
  smaller.addEventListener("click", () => zoom().smaller())
  larger.addEventListener("click", () => zoom().larger())
  other.addEventListener("click", () => (fits ? zoom().original() : zoom().fit()))
  return {
    els: [smaller, percent, larger, other],
    show(shown) {
      fits = shown.fits
      percent.textContent = shown.percent ? `${shown.percent} %` : ""
      other.textContent = label(fits ? "picture.original" : "picture.fit")
      other.disabled = fits && shown.isOriginal
      smaller.disabled = fits
      for (const el of [other, smaller]) el.style.opacity = el.disabled ? "0.45" : ""
    },
  }
}

/**
 * Show `picture` over the app in a full-window viewer with Save and Close; Escape,
 * a click beside it or Back closes it. It is looked into as every picture is
 * (`platform/links/pictureZoom.js`); `ownSize()` is its size at 100 %, `large` begins with
 * that. Returns the close function.
 */
function openViewer(picture, { ownSize, onSave, large = false, hasPoints = true }) {
  closeImageLightbox()
  const overlay = document.createElement("div")
  overlay.setAttribute(LIGHTBOX_ATTR, "")
  overlay.setAttribute("role", "dialog")
  overlay.setAttribute("aria-modal", "true")
  // A press on the picture leaves the keys here.
  overlay.tabIndex = -1
  overlay.setAttribute("aria-label", picture.alt || label("picture.view"))
  overlay.style.cssText =
    "position:fixed;inset:0;z-index:10000;outline:none;display:flex;flex-direction:column;" +
    "align-items:center;gap:12px;box-sizing:border-box;background:rgba(0,0,0,.82);" +
    "padding:max(16px,env(safe-area-inset-top) / var(--kt-zoom,1)) 16px max(16px,env(safe-area-inset-bottom) / var(--kt-zoom,1));"

  const stage = document.createElement("div")
  stage.style.cssText =
    "flex:1;min-height:0;width:100%;display:flex;overflow:auto;overscroll-behavior:contain;"
  const { style } = picture
  style.cssText += "margin:auto;flex:none;border-radius:4px;box-sizing:border-box;"

  const bar = document.createElement("div")
  bar.style.cssText = "display:flex;flex-wrap:wrap;justify-content:center;gap:8px;"
  let zoom = null
  const size = sizeButtons(() => zoom)
  const save = button(label("chat.media.save"))
  const close = button(label("common.close"))
  bar.append(...size.els, save, close)
  stage.append(picture)
  overlay.append(stage, bar)

  function dismiss() {
    zoom.destroy()
    gone()
    leave()
    overlay.remove()
  }
  overlay.__ktClose = dismiss
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target === stage) dismiss()
  })
  save.addEventListener("click", onSave)
  close.addEventListener("click", dismiss)
  document.body.appendChild(overlay)
  const leave = openLayer({ el: overlay, close: dismiss })
  zoom = pictureZoom(stage, picture, {
    ownSize,
    hasPoints: () => hasPoints,
    keys: overlay,
    onChange(shown) {
      size.show(shown)
      style.cursor = shown.fits ? "zoom-in" : ""
      // Until its size is known.
      if (!shown.percent) style.width = ""
      style.maxWidth = style.maxHeight = shown.percent ? "none" : "100%"
    },
  })
  if (large) {
    zoom.original()
    stage.scrollTo(0, 0)
  }
  picture.addEventListener("load", zoom.refresh)
  const gone = windowOpened(dismiss)
  close.focus()
  return dismiss
}

/**
 * Show the image at `url` over the app, called `name` where that says more than its address.
 * A `drawing` is made of lines, not of points, and is shown large. Returns the close function.
 */
export function openImageLightbox(url, { name = fileName(url), drawing = isDrawing(url) } = {}) {
  const image = document.createElement("img")
  image.src = wholePicture(url)
  image.alt = name
  image.draggable = false
  return openViewer(image, {
    ownSize: () => ownSizeOf(image, drawing),
    hasPoints: !drawing,
    onSave: () => downloadUrl(url, name),
  })
}

/** Show a copy of the drawing `svg` of the page over the app, large at once. Returns the close function. */
export function openDrawing(svg, name = "diagram.svg") {
  const drawing = svg.cloneNode(true)
  drawing.style.cssText = `background:var(--kg-card);padding:${DRAWING_PAD}px;height:auto;`
  const { width = 0, height = 0 } = svg.viewBox?.baseVal || {}
  const around = width ? 2 * DRAWING_PAD : 0
  return openViewer(drawing, {
    ownSize: () => ({ width: width + around, height: height + around }),
    hasPoints: false,
    large: width > svg.getBoundingClientRect().width * 1.2,
    onSave: () => {
      const text = new XMLSerializer().serializeToString(svg)
      const url = URL.createObjectURL(new Blob([text], { type: "image/svg+xml" }))
      downloadUrl(url, name)
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    },
  })
}
