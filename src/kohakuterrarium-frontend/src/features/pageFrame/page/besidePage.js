/**
 * For the page of a file, which loads what lies beside it from the address `base` (its folder
 * and below): opens other pages from there in KT, hands what is saved to the host, and tells
 * when something did not load. `own` is the name of the page itself, below `base`, and
 * `hash` the place in it to begin at. `disk` finds what the page names by its place on the disk
 * (see `onDisk`).
 *
 * Gives `go(href)`, which follows a link and says whether it did. `saves` is off where
 * somebody else takes the downloads.
 *
 * The app frame gets this function as text, so it uses nothing outside itself.
 */
export function besidePage(win, { note }, { base, own, hash = "", saves = true }, disk) {
  const { document: doc, URL, setTimeout: wait } = win
  const Link = win.HTMLAnchorElement
  const Media = win.HTMLMediaElement
  const said = new Set()

  // What the page reads stays here: this way out no content policy closes.
  for (const name of ["RTCPeerConnection", "webkitRTCPeerConnection"]) delete win[name]

  const plain = (text) => {
    try {
      return decodeURIComponent(text)
    } catch {
      return text
    }
  }
  /** The name below `base` of what `address` leads to; null when it lies elsewhere. */
  const nameOf = (address) => {
    try {
      const { origin, pathname } = new URL(address, doc.baseURI)
      const whole = origin + pathname
      return whole.startsWith(base) ? plain(whole.slice(base.length)) : null
    } catch {
      return null
    }
  }
  /** `address`, or where it loads from when it names a file by its place on the disk. */
  const reach = (address) => {
    const found = disk.addressOf(address)
    return found !== null && nameOf(address) === null ? found : address
  }
  /** Tell why something is not shown: `outside` the folder, `framed`, or `unplayable`. */
  const refuse = (name, why) => {
    const last = plain(String(name).replace(/[?#].*/s, ""))
      .split(/[\\/]/)
      .filter(Boolean)
      .pop()
    if (!last || said.has(`${why} ${last}`)) return
    said.add(`${why} ${last}`)
    note("kt/fileRefused", { name: last, why })
  }

  const go = (href) => {
    const address = String(href).trim()
    if (/^#./.test(address)) {
      win.location.hash = address
      return true
    }
    if (!address || address === "#") return false
    const at = reach(address)
    let name = nameOf(at)
    if (name === null && /^(?!file:|[a-z]:[\\/])([a-z][a-z\d+.-]*:|\/\/)/i.test(address))
      return false
    if (name === null) {
      refuse(address, "outside")
      return true
    }
    if (!name || name.endsWith("/")) name += "index.html"
    const { hash } = new URL(at, doc.baseURI)
    if (name === own) win.location.hash = hash
    else note("kt/openFile", { path: name, hash })
    return true
  }

  // ── saving ──

  const made = new Map()
  const provideSaving = () => {
    const { createObjectURL, revokeObjectURL } = URL
    URL.createObjectURL = (thing) => {
      const url = createObjectURL.call(URL, thing)
      if (thing instanceof win.Blob) made.set(url, thing)
      return url
    }
    // A page may take an address back in the moment after the click.
    URL.revokeObjectURL = (url) => {
      made.delete(url)
      revokeObjectURL.call(URL, url)
    }
    const save = (link) => {
      const { href, download } = link
      const blob = made.get(href)
      const name = nameOf(href)
      if (blob) note("kt/save", { name: download, blob })
      else if (/^data:/i.test(href))
        void win
          .fetch(href)
          .then((answer) => answer.blob())
          .then((data) => note("kt/save", { name: download, blob: data }))
      else if (name) note("kt/save", { name: download, path: name })
      else if (/^https?:/i.test(href)) note("kt/openLink", { url: href })
    }
    win.addEventListener(
      "click",
      (event) => {
        const link = event.composedPath().find((node) => node.matches?.("a[download][href]"))
        if (!link) return
        event.preventDefault()
        save(link)
      },
      true,
    )
    const { click } = Link.prototype
    Link.prototype.click = function () {
      if (this.isConnected || !this.hasAttribute("download")) click.call(this)
      else save(this)
    }
  }

  // ── names of files on the disk ──

  // Addresses that the page wrote and that load from elsewhere now.
  const mended = new Set()
  const NAMED = "[src],[poster],link[href]"
  const mend = (element) => {
    for (const name of element.matches("link") ? ["href"] : ["src", "poster"]) {
      const said = element.getAttribute(name)
      const at = said && reach(said)
      if (at === said) continue
      mended.add(new URL(said, doc.baseURI).href)
      element.setAttribute(name, at)
    }
  }
  const provideDisk = () => {
    new win.MutationObserver((changes) => {
      for (const { type, target, addedNodes } of changes) {
        if (type === "attributes") {
          if (target.matches(NAMED)) mend(target)
          continue
        }
        for (const node of addedNodes) {
          if (node.matches?.(NAMED)) mend(node)
          node.querySelectorAll?.(NAMED).forEach(mend)
        }
      }
    }).observe(doc, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ["src", "poster", "href"],
    })
    for (const [kind, name] of [
      ["HTMLMediaElement", "src"],
      ["HTMLSourceElement", "src"],
      ["HTMLImageElement", "src"],
      ["HTMLScriptElement", "src"],
      ["HTMLVideoElement", "poster"],
      ["HTMLLinkElement", "href"],
    ]) {
      const { prototype } = win[kind]
      const native = win.Object.getOwnPropertyDescriptor(prototype, name)
      win.Object.defineProperty(prototype, name, {
        ...native,
        set(value) {
          native.set.call(this, reach(value))
        },
      })
    }
    const { Audio, fetch } = win
    win.Audio = function (address) {
      return address === undefined ? new Audio() : new Audio(reach(address))
    }
    win.Audio.prototype = Audio.prototype
    win.fetch = (what, options) =>
      fetch.call(win, what instanceof win.Request ? what : reach(what), options)
    const { open } = win.XMLHttpRequest.prototype
    win.XMLHttpRequest.prototype.open = function (method, address, ...rest) {
      return open.call(this, method, reach(address), ...rest)
    }
  }

  // ── what did not load ──

  let telling = false
  /** Have the host ask the server what was missing: now, and once styles have loaded their own. */
  const tell = () => {
    if (telling) return
    telling = true
    wait.call(win, () => note("kt/filesAsked"), 300)
    wait.call(
      win,
      () => {
        telling = false
        note("kt/filesAsked")
      },
      2000,
    )
  }
  const cannotPlay = (media) => {
    const at = media.currentSrc || media.src
    if (nameOf(at) && media.error?.code !== 2) refuse(at, "unplayable")
  }
  const onError = ({ target }) => {
    const address = target?.getAttribute?.("src") || target?.getAttribute?.("href")
    if (!address) return
    tell()
    if (/^(file:|[a-z]:[\\/])/i.test(address)) {
      if (reach(address) === address) refuse(address, "outside")
    } else if (target.tagName === "SOURCE") {
      const media = target.parentElement
      // The last of several sources, none of which plays.
      if (media?.networkState === 3 && nameOf(address)) refuse(address, "unplayable")
    } else if (target instanceof Media) cannotPlay(target)
  }
  const watchLoading = () => {
    win.addEventListener("error", onError, true)
    // One that a script made and put nowhere tells only its own listeners.
    const { play } = Media.prototype
    Media.prototype.play = function () {
      const playing = play.call(this)
      playing?.catch((error) => {
        if (error?.name === "NotSupportedError") {
          tell()
          cannotPlay(this)
        }
      })
      return playing
    }
    new win.PerformanceObserver((list) => {
      if (list.getEntries().some(({ name }) => name.startsWith(base))) tell()
    }).observe({ type: "resource", buffered: true })
    doc.addEventListener("securitypolicyviolation", ({ blockedURI, effectiveDirective }) => {
      if (!blockedURI.startsWith(new URL(base).origin) || mended.has(blockedURI)) return
      // Of a frame only the server is named here.
      if (effectiveDirective === "frame-src")
        for (const { src } of doc.querySelectorAll("iframe[src]"))
          if (nameOf(src)) refuse(src, "framed")
      // Pictures from elsewhere are asked for by their name.
      if (!/^(frame|img)-src$/.test(effectiveDirective)) refuse(blockedURI, "outside")
    })
  }

  /** Scripts of the folder run as workers, which the browser refuses to a page without an address. */
  const provideWorkers = () => {
    const { Worker: Native, Blob } = win
    if (!Native) return
    win.Worker = function (address, options) {
      if (!nameOf(address)) return new Native(address, options)
      const url = JSON.stringify(new URL(address, doc.baseURI).href)
      const text = options?.type === "module" ? `import ${url}` : `importScripts(${url})`
      const start = URL.createObjectURL(new Blob([text], { type: "text/javascript" }))
      return new Native(start, options)
    }
  }

  provideWorkers()
  provideDisk()
  if (saves) provideSaving()
  watchLoading()
  // Without a step of its own on the way back.
  if (hash) win.addEventListener("load", () => win.location.replace(`about:srcdoc${hash}`))
  return go
}
