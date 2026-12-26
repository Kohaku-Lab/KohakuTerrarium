/**
 * Lets the user point at one place inside `root`: a click takes the element
 * under it, a drag takes an area. While it is on, nothing in `root` reacts to
 * the pointer. Touch still scrolls; an area by touch starts on a drawing,
 * picture or video.
 *
 * `onPlace` gets `{element, text, label, box, of}`: where the element stands
 * in the page, its text, a short name, and for an area (or a point on a
 * picture) its box as shares of the width and height of what `of` names.
 * With `blocks`, a selector, only elements that match it are taken. `own` turns pixels of the
 * screen into those of the page.
 *
 * The app frame gets this function as text, so it uses nothing outside itself.
 */
export function placePointer(root, { onPlace, onCancel, blocks = "", own = (px) => px }) {
  const DRAG_PX = 6
  const QUIET_MS = 400
  const doc = root.ownerDocument
  const win = doc.defaultView
  const PICTURES = "canvas,img,video"
  const SWALLOWED =
    "pointerup pointercancel pointermove mousedown mouseup mousemove click dblclick auxclick contextmenu dragstart touchstart touchend submit"
  let on = false
  let quietUntil = 0
  let start = null
  let mark = null
  let style = null

  const clip = (text, limit) => {
    const line = String(text || "")
      .replace(/\s+/g, " ")
      .trim()
    return line.length > limit ? `${line.slice(0, limit - 1)}…` : line
  }

  function targetOf(event) {
    const target = event.composedPath?.()[0] || event.target
    const element = target?.nodeType === 1 ? target : target?.parentElement
    if (!element || !root.contains(event.target)) return null
    if (!blocks) return element
    const block = element.closest(blocks)
    return block && block !== root && root.contains(block) ? block : null
  }

  function nameOf(element) {
    const tag = element.localName
    let name = tag
    if (element.id) name += `#${element.id}`
    else {
      name += [...element.classList]
        .slice(0, 2)
        .map((one) => `.${one}`)
        .join("")
      const same = [...(element.parentElement?.children || [])].filter(
        (one) => one.localName === tag,
      )
      if (same.length > 1) name += `:nth-of-type(${same.indexOf(element) + 1})`
    }
    return clip(name, 60)
  }

  function pathOf(element) {
    if (blocks) return element.localName
    const names = []
    for (
      let at = element;
      at && at !== root && at !== doc.body && names.length < 5;
      at = at.parentElement
    ) {
      names.unshift(nameOf(at))
      if (at.id) break
    }
    return names.join(" > ") || element.localName
  }

  const ownWords = (element) =>
    element.getAttribute("aria-label") ||
    element.getAttribute("alt") ||
    element.getAttribute("title") ||
    element.getAttribute("placeholder") ||
    element.querySelector?.(":scope > title")?.textContent ||
    ""

  // Scripts and styles are part of textContent but not of what the user sees.
  const textOf = (element) =>
    ownWords(element) ||
    (element === root || element === doc.body ? "" : (element.innerText ?? element.textContent)) ||
    ""

  function describe(element) {
    const text = clip(textOf(element), 800)
    return {
      element: pathOf(element),
      text,
      label: clip(text, 40) || element.id || (blocks ? "" : element.localName),
    }
  }

  /** The box between two points of the window, as shares of `element`, or of the whole page. */
  function boxOn(element, from, to) {
    const area = (element || root).getBoundingClientRect()
    const share = (value, first, size) =>
      Math.round(Math.min(1, Math.max(0, (value - first) / (size || 1))) * 1000) / 1000
    const xs = [from.x, to.x].map((x) => share(x, area.left, area.width)).sort((a, b) => a - b)
    const ys = [from.y, to.y].map((y) => share(y, area.top, area.height)).sort((a, b) => a - b)
    return [xs[0], ys[0], xs[1], ys[1]]
  }

  /** The smallest element that holds the whole area. */
  function holderOf(from, to) {
    let at = doc.elementFromPoint((from.x + to.x) / 2, (from.y + to.y) / 2) || root
    const [left, right] = [from.x, to.x].sort((a, b) => a - b)
    const [top, bottom] = [from.y, to.y].sort((a, b) => a - b)
    while (at !== root && at.parentElement) {
      const box = at.getBoundingClientRect()
      if (box.left <= left && box.right >= right && box.top <= top && box.bottom >= bottom) break
      at = at.parentElement
    }
    return at
  }

  function draw(left, top, width, height) {
    if (!mark) {
      mark = doc.createElement("div")
      mark.style.cssText =
        "all:initial;position:fixed;z-index:2147483647;pointer-events:none;box-sizing:border-box;border:2px solid #5a4fcf;border-radius:3px;box-shadow:0 0 0 1px #fff,inset 0 0 0 1px #fff;background:rgba(90,79,207,.16)"
      doc.body.appendChild(mark)
    }
    Object.assign(mark.style, {
      left: `${own(left)}px`,
      top: `${own(top)}px`,
      width: `${own(width)}px`,
      height: `${own(height)}px`,
    })
  }

  function erase() {
    mark?.remove()
    mark = null
  }

  function showElement(element) {
    if (!element || element === root || element === doc.body) return erase()
    const box = element.getBoundingClientRect()
    draw(box.left - 2, box.top - 2, box.width + 4, box.height + 4)
  }

  function take(place) {
    quietUntil = Date.now() + QUIET_MS
    set(false)
    onPlace(place)
  }

  const canDrag = (event) => event.pointerType !== "touch" || !!start?.picture
  const isDrag = (to) => Math.hypot(to.x - start.x, to.y - start.y) > DRAG_PX

  function onDown(event) {
    const element = targetOf(event)
    if (!element || (event.button || 0) > 0) return
    start = {
      x: event.clientX,
      y: event.clientY,
      element,
      picture: element.matches(PICTURES) ? element : null,
    }
    if (event.pointerType !== "touch") event.preventDefault()
  }

  function onMove(event) {
    if (!start) return event.pointerType === "touch" ? undefined : showElement(targetOf(event))
    const to = { x: event.clientX, y: event.clientY }
    if (canDrag(event) && isDrag(to))
      draw(
        Math.min(start.x, to.x),
        Math.min(start.y, to.y),
        Math.abs(to.x - start.x),
        Math.abs(to.y - start.y),
      )
  }

  function onUp(event) {
    if (!start) return
    const from = start
    const to = { x: event.clientX, y: event.clientY }
    const dragged = canDrag(event) && isDrag(to)
    if (!dragged && isDrag(to)) return void (start = null)
    start = null
    if (from.picture || blocks || !dragged) {
      const place = describe(from.element)
      if (from.picture)
        Object.assign(place, {
          of: from.picture.localName,
          box: boxOn(from.picture, from, dragged ? to : from),
        })
      return take(place)
    }
    const holder = holderOf(from, to)
    take({ ...describe(holder), label: "", of: "page", box: boxOn(null, from, to) })
  }

  function listen(event) {
    if (!on && Date.now() >= quietUntil) return
    if (!root.contains(event.target) && event.target !== doc) return
    event.stopImmediatePropagation()
    // A prevented touchstart would also stop scrolling and the pointer events after it.
    if (!event.type.startsWith("touch") && event.cancelable && event.type !== "pointermove")
      event.preventDefault()
    if (!on) return
    if (event.type === "pointerdown") onDown(event)
    else if (event.type === "pointermove") onMove(event)
    else if (event.type === "pointerup") onUp(event)
    else if (event.type === "pointercancel") {
      start = null
      erase()
    }
  }

  function onKey(event) {
    if (!on || event.key !== "Escape") return
    event.stopImmediatePropagation()
    event.preventDefault()
    set(false)
    onCancel?.()
  }

  function set(value) {
    on = !!value
    start = null
    erase()
    style?.remove()
    style = null
    if (!on) return
    root.setAttribute("data-kt-pointing", "")
    style = doc.createElement("style")
    style.textContent = `[data-kt-pointing],[data-kt-pointing] *{cursor:crosshair!important;user-select:none!important}[data-kt-pointing] :is(${PICTURES}){touch-action:none!important}`
    doc.head.appendChild(style)
  }

  const events = `pointerdown ${SWALLOWED}`.split(" ")
  for (const name of events) win.addEventListener(name, listen, { capture: true, passive: false })
  win.addEventListener("keydown", onKey, true)
  win.addEventListener("scroll", erase, true)

  function destroy() {
    set(false)
    for (const name of events) win.removeEventListener(name, listen, { capture: true })
    win.removeEventListener("keydown", onKey, true)
    win.removeEventListener("scroll", erase, true)
  }
  return { set, destroy }
}
