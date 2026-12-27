import { settledPart } from "./settledPart.js"

/**
 * Draws a text that is given as blocks of HTML into one element. Blocks at the start
 * that are the same as last time keep their nodes, with everything that was put into
 * them since: a drawing, a picture, what the reader selected. In the block that goes
 * on, only what is new is put in, and its rows, items and paragraphs that are done are
 * not even looked at (`settledPart.js`).
 */

const TEXT = 3
const ELEMENT = 1

function sameTag(a, b) {
  if (a.nodeName !== b.nodeName || a.attributes.length !== b.attributes.length) return false
  return [...b.attributes].every(({ name, value }) => a.getAttribute(name) === value)
}

/** Make `node` what `next` is; false when it has to be replaced. */
function grow(node, next) {
  if (node.nodeType !== next.nodeType) return false
  if (node.nodeType === TEXT) {
    if (next.data.startsWith(node.data)) node.appendData(next.data.slice(node.data.length))
    else node.data = next.data
    return true
  }
  if (node.nodeType !== ELEMENT || !sameTag(node, next)) return false
  growAll(node, node.firstChild, next.childNodes)
  return true
}

/** The same for the children of `parent` from `first` on, with the nodes `wanted`. */
function growAll(parent, first, wanted) {
  let node = first
  for (const one of [...wanted]) {
    const after = node?.nextSibling ?? null
    if (!node) parent.append(one)
    else if (!grow(node, one)) node.replaceWith(one)
    node = after
  }
  while (node) {
    const after = node.nextSibling
    node.remove()
    node = after
  }
}

/** The elements open at a settled place of the block `node`; null when the page has others there. */
function openAt(node, { open }) {
  const elements = [node]
  while (elements.length < open.length) elements.push(elements.at(-1)?.lastElementChild)
  return elements.every((one, at) => one?.localName === open[at]) ? elements : null
}

export function createBlockDom() {
  /** @type {{html: string, nodes: number, settled: object | null}[]} */
  let drawn = []

  const parsed = (root, html) => {
    const holder = root.ownerDocument.createElement("template")
    holder.innerHTML = html
    return holder.content
  }

  /**
   * Make the block at `node`, drawn as `before`, say `html`. Returns the nodes that come
   * behind it, or null when it has to be looked at from its beginning.
   */
  function goOn(root, node, before, html) {
    const { settled } = before
    if (!settled || !html.startsWith(before.html.slice(0, settled.at))) return null
    const elements = openAt(node, settled)
    if (!elements) return null
    const tags = settled.open.map((name) => `<${name}>`).join("")
    const rest = parsed(root, tags + html.slice(settled.at))
    const parts = [rest.firstChild]
    while (parts.length < elements.length) parts.push(parts.at(-1).firstChild)
    const inner = elements.at(-1)
    const done = inner.lastElementChild?.previousElementSibling
    growAll(inner, done ? done.nextSibling : inner.firstChild, parts.at(-1).childNodes)
    for (let at = elements.length - 2; at >= 0; at--) {
      const [, ...further] = parts[at].childNodes
      growAll(elements[at], elements[at + 1].nextSibling, further)
    }
    parts[0].remove()
    return rest
  }

  /** Draw `blocks` into `root`; `whole` looks at the last block from its beginning. */
  return function draw(root, blocks, { whole = false } = {}) {
    let same = 0
    let kept = 0
    while (same < drawn.length && same < blocks.length && drawn[same].html === blocks[same]) {
      kept += drawn[same].nodes
      same += 1
    }
    const before = drawn[same]
    drawn.length = same
    let first = root.childNodes[kept] ?? null
    const wanted = root.ownerDocument.createDocumentFragment()
    for (const [at, html] of blocks.slice(same).entries()) {
      const rest = at === 0 && before && first && !whole ? goOn(root, first, before, html) : null
      const nodes = rest ?? parsed(root, html)
      const settled = settledPart(html, rest && before.settled)
      drawn.push({ html, nodes: nodes.childNodes.length + (rest ? 1 : 0), settled })
      if (rest) first = first.nextSibling
      wanted.append(nodes)
    }
    growAll(root, first, wanted.childNodes)
  }
}
