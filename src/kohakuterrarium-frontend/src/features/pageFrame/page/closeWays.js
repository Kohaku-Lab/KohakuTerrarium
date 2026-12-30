/**
 * Closes the ways out of the page in `win` that no content policy closes: calls between browsers,
 * and links that have the browser call on an address before anybody follows them.
 * A frame that the page makes with a text of its own has them anew, so it is closed in the same
 * way before that text runs. Frames of another kind the policy forbids.
 *
 * Gives `plain(text)`: markup without such links, for a text that is no page yet. With `isFramed`
 * the text is a part of a page that has a frame with a text of its own.
 *
 * The app frame gets this function as text, so it uses nothing outside itself.
 */
export function closeWays(win, isFramed = false) {
  const HINT = /prerender|preconnect|dns-prefetch/gi
  const LINK = /<link\b[^>]*>/gi
  const plain = (text) => {
    let whole = String(text)
    if (/<link/i.test(whole)) whole = whole.replace(LINK, (tag) => tag.replace(HINT, "none"))
    // A frame in a shadow that comes from a text is out of sight.
    return isFramed || /srcdoc/i.test(whole) ? whole.replace(/shadowrootmode/gi, "data-$&") : whole
  }
  if (!win) return plain

  for (const name of ["RTCPeerConnection", "webkitRTCPeerConnection"]) delete win[name]
  const { document: doc, Document, Element, MutationObserver, Object, ShadowRoot } = win
  const Link = win.HTMLLinkElement
  const first = `<script>(${closeWays})(window)<\/script>`

  const close = (frame) => {
    const text = frame.getAttribute("srcdoc")
    if (text !== null && !text.startsWith(first)) frame.setAttribute("srcdoc", first + plain(text))
  }
  const watch = (root) => {
    new MutationObserver((changes) => {
      for (const { target, type, addedNodes } of changes) {
        if (type === "attributes") close(target)
        for (const node of addedNodes) {
          if (node.matches?.("iframe")) close(node)
          node.querySelectorAll?.("iframe[srcdoc]").forEach(close)
        }
      }
    }).observe(root, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ["srcdoc"],
    })
    return root
  }
  watch(doc)
  // The watch does not see into a shadow, so each has one of its own.
  const { attachShadow } = Element.prototype
  Element.prototype.attachShadow = function (options) {
    return watch(attachShadow.call(this, options))
  }

  const calm = (value) => String(value).replace(HINT, "none")
  // What a link says of itself can be written in several ways.
  for (const [name, at] of [
    ["setAttribute", 0],
    ["setAttributeNS", 1],
  ]) {
    const native = Element.prototype[name]
    Element.prototype[name] = function (...given) {
      if (this instanceof Link && /^rel$/i.test(given[at])) given[at + 1] = calm(given[at + 1])
      return native.apply(this, given)
    }
  }
  const lists = new win.WeakSet()
  const { relList } = Object.getOwnPropertyDescriptors(Link.prototype)
  Object.defineProperty(Link.prototype, "relList", {
    ...relList,
    get() {
      const list = relList.get.call(this)
      lists.add(list)
      return list
    },
  })
  const { prototype: List } = win.DOMTokenList
  for (const name of ["add", "replace", "toggle"]) {
    const native = List[name]
    List[name] = function (...given) {
      return native.apply(this, lists.has(this) ? given.map(calm) : given)
    }
  }
  const setter = (owner, name, change) => {
    const native = Object.getOwnPropertyDescriptor(owner, name)
    if (!native?.set) return
    Object.defineProperty(owner, name, {
      ...native,
      set(value) {
        native.set.call(this, value === null ? value : change(value, this))
      },
    })
  }
  setter(Link.prototype, "rel", calm)
  setter(List, "value", (value, list) => (lists.has(list) ? calm(value) : value))
  setter(win.Attr.prototype, "value", (value, { name }) => (name === "rel" ? calm(value) : value))
  for (const owner of [Element.prototype, ShadowRoot.prototype]) setter(owner, "innerHTML", plain)
  setter(Element.prototype, "outerHTML", plain)
  // Which of the arguments is markup.
  for (const [owner, name, at] of [
    [Document.prototype, "write", 0],
    [Document.prototype, "writeln", 0],
    [Document, "parseHTMLUnsafe", 0],
    [win.DOMParser.prototype, "parseFromString", 0],
    [win.Range.prototype, "createContextualFragment", 0],
    [Element.prototype, "insertAdjacentHTML", 1],
    [Element.prototype, "setHTMLUnsafe", 0],
    [ShadowRoot.prototype, "setHTMLUnsafe", 0],
  ]) {
    const native = owner[name]
    if (!native) continue
    owner[name] = function (...given) {
      if (/^write/.test(name)) given = [given.join("")]
      if (at in given) given[at] = plain(given[at])
      return native.apply(this, given)
    }
  }
  return plain
}
