/**
 * Words that a page puts on a ground of its own without choosing their colour
 * get one that can be read there. Such words come from the theme, by a
 * `--kt-*` name or by inheritance; on a light field in a dark theme they are
 * light too. An element whose words cannot be read is marked `data-kt-words`
 * with `dark` or `light`, which gives the theme's names those colours in it.
 * The mark stays only when it helps, so a colour the page chose is never changed,
 * and what lies over a picture or a gradient is left alone.
 *
 * `words` holds the variables of the `dark` and the `light` words. The app frame
 * gets this function as text, so it uses nothing outside itself.
 */
export function fitWords(win, words) {
  const MARK = "data-kt-words"
  const OWN = "data-kt-own"
  const MEASURING = "data-kt-measuring"
  const READABLE = 4.5
  const UNREADABLE = 3
  const MAX_ELEMENTS = 3000
  const doc = win.document
  const root = doc.documentElement
  const sheet = doc.createElement("style")
  let waiting = false
  let took = 0

  const colour = (value) => {
    const parts = /^rgba?\(([^)]+)\)$/.exec(value)?.[1].match(/[\d.]+/g)
    if (!parts) return null
    const [r, g, b, a = 1] = parts.map(Number)
    return { r, g, b, a }
  }
  const lightness = ({ r, g, b }) => {
    const part = (value) => {
      const one = value / 255
      return one <= 0.03928 ? one / 12.92 : ((one + 0.055) / 1.055) ** 2.4
    }
    return 0.2126 * part(r) + 0.7152 * part(g) + 0.0722 * part(b)
  }

  const isPaintedOver = (element) =>
    ["::before", "::after"].some((part) => {
      const style = win.getComputedStyle(element, part)
      if (!style || ["none", "normal"].includes(style.content)) return false
      return style.backgroundImage !== "none" || colour(style.backgroundColor)?.a > 0
    })

  /** The one colour that surely lies behind the words of `element`, or null. */
  const groundOf = (element) => {
    for (let at = element; at; at = at.parentElement) {
      const style = win.getComputedStyle(at)
      const paint = colour(style.backgroundColor)
      if (style.backgroundImage !== "none" || !paint) return null
      if (paint.a > 0.95) return isPaintedOver(at) ? null : paint
      if (paint.a > 0.05 || /absolute|fixed|sticky/.test(style.position)) return null
    }
    return null
  }

  /** `{contrast, ground}` of the words in `element`, or null when they are not known. */
  const seen = (element) => {
    const ground = groundOf(element)
    const ink = colour(win.getComputedStyle(element).color)
    if (!ground || !ink || ink.a < 0.5) return null
    const [dark, light] = [lightness(ground), lightness(ink)].sort((a, b) => a - b)
    return { contrast: (light + 0.05) / (dark + 0.05), ground }
  }

  const isControl = (element) => /^(BUTTON|INPUT|SELECT|TEXTAREA)$/.test(element.tagName)
  const hasWords = (element) =>
    element.namespaceURI === root.namespaceURI &&
    !/^(SCRIPT|STYLE|TEMPLATE|OPTION)$/.test(element.tagName) &&
    !element.disabled &&
    (isControl(element) ||
      [...element.childNodes].some((node) => node.nodeType === 3 && node.data.trim()))

  /** The page's own names that stand for others at the root, to be worked out again in a mark. */
  const ownNames = () => {
    const names = []
    for (const { cssRules } of [...doc.styleSheets].filter((one) => !one.href))
      for (const { selectorText, style } of cssRules)
        if (/(^|,)\s*(:root|html|body)\s*(,|$)/.test(selectorText || ""))
          for (const name of style)
            if (name.startsWith("--") && style.getPropertyValue(name).includes("var("))
              names.push(`${name}:${style.getPropertyValue(name)}`)
    return names.join(";")
  }
  const writeSheet = () => {
    const names = ownNames()
    const rules = ["dark", "light"].map(
      (which) => `:where([${MARK}=${which}]){${words[which]};${names}}`,
    )
    rules.push(
      `:where([${MARK}][${OWN}]){color:var(--kt-fg)}`,
      `[${MEASURING}] *{transition:none!important}`,
    )
    const text = rules.join("\n")
    if (sheet.textContent !== text) sheet.textContent = text
  }

  const fit = (element) => {
    let now = seen(element)
    if (!now || now.contrast >= UNREADABLE) return
    if (element.hasAttribute(MARK)) {
      element.removeAttribute(MARK)
      element.removeAttribute(OWN)
      now = seen(element)
      if (!now || now.contrast >= UNREADABLE) return
    }
    const inherits =
      isControl(element) || win.getComputedStyle(element).color === win.getComputedStyle(root).color
    element.setAttribute(MARK, lightness(now.ground) > 0.4 ? "dark" : "light")
    if (inherits) element.setAttribute(OWN, "")
    if (seen(element)?.contrast >= READABLE) return
    element.removeAttribute(MARK)
    element.removeAttribute(OWN)
  }

  const fitAll = () => {
    waiting = false
    const all = doc.body.getElementsByTagName("*")
    if (all.length > MAX_ELEMENTS) return
    const start = win.performance.now()
    writeSheet()
    root.setAttribute(MEASURING, "")
    for (const element of [...all]) if (hasWords(element)) fit(element)
    root.removeAttribute(MEASURING)
    took = win.performance.now() - start
  }
  // A page that changes all the time is looked at the less often the longer it takes.
  const later = () => {
    if (waiting) return
    waiting = true
    win.setTimeout(fitAll, Math.max(200, took * 40))
  }

  doc.addEventListener("DOMContentLoaded", () => {
    doc.head.prepend(sheet)
    fitAll()
    win.addEventListener("load", later)
    win.kt.on("theme", later)
    doc.addEventListener("transitionend", later)
    new win.MutationObserver(later).observe(doc.body, {
      subtree: true,
      childList: true,
      attributeFilter: ["class", "style", "disabled"],
    })
  })
}
