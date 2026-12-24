/**
 * Makes what pages commonly use work inside the frame of `win`: storage,
 * links to the web, copying, pictures of the creature's folder, and controls
 * that match the ground the page paints. It says what the frame does not load.
 *
 * `inside` is the page's side of the bridge: `call` and `note` reach the host,
 * `files` are pictures already here by their path, and `alone` marks a page
 * that is no frame, whose browser does links, copying and storage itself.
 *
 * The app frame gets this function as text, so it uses nothing outside itself.
 */
export function fitPage(win, { call, note, files = {}, alone = false }) {
  const MAX_STORED_BYTES = 48 * 1024
  const doc = win.document
  const root = doc.documentElement
  const kt = win.kt

  /** A `Storage` that holds `values` and calls `changed` after each change. */
  const storage = (values, changed) => {
    const has = (key) => Object.hasOwn(values, key)
    const own = {
      get length() {
        return Object.keys(values).length
      },
      key: (at) => Object.keys(values)[at] ?? null,
      getItem: (key) => (has(key) ? values[key] : null),
      setItem(key, value) {
        const next = JSON.stringify({ ...values, [key]: String(value) })
        if (new TextEncoder().encode(next).length > MAX_STORED_BYTES)
          throw new DOMException("the page's storage is full", "QuotaExceededError")
        values[key] = String(value)
        changed()
      },
      removeItem(key) {
        delete values[key]
        changed()
      },
      clear() {
        for (const key of Object.keys(values)) delete values[key]
        changed()
      },
    }
    return new Proxy(own, {
      get: (_, key) => (key in own ? own[key] : has(key) ? values[key] : undefined),
      set: (_, key, value) => (own.setItem(key, value), true),
      has: (_, key) => key in own || has(key),
      deleteProperty: (_, key) => (own.removeItem(key), true),
      ownKeys: () => Object.keys(values),
      getOwnPropertyDescriptor: (_, key) =>
        has(key)
          ? { value: values[key], writable: true, enumerable: true, configurable: true }
          : undefined,
    })
  }

  const provideStorage = () => {
    const kept = { ...kt.state.get().localStorage }
    let waiting = false
    const keep = () => {
      if (waiting) return
      waiting = true
      setTimeout(() => {
        waiting = false
        kt.state.set({ localStorage: { ...kept } })
      })
    }
    const local = storage(kept, keep)
    const session = storage({}, () => {})
    Object.defineProperty(win, "localStorage", { configurable: true, get: () => local })
    Object.defineProperty(win, "sessionStorage", { configurable: true, get: () => session })
  }

  /** The browser's own storage, with what the page had stored when it was saved. */
  const fillStorage = () => {
    try {
      for (const [key, value] of Object.entries(kt.state.get().localStorage || {}))
        if (win.localStorage.getItem(key) === null) win.localStorage.setItem(key, value)
    } catch {
      provideStorage()
    }
  }

  const provideLinks = () => {
    win.addEventListener("click", (event) => {
      const link = event.composedPath().find((node) => node.matches?.("a[href],area[href]"))
      const href = link?.getAttribute("href")?.trim()
      if (!link || event.defaultPrevented || link.hasAttribute("download")) return
      if (/^(#.|javascript:)/i.test(href)) return
      event.preventDefault()
      if (/^(https?:)?\/\//i.test(href)) kt.openLink(href.replace(/^\/\//, `https:$&`))
    })
    win.open = (url) => {
      if (/^https?:/i.test(String(url))) kt.openLink(url)
      return null
    }
  }

  const provideClipboard = () => {
    const writeText = async (text) => {
      const focused = doc.activeElement
      const box = doc.createElement("textarea")
      box.value = String(text)
      box.style.cssText = "position:fixed;top:0;left:0;opacity:0"
      // Inside an open modal dialog nothing else can be selected.
      ;(focused?.closest?.("dialog") || doc.body).append(box)
      box.select()
      const copied = doc.execCommand("copy")
      box.remove()
      focused?.focus?.({ preventScroll: true })
      if (!copied) throw new DOMException("copying needs a click", "NotAllowedError")
    }
    const refuse = async () => {
      throw new DOMException("a page can only copy text", "NotAllowedError")
    }
    const clipboard = { writeText, readText: refuse, read: refuse, write: refuse }
    Object.defineProperty(win.navigator, "clipboard", { configurable: true, value: clipboard })
  }

  const providePictures = () => {
    const wanted = new Map()
    const passed = new WeakSet()
    const picture = (path) => {
      if (Object.hasOwn(files, path)) return Promise.resolve(files[path])
      if (!wanted.has(path)) wanted.set(path, call("kt/picture", { path }))
      return wanted.get(path)
    }
    win.addEventListener(
      "error",
      (event) => {
        const img = event.target
        if (img?.tagName !== "IMG" || passed.has(event)) return
        const path = img.getAttribute("src")?.trim()
        if (!path || /^(\/\/|#|[a-z][a-z\d+.-]+:)/i.test(path)) return
        event.stopImmediatePropagation()
        const stillWants = () => img.getAttribute("src")?.trim() === path
        picture(path).then(
          (url) => {
            if (!stillWants()) return
            img.removeAttribute("srcset")
            img.src = url
          },
          () => {
            if (!stillWants()) return
            const failed = new Event("error")
            passed.add(failed)
            img.dispatchEvent(failed)
          },
        )
      },
      true,
    )
  }

  const reportBlocked = () => {
    const said = new Set()
    doc.addEventListener("securitypolicyviolation", ({ blockedURI, effectiveDirective }) => {
      let host = ""
      let closed = true
      try {
        const url = new URL(blockedURI)
        host = url.host
        // Only what a page is built of can be allowed, from a host by its bare name.
        const isPart = /^(script|style|font|img)-src/.test(effectiveDirective)
        closed = !isPart || url.protocol !== "https:" || !!url.port
      } catch {
        return
      }
      const network = effectiveDirective === "connect-src"
      if (!host || host === new URL(doc.baseURI).host || said.has(host)) return
      said.add(host)
      const why = network ? "a page has no network" : "not one of the allowed hosts"
      note("kt/error", { message: `nothing loads from ${host}: ${why}`, host, closed })
    })
  }

  /** Whether the ground the page paints is light; null when it paints none of its own. */
  const groundIsLight = () => {
    for (const element of [doc.body, root]) {
      const { backgroundColor, backgroundImage } = win.getComputedStyle(element)
      for (const paint of [backgroundColor, backgroundImage]) {
        const [r, g, b, a = 1] = (/rgba?\(([^)]+)\)/.exec(paint)?.[1].match(/[\d.]+/g) || []).map(
          Number,
        )
        if (r !== undefined && a > 0.5) return 0.299 * r + 0.587 * g + 0.114 * b > 140
      }
    }
    return null
  }

  const matchControls = () => {
    const theme = () => (kt.theme?.scheme === "dark" ? "dark" : "light")
    if (win.getComputedStyle(root).colorScheme !== theme()) return
    const match = () => {
      const light = groundIsLight()
      const scheme = light === null ? theme() : light ? "light" : "dark"
      if (root.style.colorScheme !== scheme) root.style.colorScheme = scheme
    }
    match()
    kt.on("theme", match)
    win.addEventListener("load", match)
    const observer = new win.MutationObserver(match)
    const attributeFilter = ["class", "style", "data-theme"]
    for (const element of [root, doc.body]) observer.observe(element, { attributeFilter })
  }

  if (alone) fillStorage()
  else {
    provideStorage()
    provideLinks()
    provideClipboard()
  }
  providePictures()
  reportBlocked()
  doc.addEventListener("DOMContentLoaded", matchControls)
}
