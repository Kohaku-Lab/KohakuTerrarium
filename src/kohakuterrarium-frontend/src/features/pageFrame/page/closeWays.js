/**
 * Closes the ways out of the page in `win` that no content policy closes: calls between browsers,
 * and links that have the browser call on an address before anybody follows them.
 * A frame that the page makes with a text of its own has them anew, so it is closed in the same
 * way before that text runs. Frames of another kind the policy forbids.
 *
 * Gives `plain(text)`: markup without such links, for a text that is no page yet, and
 * `openTag(text)`: where a tag begins in it that `plain` has to see whole and that has no end
 * there, or -1.
 *
 * What it uses of the browser it takes when it is called, before anything of the page runs, and
 * calls with `run` alone: the page may change every object and function afterwards. So a value of
 * the page becomes a text once, by a template; lists are read by their numbers and never taken
 * apart; and what is filled while the page runs inherits nothing.
 *
 * The app frame gets this function as text, in strict mode, so it uses nothing outside itself.
 */
export function closeWays(win) {
  const { apply: run, getOwnPropertyDescriptor: look } = Reflect
  const { defineProperty, getOwnPropertyNames } = Object
  const { exec } = RegExp.prototype
  const { slice } = String.prototype

  // ── texts ──

  const SPACE = "\\t\\n\\f\\r "
  const HINT = /prerender|preconnect|dns-prefetch/gi
  const IN_VALUE = /prerender|preconnect|dns-prefetch|closed|&/gi
  // The second kind may hold a shadow of a page. Names with a prefix are of XML.
  const TAG = new RegExp(`<(?:[^${SPACE}<>/]*:)?(?:link|template)(?=[${SPACE}/>])`, "gi")
  const TAG_BEGINS = /<(?:l(?:i(?:nk?)?)?|t(?:e(?:m(?:p(?:l(?:a(?:te?)?)?)?)?)?)?)?$/i
  const BETWEEN = new RegExp(`[${SPACE}/]*`, "y")
  const NAME = new RegExp(`[^${SPACE}/>][^${SPACE}/>=]*`, "y")
  const EQUALS = new RegExp(`[${SPACE}]*=[${SPACE}]*`, "y")
  const QUOTED = /"[^"]*"|'[^']*'/y
  const BARE_ENDS = new RegExp(`[${SPACE}>]`, "g")
  const REL = /^rel$/i
  const INSERTS = /^insertHTML$/i
  const OF_VALUE = /^(?:rel|shadowrootmode)$/i

  const part = (text, from, to) => run(slice, text, [from, to])
  const find = (pattern, text, from) => {
    pattern.lastIndex = from
    return run(exec, pattern, [text])
  }
  const swap = (pattern, text, change) => {
    let whole = ""
    let from = 0
    for (let one; (one = find(pattern, text, from)); from = one.index + one[0].length)
      whole += part(text, from, one.index) + change(one[0])
    return from ? whole + part(text, from) : text
  }
  const calm = (value) => swap(HINT, `${value}`, () => "none")
  // A shadow that is closed is out of sight, and a sign may be written by its number. What is
  // calm stays as it is.
  const calmValue = (text) =>
    swap(IN_VALUE, text, (one) => (one === "&" ? "_" : one.length === 6 ? "open" : "none"))

  /**
   * Where the values stand in `text` that say what a link or a shadow is, their ends by their
   * beginnings, and where the first tag begins that has no end. Each place that looks like such
   * a tag is read as one, whatever stands around it, which decides whether it is one.
   */
  const readTags = (text) => {
    const values = { __proto__: null }
    let open = -1
    // From a place where one tag was read on, another reads the same.
    const known = { __proto__: null }
    let bare = [0, -1]
    const readTag = (from) => {
      let at = from
      const take = (pattern) => {
        const one = find(pattern, text, at)
        if (one) at = pattern.lastIndex
        return one && one[0]
      }
      while (!known[at]) {
        known[at] = true
        take(BETWEEN)
        if (text[at] === ">") return true
        const name = take(NAME)
        if (at >= text.length) return false
        if (take(EQUALS) === null) continue
        if (at >= text.length) return false
        if (text[at] === ">") return true
        let begins = at
        let ends
        if (text[at] === '"' || text[at] === "'") {
          if (take(QUOTED) === null) return false
          begins += 1
          ends = at - 1
        } else {
          if (at < bare[0] || at >= bare[1]) {
            const end = find(BARE_ENDS, text, at)
            bare = [at, end ? end.index : text.length]
          }
          at = ends = bare[1]
        }
        if (find(OF_VALUE, name, 0)) values[begins] = ends
        if (at >= text.length) return false
      }
      return true
    }
    for (let one, from = 0; (one = find(TAG, text, from)); from = TAG.lastIndex)
      if (!readTag(TAG.lastIndex) && open < 0) open = one.index
    return { values, open }
  }

  const plain = (given) => {
    const text = `${given}`
    const { values } = readTags(text)
    let whole = ""
    let from = 0
    // Numbers come in their order.
    for (const at in values) {
      const begins = +at > from ? +at : from
      if (values[at] <= begins) continue
      whole += part(text, from, begins) + calmValue(part(text, begins, values[at]))
      from = values[at]
    }
    return from ? whole + part(text, from) : text
  }
  const openTag = (text) => readTags(text).open
  if (!win) return { plain, openTag }

  // ── what the page is given in the place of the browser's own ──

  for (const name of ["RTCPeerConnection", "webkitRTCPeerConnection"]) delete win[name]
  const { document: doc, Document, DocumentFragment, Element, MutationObserver, Node } = win
  const { Attr, DOMTokenList, NamedNodeMap, NodeList, Range, ShadowRoot } = win
  const Link = win.HTMLLinkElement
  const { get: known, set: keep, has: isKnown } = win.WeakMap.prototype
  const getter = (owner, name) => look(owner.prototype, name).get

  const typeOf = getter(Node, "nodeType")
  const typeOfNode = (node) => {
    try {
      return run(typeOf, node, [])
    } catch {
      // It is none.
      return 0
    }
  }
  const localName = getter(Element, "localName")
  const shadowOf = getter(Element, "shadowRoot")
  const contentOf = getter(win.HTMLTemplateElement, "content")
  const nameOf = getter(Attr, "name")
  const valueOf = getter(Attr, "value")
  const setValue = look(Attr.prototype, "value").set
  const { getAttribute, setAttribute } = Element.prototype
  const countOf = getter(NodeList, "length")
  const finders = {
    __proto__: null,
    1: Element.prototype.querySelectorAll,
    9: Document.prototype.querySelectorAll,
    11: DocumentFragment.prototype.querySelectorAll,
  }
  /** Call `then` with each element below `node` that `selector` names. */
  const each = (node, selector, then) => {
    const finder = finders[typeOfNode(node)]
    if (!finder) return
    const all = run(finder, node, [selector])
    const count = run(countOf, all, [])
    for (let i = 0; i < count; i++) then(all[i])
  }

  /**
   * Have the method `name` of `owner` get the arguments that `change` gives, or its own as
   * `change` left them, and give what `after` makes of its answer.
   */
  const wrap = (owner, name, change, after) => {
    const native = look(owner, name)
    if (!native?.value) return
    defineProperty(owner, name, {
      ...native,
      value: {
        [name](...given) {
          const answer = run(native.value, this, change?.(given, this) || given)
          return after ? after(answer) : answer
        },
      }[name],
    })
  }
  /** The same for the setter of `name`, whose one value `change` gets. */
  const wrapSetter = (owner, name, change) => {
    const native = look(owner, name)
    if (!native?.set) return
    defineProperty(owner, name, {
      ...native,
      set(value) {
        run(native.set, this, [change(value, this)])
      },
    })
  }

  // ── links by their attribute and its list ──

  const isRel = (name) => find(REL, name, 0) !== null
  const calmAttr = (attr) => {
    try {
      if (isRel(run(nameOf, attr, []))) run(setValue, attr, [calm(run(valueOf, attr, []))])
    } catch {
      // The browser refuses what is none.
    }
  }
  for (const [name, at] of [
    ["setAttribute", 0],
    ["setAttributeNS", 1],
  ])
    wrap(Element.prototype, name, (given) => {
      if (given.length < at + 2) return
      given[at] = `${given[at]}`
      if (isRel(given[at])) given[at + 1] = calm(given[at + 1])
    })
  for (const owner of [Element.prototype, NamedNodeMap.prototype])
    for (const name of ["setAttributeNode", "setAttributeNodeNS", "setNamedItem", "setNamedItemNS"])
      wrap(owner, name, (given) => calmAttr(given[0]))
  const ofAttr = (value, attr) => (isRel(run(nameOf, attr, [])) ? calm(value) : value)
  wrapSetter(Attr.prototype, "value", ofAttr)
  // An attribute is a node, too.
  for (const name of ["nodeValue", "textContent"])
    wrapSetter(Node.prototype, name, (value, node) =>
      value !== null && typeOfNode(node) === 2 ? ofAttr(value, node) : value,
    )
  wrapSetter(Link.prototype, "rel", calm)

  const lists = new win.WeakMap()
  const list = look(Link.prototype, "relList")
  defineProperty(Link.prototype, "relList", {
    ...list,
    get() {
      const its = run(list.get, this, [])
      run(keep, lists, [its, true])
      return its
    },
    set(value) {
      run(setAttribute, this, ["rel", calm(value)])
    },
  })
  // How many of the arguments are words of the list.
  for (const [name, words] of [
    ["add", Infinity],
    ["replace", 2],
    ["toggle", 1],
  ])
    wrap(DOMTokenList.prototype, name, (given, its) => {
      if (!run(isKnown, lists, [its])) return
      for (let i = 0; i < given.length && i < words; i++) given[i] = calm(given[i])
    })
  wrapSetter(DOMTokenList.prototype, "value", (value, its) =>
    run(isKnown, lists, [its]) ? calm(value) : value,
  )

  // ── markup ──

  for (const owner of [Element.prototype, ShadowRoot.prototype, Range.prototype, Document])
    for (const name of getOwnPropertyNames(owner)) {
      if (!/HTML|ContextualFragment/.test(name) || name === "getHTML") continue
      // Its parts come later, one by one.
      if (/^stream/.test(name)) delete owner[name]
      else if (look(owner, name).set)
        wrapSetter(owner, name, (value) => (value === null ? value : plain(value)))
      else {
        const at = name === "insertAdjacentHTML" ? 1 : 0
        wrap(owner, name, (given) => {
          if (at < given.length) given[at] = plain(given[at])
        })
      }
    }
  wrap(Document.prototype, "execCommand", (given) => {
    if (given.length < 3) return
    given[0] = `${given[0]}`
    if (find(INSERTS, given[0], 0)) given[2] = plain(given[2])
  })

  // A page may write a tag in several parts: one goes on once all of it is here.
  const held = new win.WeakMap()
  for (const [name, end] of [
    ["write", ""],
    ["writeln", "\n"],
  ])
    wrap(Document.prototype, name, (given, its) => {
      let text = run(known, held, [its]) || ""
      for (let i = 0; i < given.length; i++) text += `${given[i]}`
      text += end
      let to = openTag(text)
      if (to < 0) to = find(TAG_BEGINS, text, 0)?.index ?? text.length
      if (typeOfNode(its) === 9) run(keep, held, [its, part(text, to)])
      return [plain(part(text, 0, to))]
    })

  // ── documents that are not shown, whose nodes the page may take over ──

  const swept = new win.WeakMap()
  /** Calm all links in `node`, which was read from more than a text. */
  const sweep = (node) => {
    if (!finders[typeOfNode(node)] || run(isKnown, swept, [node])) return node
    run(keep, swept, [node, true])
    each(node, "[rel]", (one) => {
      const rel = run(getAttribute, one, ["rel"])
      const next = calm(rel)
      if (next !== rel) run(setAttribute, one, ["rel", next])
    })
    each(node, "template", (one) => {
      try {
        sweep(run(contentOf, one, []))
      } catch {
        // One of XML has no content of its own.
      }
    })
    return node
  }
  const toPlain = (given) => {
    if (given.length) given[0] = plain(given[0])
  }
  wrap(win.DOMParser.prototype, "parseFromString", toPlain, sweep)
  for (const name of ["transformToFragment", "transformToDocument"])
    if (win.XSLTProcessor) wrap(win.XSLTProcessor.prototype, name, null, sweep)
  for (const name of ["response", "responseXML"]) {
    const native = look(win.XMLHttpRequest.prototype, name)
    defineProperty(win.XMLHttpRequest.prototype, name, {
      ...native,
      get() {
        return sweep(run(native.get, this, []))
      },
    })
  }

  // ── frames ──

  const first = `<script>"use strict";(${closeWays})(window)<\/script>`
  const { observe } = MutationObserver.prototype
  const records = win.MutationRecord
  const [targetOf, kindOf, addedOf] = ["target", "type", "addedNodes"].map((name) =>
    getter(records, name),
  )
  const close = (frame) => {
    const text = run(getAttribute, frame, ["srcdoc"])
    if (text === null) return
    const own = part(text, 0, first.length) === first ? part(text, first.length) : text
    const next = first + plain(own)
    if (next !== text) run(setAttribute, frame, ["srcdoc", next])
  }
  const watched = new win.WeakMap()
  const lookAt = (element) => {
    if (run(localName, element, []) === "iframe") close(element)
    const shadow = run(shadowOf, element, [])
    if (shadow && !run(isKnown, watched, [shadow])) visit(watch(shadow))
  }
  const visit = (node) => {
    if (typeOfNode(node) === 1) lookAt(node)
    each(node, "*", lookAt)
  }
  // The watch does not see into a shadow, so each has one of its own.
  const watch = (root) => {
    run(keep, watched, [root, true])
    const observer = new MutationObserver((changes) => {
      const seen = new Seen()
      const seeOnce = (element) => {
        if (run(isSeen, seen, [element])) return
        run(see, seen, [element])
        lookAt(element)
      }
      for (let i = 0; i < changes.length; i++) {
        if (run(kindOf, changes[i], []) === "attributes") close(run(targetOf, changes[i], []))
        const added = run(addedOf, changes[i], [])
        const count = run(countOf, added, [])
        for (let at = 0; at < count; at++) {
          if (typeOfNode(added[at]) !== 1 || run(isSeen, seen, [added[at]])) continue
          seeOnce(added[at])
          each(added[at], "*", seeOnce)
        }
      }
    })
    const ofFrames = { attributes: true, attributeFilter: ["srcdoc"] }
    const what = { __proto__: null, subtree: true, childList: true, ...ofFrames }
    run(observe, observer, [root, what])
    return root
  }
  const Seen = win.WeakSet
  const { has: isSeen, add: see } = Seen.prototype
  watch(doc)
  wrap(
    Element.prototype,
    "attachShadow",
    (given) => {
      if (!given.length) return
      const how = { ...given[0] }
      const mode = `${how.mode}`
      // A copy of a closed one would be out of sight.
      const clonable = mode === "closed" ? false : how.clonable
      given[0] = { __proto__: null, ...how, mode, clonable }
    },
    watch,
  )
  return { plain, openTag }
}
