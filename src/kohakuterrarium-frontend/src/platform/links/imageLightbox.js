import { windowOpened } from "@/platform/navigation/windowBack"
import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"

const LIGHTBOX_ATTR = "data-kt-image-lightbox"

function label(key) {
  let locale = "en"
  try {
    locale = useLocaleStore().locale || "en"
  } catch {
    locale = "en"
  }
  return translate(locale, key)
}

function fileName(url) {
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
  anchor.href = url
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

const FITS = "max-width:100%;max-height:100%;"
const LARGE = "max-width:none;max-height:none;flex:none;"
// A picture opens at its own size, but never wider than this many screens.
const MOST_SCREENS = 3

/** The width of a picture shown large: its own, or twice the fitted one when that is hardly more. */
function largeWidth(own, fitted, room) {
  return own > fitted * 1.2 ? Math.min(own, room * MOST_SCREENS) : fitted * 2
}

/**
 * Show `picture` over the app in a full-window viewer with Save and Close; Escape,
 * a click beside it or Back closes it. A click on the picture shows it large, to be
 * moved about, or whole again; `large` begins with that. Returns the close function.
 */
function openViewer(picture, { ownWidth, onSave, large = false }) {
  closeImageLightbox()
  const overlay = document.createElement("div")
  overlay.setAttribute(LIGHTBOX_ATTR, "")
  overlay.setAttribute("role", "dialog")
  overlay.setAttribute("aria-modal", "true")
  overlay.style.cssText =
    "position:fixed;inset:0;z-index:10000;display:flex;flex-direction:column;" +
    "align-items:center;gap:12px;box-sizing:border-box;background:rgba(0,0,0,.82);" +
    "padding:max(16px,env(safe-area-inset-top)) 16px max(16px,env(safe-area-inset-bottom));"

  const stage = document.createElement("div")
  stage.style.cssText =
    "flex:1;min-height:0;width:100%;display:flex;overflow:auto;overscroll-behavior:contain;"
  const look = `margin:auto;border-radius:4px;box-sizing:border-box;${picture.style.cssText}`

  let isLarge = false
  function show(wanted, at = null) {
    const before = picture.getBoundingClientRect()
    isLarge = wanted
    const width = largeWidth(ownWidth(), before.width, stage.clientWidth)
    picture.style.cssText = `${look}${wanted ? LARGE : FITS}cursor:zoom-${wanted ? "out" : "in"};`
    if (!wanted) return
    picture.style.width = `${Math.round(width)}px`
    picture.style.height = "auto"
    const grown = before.width ? width / before.width : 1
    const x = at ? at.clientX - before.left : 0
    const y = at ? at.clientY - before.top : 0
    stage.scrollLeft = x * grown - stage.clientWidth / 2
    stage.scrollTop = y * grown - stage.clientHeight / 2
  }

  const bar = document.createElement("div")
  bar.style.cssText = "display:flex;gap:8px;"
  const save = button(label("chat.media.save"))
  const close = button(label("common.close"))
  bar.append(save, close)
  stage.append(picture)
  overlay.append(stage, bar)

  const onKey = (event) => {
    if (event.key === "Escape") {
      event.preventDefault()
      dismiss()
    }
  }
  function dismiss() {
    gone()
    document.removeEventListener("keydown", onKey, true)
    overlay.remove()
  }
  overlay.__ktClose = dismiss
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target === stage) dismiss()
  })
  picture.addEventListener("click", (event) => show(!isLarge, event))
  save.addEventListener("click", onSave)
  close.addEventListener("click", dismiss)
  document.addEventListener("keydown", onKey, true)
  document.body.appendChild(overlay)
  show(false)
  if (large) show(true)
  const gone = windowOpened(dismiss)
  close.focus()
  return dismiss
}

/** Show the image at `url` over the app. Returns the close function. */
export function openImageLightbox(url) {
  const image = document.createElement("img")
  image.src = url
  image.alt = fileName(url)
  image.style.cssText = "object-fit:contain;"
  return openViewer(image, {
    ownWidth: () => image.naturalWidth,
    onSave: () => downloadUrl(url),
  })
}

/** Show a copy of the drawing `svg` of the page over the app, large at once. Returns the close function. */
export function openDrawing(svg, name = "diagram.svg") {
  const drawing = svg.cloneNode(true)
  drawing.style.cssText = "background:var(--kg-card);padding:16px;height:auto;"
  const width = svg.viewBox?.baseVal?.width || 0
  return openViewer(drawing, {
    ownWidth: () => width,
    large: width > svg.getBoundingClientRect().width * 1.2,
    onSave: () => {
      const text = new XMLSerializer().serializeToString(svg)
      const url = URL.createObjectURL(new Blob([text], { type: "image/svg+xml" }))
      downloadUrl(url, name)
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    },
  })
}
