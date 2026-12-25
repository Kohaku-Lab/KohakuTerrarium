/**
 * Draws a text that is given as blocks of HTML into one element. Blocks at the start
 * that are the same as last time keep their nodes, with everything that was put into
 * them since: a drawing, a picture, what the reader selected. In the block that goes
 * on, only what is new is put in.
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
  growAll(node, node.firstChild, next)
  return true
}

/** The same for the children of `parent` from `first` on, with those of `next`. */
function growAll(parent, first, next) {
  let node = first
  for (const wanted of [...next.childNodes]) {
    const after = node?.nextSibling ?? null
    if (!node) parent.append(wanted)
    else if (!grow(node, wanted)) node.replaceWith(wanted)
    node = after
  }
  while (node) {
    const after = node.nextSibling
    node.remove()
    node = after
  }
}

export function createBlockDom() {
  /** @type {{html: string, nodes: number}[]} */
  let drawn = []

  return function draw(root, blocks) {
    let same = 0
    let kept = 0
    while (same < drawn.length && same < blocks.length && drawn[same].html === blocks[same]) {
      kept += drawn[same].nodes
      same += 1
    }
    drawn.length = same
    const wanted = root.ownerDocument.createDocumentFragment()
    for (const html of blocks.slice(same)) {
      const holder = root.ownerDocument.createElement("template")
      holder.innerHTML = html
      drawn.push({ html, nodes: holder.content.childNodes.length })
      wanted.append(holder.content)
    }
    growAll(root, root.childNodes[kept] ?? null, wanted)
  }
}
