/**
 * Writes a page into the frame of `win` while its text still arrives: first `head`, the same
 * that stands in front of a page that is here as a whole, then each piece, for which it asks the
 * host with `kt/next`. The host has cleaned the pieces, so they alone go past `closeWays`:
 * nothing the page changes in its browser, and no message of its own, may bring another text here.
 * `kt/shown` tells that something of the page can be seen.
 *
 * The frame gets this function as text, in strict mode, so it uses nothing outside itself.
 */
export function arrivePage(win, head) {
  const { document: doc, parent, setTimeout: wait, MessageEvent, Object: Things } = win
  const { apply, getOwnPropertyDescriptor: look } = win.Reflect
  const dataOf = look(MessageEvent.prototype, "data").get
  const sourceOf = look(MessageEvent.prototype, "source").get
  const post = parent.postMessage.bind(parent)
  const listen = win.addEventListener.bind(win)
  const open = doc.open.bind(doc)
  const write = doc.write.bind(doc)
  const close = doc.close.bind(doc)
  const tell = (method, params) => post({ jsonrpc: "2.0", method, params }, "*")
  /** What a thing from the host says itself, not what the page has every object say. */
  const own = (thing, name) => {
    const found = typeof thing === "object" && thing ? look(thing, name) : undefined
    return found ? found.value : undefined
  }

  let learn = () => {}
  let piece = 0
  let from = 0
  let isOver = false
  let isShown = false

  const see = () => {
    if (isShown || !doc.body) return
    const range = doc.createRange()
    range.selectNodeContents(doc.body)
    isShown = range.getBoundingClientRect().height > 0
    if (isShown) tell("kt/shown", {})
  }
  const onMessage = (event) => {
    if (isOver || !event.isTrusted || apply(sourceOf, event, []) !== parent) return
    const said = apply(dataOf, event, [])
    if (own(said, "method") !== "kt/piece") return
    const its = own(said, "params")
    if (own(its, "piece") !== piece || own(its, "from") !== from) return
    const next = own(its, "next")
    const text = own(its, "text")
    if (next) {
      piece = own(next, "piece")
      from = own(next, "from")
      learn(own(its, "names"))
      write(text)
      tell("kt/next", { piece, from })
      see()
    } else {
      isOver = true
      delete doc.close
      close()
    }
  }
  const begin = () => {
    // This takes all listeners off the window; the content policy of the document stays.
    open()
    listen("message", onMessage)
    // As in a page that a browser loads: a script ends nothing while the text still comes.
    Things.defineProperty(doc, "close", { configurable: true, value() {} })
    win.__ktArriving = (hear) => (learn = hear)
    write(head)
    tell("kt/next", { piece, from })
  }
  // While its first text is read a document cannot be opened anew.
  listen("load", () => wait(begin))
}
