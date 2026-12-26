/**
 * Hands what the page in `win` saves to the KT app of a phone, whose browser view saves
 * nothing itself (`packaging/android`, `Saves`): a click on a link with `download`, and one
 * from code on a link that is in no page. Elsewhere it does nothing, and neither for a link
 * to another server. For a link without a name the server says what the file is called.
 *
 * The frame of an app takes this function as text, so it uses nothing from around it;
 * `inFrame` the app saves only what the frame made; the page around it opens every address.
 */
export function savesToPhone(win, inFrame = false) {
  const app = win.KohakuBridge
  if (typeof app?.saveBegin !== "function") return
  const PART = 1 << 20
  const { URL, document, HTMLAnchorElement: Link } = win
  // A page may take an address back in the moment after the click.
  const made = new Map()
  const { createObjectURL, revokeObjectURL } = URL
  URL.createObjectURL = (thing) => {
    const url = createObjectURL.call(URL, thing)
    if (thing instanceof win.Blob) made.set(url, thing)
    return url
  }
  URL.revokeObjectURL = (url) => {
    made.delete(url)
    revokeObjectURL.call(URL, url)
  }

  const inBase64 = (part) =>
    new Promise((resolve, reject) => {
      const reader = new win.FileReader()
      reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1))
      reader.onerror = () => reject(reader.error)
      reader.readAsDataURL(part)
    })

  async function give(blob, name) {
    const id = app.saveBegin(name, blob.type)
    if (!id) return
    let whole = false
    try {
      for (let at = 0; at < blob.size; at += PART) {
        if (!app.savePart(id, await inBase64(blob.slice(at, at + PART)))) return
      }
      whole = true
    } finally {
      app.saveEnd(id, whole)
    }
  }

  /** Whether `link` leads to data, or to the server the page is from. */
  const own = (link) =>
    link.protocol === "data:" ||
    (/^https?:$/.test(link.protocol) && link.origin === new URL(document.baseURI).origin)

  /** Whether the app takes what `link` leads to. */
  function save(link) {
    const blob = made.get(link.href)
    if (blob) void give(blob, link.download)
    else if (inFrame && /^https?:$/.test(link.protocol))
      win.parent.postMessage(
        { jsonrpc: "2.0", method: "kt/openLink", params: { url: link.href } },
        "*",
      )
    else if (own(link)) app.saveUrl(link.href, link.download)
    else return false
    return true
  }

  document.addEventListener(
    "click",
    (event) => {
      const link = event.target?.closest?.("a[download][href]")
      if (link && !event.defaultPrevented && save(link)) event.preventDefault()
    },
    true,
  )
  const { click } = Link.prototype
  Link.prototype.click = function () {
    if (this.isConnected || !this.hasAttribute("download") || !save(this)) click.call(this)
  }
}
